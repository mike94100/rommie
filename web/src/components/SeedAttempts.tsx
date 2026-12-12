import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertCircle, Check, X } from 'lucide-react'
import { api } from '../lib/api'
import { cn, formatDateTime, getApiErrorMessage } from '../lib/utils'
import { LoadingSpinner } from './ui/LoadingSpinner'
import {
  buildHashComparisonRows,
  formatRecheckProgress,
  formatSeedAttemptState,
  getSeedAttemptBadgeClass,
  type SeedAttempt,
  type SeedAttemptConfirmAction,
} from '../lib/seedAttempts'

export type { SeedAttempt, SeedAttemptConfirmAction } from '../lib/seedAttempts'

export function SeedAttemptBadge({ state }: { state: string }) {
  return (
    <span
      className={cn(
        'px-2 py-1 rounded-full text-xs font-medium',
        getSeedAttemptBadgeClass(state),
      )}
    >
      {formatSeedAttemptState(state)}
    </span>
  )
}

const HASH_LABELS: Record<string, string> = {
  crc32: 'CRC32',
  md5: 'MD5',
  sha1: 'SHA-1',
  sha256: 'SHA-256',
}

export function HashComparison({
  expected,
  actual,
}: {
  expected: Record<string, string> | null | undefined
  actual: Record<string, unknown> | null | undefined
}) {
  const rows = buildHashComparisonRows(expected, actual)
  if (rows.length === 0) return null

  return (
    <div className="rounded-lg bg-muted p-4">
      <p className="text-sm text-muted-foreground mb-2">Hash Comparison</p>
      <div className="space-y-2 font-mono text-sm">
        {rows.map((row) => (
          <div key={row.algo} className="flex flex-wrap items-center gap-2">
            <span className="text-muted-foreground font-medium w-20 flex-shrink-0">
              {HASH_LABELS[row.algo] ?? row.algo.toUpperCase()}:
            </span>
            <span className="break-all">
              <span className="text-muted-foreground">expected </span>
              <code>{row.expected || '—'}</code>
            </span>
            <span className="break-all">
              <span className="text-muted-foreground">actual </span>
              <code>{row.actual ?? '—'}</code>
            </span>
            {row.match === true && (
              <span className="inline-flex items-center gap-1 text-green-700">
                <Check className="h-4 w-4" /> Match
              </span>
            )}
            {row.match === false && (
              <span className="inline-flex items-center gap-1 text-red-700">
                <X className="h-4 w-4" /> Mismatch
              </span>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

interface ConfirmVariables {
  id: string
  action: SeedAttemptConfirmAction
}

/** Primary label for an attempt: library file basename, falling back to game_id. */
function getSeedAttemptDisplayName(attempt: SeedAttempt): string {
  const libraryPath = attempt.library_path?.trim() ?? ''
  if (libraryPath) {
    const basename = libraryPath.split(/[\\/]/).filter(Boolean).pop()
    if (basename) return basename
  }
  return attempt.game_id
}

/**
 * Admin seed-attempts list with manual resolution actions for mismatched
 * attempts. Polls while any attempt is still 'checking'; confirmations
 * (especially replace, which overwrites the library ROM) ask first and
 * surface server 409/502 detail text on failure.
 */
export function SeedAttemptsSection() {
  const queryClient = useQueryClient()
  const [confirmErrors, setConfirmErrors] = useState<Record<string, string>>({})
  const [pendingConfirmIds, setPendingConfirmIds] = useState<ReadonlySet<string>>(new Set())

  const { data: attempts, isLoading, error, refetch } = useQuery<SeedAttempt[], Error>({
    queryKey: ['seed-attempts'],
    queryFn: async (): Promise<SeedAttempt[]> => {
      try {
        const response = await api.get('/admin/seed-attempts')
        return response.data as SeedAttempt[]
      } catch (err) {
        throw new Error(getApiErrorMessage(err, 'Failed to fetch seed attempts'))
      }
    },
    staleTime: 10 * 1000,
    refetchInterval: (query) =>
      query.state.data?.some((attempt) => attempt.state === 'checking') ? 5000 : false,
  })

  const confirmMutation = useMutation({
    mutationFn: async ({ id, action }: ConfirmVariables) => {
      const response = await api.post(`/admin/seed-attempts/${id}/confirm`, { action })
      return response.data as SeedAttempt
    },
    onMutate: (variables) => {
      setPendingConfirmIds((prev) => new Set(prev).add(variables.id))
      setConfirmErrors((prev) => {
        if (!(variables.id in prev)) return prev
        const next = { ...prev }
        delete next[variables.id]
        return next
      })
    },
    onSuccess: (_data, variables) => {
      setConfirmErrors((prev) => {
        const next = { ...prev }
        delete next[variables.id]
        return next
      })
      void queryClient.invalidateQueries({ queryKey: ['seed-attempts'] })
      void queryClient.invalidateQueries({ queryKey: ['seed-attempt', variables.id] })
    },
    onError: (err, variables) => {
      setConfirmErrors((prev) => ({
        ...prev,
        [variables.id]: getApiErrorMessage(err, 'Failed to resolve seed attempt'),
      }))
    },
    onSettled: (_data, _error, variables) => {
      setPendingConfirmIds((prev) => {
        if (!prev.has(variables.id)) return prev
        const next = new Set(prev)
        next.delete(variables.id)
        return next
      })
    },
  })

  const handleConfirm = (attempt: SeedAttempt, action: SeedAttemptConfirmAction) => {
    const name = getSeedAttemptDisplayName(attempt)
    if (action === 'replace') {
      const confirmed = window.confirm(
        `Replace "${name}" in the library with the torrent file? This overwrites the existing ROM in your RomM library and cannot be undone from here.`,
      )
      if (!confirmed) return
    } else if (action === 'abort') {
      const confirmed = window.confirm(
        `Abort seeding for "${name}"? This deletes the torrent and its downloaded data from qBittorrent. The library file is not changed.`,
      )
      if (!confirmed) return
    }
    confirmMutation.mutate({ id: attempt.id, action })
  }

  return (
    <div className="rounded-xl border bg-card mt-6">
      <div className="border-b p-4">
        <h2 className="text-xl font-semibold">Seed Attempts</h2>
        <p className="text-sm text-muted-foreground">
          Seed-from-library attempts matched against Minerva torrents
        </p>
      </div>

      {isLoading && (
        <div className="p-8 flex justify-center">
          <LoadingSpinner size="md" />
        </div>
      )}

      {error && (
        <div className="p-4 m-4 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
          <AlertCircle className="h-5 w-5 flex-shrink-0" />
          <p className="text-sm">{error.message}</p>
          <button
            onClick={() => refetch()}
            className="ml-auto px-3 py-1 rounded text-sm bg-red-600 text-white hover:bg-red-700"
          >
            Retry
          </button>
        </div>
      )}

      {!isLoading && !error && (attempts?.length ?? 0) === 0 && (
        <div className="p-4 flex items-center justify-center text-muted-foreground">
          No seed attempts yet.
        </div>
      )}

      {!isLoading && !error && attempts && attempts.length > 0 && (
        <div className="divide-y">
          {attempts.map((attempt) => {
            const isPending = pendingConfirmIds.has(attempt.id)
            const confirmError = confirmErrors[attempt.id]
            const displayName = getSeedAttemptDisplayName(attempt)
            return (
              <div key={attempt.id} className="p-4 hover:bg-accent/50 transition-colors">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-3">
                      <span
                        className="font-semibold text-sm truncate"
                        title={attempt.library_path ?? attempt.game_id}
                      >
                        {displayName}
                      </span>
                      <span
                        className="font-mono text-xs text-muted-foreground truncate"
                        title={attempt.game_id}
                      >
                        {attempt.game_id}
                      </span>
                      <SeedAttemptBadge state={attempt.state} />
                    </div>
                    <p className="text-sm text-muted-foreground mt-1">
                      Created {formatDateTime(attempt.created_at)}
                    </p>
                    {attempt.error_message && (
                      <p className="text-sm text-red-600 mt-1">{attempt.error_message}</p>
                    )}
                  </div>
                </div>

                {attempt.state === 'mismatched' && (
                  <div className="mt-4 space-y-4">
                    <HashComparison
                      expected={attempt.expected_hashes}
                      actual={attempt.actual_hashes}
                    />
                    <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
                      {attempt.recheck_progress !== null && (
                        <div>
                          <dt className="text-muted-foreground">Recheck Progress</dt>
                          <dd className="font-medium">
                            {formatRecheckProgress(attempt.recheck_progress)}
                          </dd>
                        </div>
                      )}
                      {attempt.candidate_path && (
                        <div>
                          <dt className="text-muted-foreground">Candidate Path</dt>
                          <dd className="font-mono break-all">{attempt.candidate_path}</dd>
                        </div>
                      )}
                      {attempt.torrent_path && (
                        <div>
                          <dt className="text-muted-foreground">Torrent Path</dt>
                          <dd className="font-mono break-all">{attempt.torrent_path}</dd>
                        </div>
                      )}
                      {attempt.library_path && (
                        <div>
                          <dt className="text-muted-foreground">Library Path</dt>
                          <dd className="font-mono break-all">{attempt.library_path}</dd>
                        </div>
                      )}
                    </dl>
                    <div className="flex flex-wrap gap-3">
                      <button
                        onClick={() => handleConfirm(attempt, 'replace')}
                        disabled={isPending}
                        className="px-4 py-2 rounded-lg bg-red-600 text-white font-medium hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                      >
                        Replace library file
                      </button>
                      <button
                        onClick={() => handleConfirm(attempt, 'separate')}
                        disabled={isPending}
                        className="px-4 py-2 rounded-lg border border-input bg-background font-medium hover:bg-accent disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                      >
                        Keep separate
                      </button>
                      <button
                        onClick={() => handleConfirm(attempt, 'abort')}
                        disabled={isPending}
                        className="px-4 py-2 rounded-lg border border-red-200 text-red-700 font-medium hover:bg-red-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                      >
                        Abort
                      </button>
                    </div>
                  </div>
                )}

                {confirmError && (
                  <div className="mt-4 p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
                    <AlertCircle className="h-5 w-5 flex-shrink-0" />
                    <p className="text-sm">{confirmError}</p>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
