import { useEffect, useMemo, useState } from 'react'
import { Search, AlertCircle, BadgeCheck } from 'lucide-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { cn, formatBytes, getApiErrorMessage, truncate } from '../lib/utils'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'
import { SeedAttemptsSection } from '../components/SeedAttempts'

interface DownloadJob {
  id: string
  request_id: string
  source: string
  url: string
  destination_path: string
  staging_path: string
  progress: number
  status: string
  started_at: string | null
  completed_at: string | null
  bytes_downloaded: number
  total_bytes: number
  expected_hashes: Record<string, string>
  actual_hashes: Record<string, string> | null
  hash_verified: boolean
  error_message: string | null
}

interface DownloadProgressPayload {
  job_id: string
  progress: number
  status: string
  bytes_downloaded: number
  total_bytes: number
  speed_bps: number | null
  eta_seconds: number | null
}

const ACTIVE_STATUSES = ['QUEUED', 'DOWNLOADING', 'VERIFYING', 'MOVING']
const TERMINAL_STATUSES = ['COMPLETED', 'FAILED']
// Only jobs actively transferring progress get an SSE subscription (QUEUED
// jobs make no progress), capped so a long list can't open unbounded streams;
// the 5s poll fallback covers everything else.
const SSE_STATUSES = ['DOWNLOADING', 'VERIFYING', 'MOVING']
const MAX_SSE_SUBSCRIPTIONS = 6
const FETCH_LIMIT = 100

const STATUS_OPTIONS: Array<{ value: string; label: string }> = [
  { value: '', label: 'All Status' },
  { value: 'QUEUED', label: 'Queued' },
  { value: 'DOWNLOADING', label: 'Downloading' },
  { value: 'VERIFYING', label: 'Verifying' },
  { value: 'MOVING', label: 'Moving' },
  { value: 'COMPLETED', label: 'Completed' },
  { value: 'FAILED', label: 'Failed' },
]

function isActiveStatus(status: string): boolean {
  return ACTIVE_STATUSES.includes(status)
}

function getDownloadStatusBadgeClass(status: string): string {
  switch (status) {
    case 'QUEUED':
      return 'bg-gray-100 text-gray-800'
    case 'DOWNLOADING':
      return 'bg-blue-100 text-blue-800'
    case 'VERIFYING':
      return 'bg-purple-100 text-purple-800'
    case 'MOVING':
      return 'bg-indigo-100 text-indigo-800'
    case 'COMPLETED':
      return 'bg-green-100 text-green-800'
    case 'FAILED':
      return 'bg-red-100 text-red-800'
    default:
      return 'bg-muted text-muted-foreground'
  }
}

function formatDownloadStatus(status: string): string {
  if (status.length === 0) return status
  return status.charAt(0) + status.slice(1).toLowerCase()
}

function getDownloadDisplayName(job: Pick<DownloadJob, 'destination_path' | 'url'>): string {
  const destination = job.destination_path?.trim() ?? ''
  if (destination) {
    const basename = destination.split(/[\\/]/).filter(Boolean).pop()
    if (basename) return basename
  }
  const url = job.url?.trim() ?? ''
  return url ? truncate(url, 60) : 'Unknown download'
}

export function DownloadsPage() {
  const queryClient = useQueryClient()
  const [searchText, setSearchText] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [liveProgress, setLiveProgress] = useState<Record<string, DownloadProgressPayload>>()

  const { data: jobs, isLoading, error, refetch } = useQuery<DownloadJob[], Error>({
    queryKey: ['downloads', statusFilter],
    queryFn: async (): Promise<DownloadJob[]> => {
      try {
        const params: Record<string, string | number> = { limit: FETCH_LIMIT, offset: 0 }
        if (statusFilter) params.status = statusFilter
        const response = await api.get('/downloads', { params })
        return response.data as DownloadJob[]
      } catch (err) {
        throw new Error(getApiErrorMessage(err, 'Failed to load download jobs'))
      }
    },
    staleTime: 10 * 1000,
    // Fallback poll while SSE may be blocked; the stream below is primary.
    refetchInterval: (query) =>
      query.state.data?.some((job) => isActiveStatus(job.status)) ? 5000 : false,
  })

  // Subscribe to the SSE progress stream of actively-downloading jobs only
  // (first MAX_SSE_SUBSCRIPTIONS in list order). Depend on the joined id list
  // (not the array identity) so a background refetch does not tear down and
  // reopen healthy streams; cleanup closes every source on unmount, when the
  // active set changes, and (via the terminal handler) as soon as a job
  // finishes.
  const activeJobIdsKey = useMemo(
    () =>
      (jobs ?? [])
        .filter((job) => SSE_STATUSES.includes(job.status))
        .slice(0, MAX_SSE_SUBSCRIPTIONS)
        .map((job) => job.id)
        .join(','),
    [jobs],
  )

  // Prune live overlays for jobs that left the SSE-subscribed set (finished,
  // filtered out, or beyond the subscription cap) so stale progress can't
  // linger on rows that are no longer streaming.
  useEffect(() => {
    const keep = new Set(activeJobIdsKey ? activeJobIdsKey.split(',') : [])
    setLiveProgress((prev) => {
      if (!prev) return prev
      const ids = Object.keys(prev)
      if (ids.every((jobId) => keep.has(jobId))) return prev
      const next: Record<string, DownloadProgressPayload> = {}
      for (const jobId of ids) {
        if (keep.has(jobId)) next[jobId] = prev[jobId]
      }
      return next
    })
  }, [activeJobIdsKey])

  useEffect(() => {
    if (!activeJobIdsKey) return undefined

    const sources: EventSource[] = []
    const baseUrl = api.defaults.baseURL ?? '/api'

    for (const jobId of activeJobIdsKey.split(',')) {
      const source = new EventSource(
        `${baseUrl}/downloads/${encodeURIComponent(jobId)}/progress`,
        {
          withCredentials: true,
        },
      )
      sources.push(source)

      // On stream error (drop, auth rejection, server close) stop retrying
      // here and rely on the 5s poll fallback above. Note SSE is cookie-auth
      // only, so single-mode Bearer-token clients cannot use it at all — the
      // poll covers that case too. No error UI needed.
      source.onerror = () => {
        source.close()
      }

      source.addEventListener('progress', (event) => {
        let payload: DownloadProgressPayload
        try {
          payload = JSON.parse((event as MessageEvent<string>).data) as DownloadProgressPayload
        } catch {
          return
        }

        if (TERMINAL_STATUSES.includes(payload.status)) {
          source.close()
          setLiveProgress((prev) => {
            if (!prev?.[payload.job_id]) return prev
            const next = { ...prev }
            delete next[payload.job_id]
            return next
          })
          void queryClient.invalidateQueries({ queryKey: ['downloads'] })
        } else {
          setLiveProgress((prev) => ({ ...prev, [payload.job_id]: payload }))
        }
      })
      // Heartbeat events carry no data; browser auto-reconnect covers drops
      // and the refetchInterval poll above covers blocked streams.
    }

    return () => {
      for (const source of sources) {
        source.close()
      }
    }
  }, [activeJobIdsKey, queryClient])

  // Merge live SSE payloads over the polled rows.
  const displayedJobs = (jobs ?? []).map((job) => {
    const live = liveProgress?.[job.id]
    if (!live) return job
    return {
      ...job,
      progress: live.progress,
      status: live.status,
      bytes_downloaded: live.bytes_downloaded,
      total_bytes: live.total_bytes,
    }
  })

  // No server-side search param: filter the fetched jobs client-side.
  const queryText = searchText.trim().toLowerCase()
  const visibleJobs =
    queryText.length === 0
      ? displayedJobs
      : displayedJobs.filter(
          (job) =>
            job.url.toLowerCase().includes(queryText) ||
            job.destination_path.toLowerCase().includes(queryText),
        )

  return (
    <div className="max-w-7xl mx-auto">
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-2">Download Jobs</h1>
        <p className="text-muted-foreground">Monitor and manage active downloads</p>
      </div>

      <div className="rounded-xl border bg-card">
        <div className="border-b p-4 flex flex-col sm:flex-row gap-4 justify-between">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <input
              type="text"
              aria-label="Search downloads"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Search downloads..."
              className="w-full pl-10 pr-4 py-3 rounded-lg border bg-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <select
            aria-label="Filter downloads by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="w-full sm:w-48 pl-3 pr-10 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary appearance-none"
          >
            {STATUS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>

        {!isLoading && !error && (jobs?.length ?? 0) === FETCH_LIMIT && (
          <p className="px-4 pt-3 text-xs text-muted-foreground">
            (showing first {FETCH_LIMIT} jobs)
          </p>
        )}

        {isLoading && (
          <div className="p-8 flex justify-center">
            <LoadingSpinner size="md" />
          </div>
        )}

        {error && (
          <div className="p-4 m-4 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
            <AlertCircle className="h-5 w-5 flex-shrink-0" />
            <div>
              <p className="font-medium">Failed to load download jobs</p>
              <p className="text-sm">{error.message}</p>
            </div>
            <button
              onClick={() => refetch()}
              className="ml-auto px-3 py-1 rounded text-sm bg-red-600 text-white hover:bg-red-700"
            >
              Retry
            </button>
          </div>
        )}

        {!isLoading && !error && visibleJobs.length > 0 && (
          <div className="divide-y">
            {visibleJobs.map((job) => (
              <DownloadRow key={job.id} job={job} liveProgress={liveProgress?.[job.id]} />
            ))}
          </div>
        )}

        {!isLoading && !error && visibleJobs.length === 0 && (
          <div className="p-4 flex items-center justify-center text-muted-foreground">
            {(jobs?.length ?? 0) === 0 && !statusFilter && !queryText
              ? 'No download jobs yet.'
              : 'No download jobs match your filters.'}
          </div>
        )}
      </div>

      <SeedAttemptsSection />
    </div>
  )
}

function DownloadRow({
  job,
  liveProgress,
}: {
  job: DownloadJob
  liveProgress?: DownloadProgressPayload
}) {
  const progress = Math.min(100, Math.max(0, job.progress))
  const displayName = getDownloadDisplayName(job)
  const bytesLabel =
    job.total_bytes > 0
      ? `${formatBytes(job.bytes_downloaded)} / ${formatBytes(job.total_bytes)}`
      : formatBytes(job.bytes_downloaded)

  return (
    <div className="p-4 hover:bg-accent/50 transition-colors">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="font-semibold truncate" title={job.destination_path || job.url}>
              {displayName}
            </h3>
            <span
              className={cn(
                'px-2 py-1 rounded-full text-xs font-medium',
                getDownloadStatusBadgeClass(job.status),
              )}
            >
              {formatDownloadStatus(job.status)}
            </span>
            <span className="text-sm text-muted-foreground">{job.source}</span>
            {job.status === 'COMPLETED' &&
              (job.hash_verified ? (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-green-700">
                  <BadgeCheck className="h-4 w-4" />
                  Hash verified
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-700">
                  <AlertCircle className="h-4 w-4" />
                  Hash not verified
                </span>
              ))}
          </div>
          <p className="text-sm text-muted-foreground truncate" title={job.url}>
            {job.url}
          </p>
          {job.error_message && (
            <p className="text-sm text-red-600 mt-1">{job.error_message}</p>
          )}
        </div>
        <div className="flex items-center gap-4 sm:ml-4">
          <div className="w-48">
            <div
              className="h-2 bg-muted rounded-full overflow-hidden mb-1"
              role="progressbar"
              aria-label="Download progress"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={progress}
            >
              <div
                className="h-full bg-primary rounded-full transition-all"
                style={{ width: `${progress}%` }}
              />
            </div>
            <p className="text-xs text-muted-foreground">
              {progress}% • {bytesLabel}
              {liveProgress?.speed_bps != null &&
                ` • ${formatBytes(liveProgress.speed_bps)}/s`}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
