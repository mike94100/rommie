import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, AlertCircle, Check, X } from 'lucide-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { formatBytes, formatDateTime, getApiErrorMessage, truncate } from '../lib/utils'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'
import { useAuth } from '../hooks/useAuth'
import { RequestStatusBadge } from '../components/RequestStatusBadge'
import { getCandidateHashEntries, getCandidateRegion } from '../lib/requests'
import type { DownloadRequestItem, RequestCandidate } from '../lib/requests'

const HASH_LABELS: Record<string, string> = {
  crc32: 'CRC32',
  md5: 'MD5',
  sha1: 'SHA-1',
  sha256: 'SHA-256',
}

export function RequestDetailPage() {
  const { id } = useParams()
  const queryClient = useQueryClient()
  const user = useAuth((state) => state.user)
  const isAdmin = user?.role === 'admin'

  const { data: request, isLoading, error, refetch } = useQuery<DownloadRequestItem, Error>({
    queryKey: ['request', id],
    queryFn: async (): Promise<DownloadRequestItem> => {
      try {
        const response = await api.get(`/requests/${id}`)
        return response.data as DownloadRequestItem
      } catch (err) {
        throw new Error(getApiErrorMessage(err, 'Failed to fetch request'))
      }
    },
    enabled: !!id,
    staleTime: 30 * 1000,
  })

  const updateMutation = useMutation({
    mutationFn: async (status: 'APPROVED' | 'DENIED') => {
      const response = await api.patch(`/requests/${id}`, { status })
      return response.data as DownloadRequestItem
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['request', id] })
      void queryClient.invalidateQueries({ queryKey: ['requests'] })
    },
  })

  const selectCandidateMutation = useMutation({
    mutationFn: async (candidateIndex: number) => {
      const response = await api.post(`/requests/${id}/select-candidate`, {
        candidate_index: candidateIndex,
      })
      return response.data as DownloadRequestItem
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['request', id] })
      void queryClient.invalidateQueries({ queryKey: ['requests'] })
    },
  })

  const handleRefetch = () => {
    refetch()
  }

  if (isLoading) {
    return (
      <div className="max-w-2xl mx-auto">
        <div className="mb-8">
          <Link
            to="/requests"
            className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Requests
          </Link>
          <LoadingSpinner size="lg" />
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="max-w-2xl mx-auto text-center py-16">
        <Link
          to="/requests"
          className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Requests
        </Link>
        <AlertCircle className="h-12 w-12 text-red-500 mx-auto mb-4" />
        <h2 className="text-2xl font-bold mb-2">Failed to load request</h2>
        <p className="text-muted-foreground mb-6">{error.message}</p>
        <button
          onClick={handleRefetch}
          className="px-4 py-2 rounded-lg bg-primary text-primary-foreground"
        >
          Retry
        </button>
      </div>
    )
  }

  if (!request) {
    return (
      <div className="max-w-2xl mx-auto text-center py-16">
        <Link
          to="/requests"
          className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Requests
        </Link>
        <AlertCircle className="h-12 w-12 text-red-500 mx-auto mb-4" />
        <h2 className="text-2xl font-bold mb-2">Request not found</h2>
        <p className="text-muted-foreground mb-6">The requested download request could not be found.</p>
        <Link
          to="/requests"
          className="px-4 py-2 rounded-lg bg-primary text-primary-foreground inline-block"
        >
          Back to Requests
        </Link>
      </div>
    )
  }

  const hashEntries = Object.entries(request.game_hashes ?? {}).filter(
    ([, value]) => typeof value === 'string' && value.trim() !== '',
  )
  const mutationErrorMessage = updateMutation.error
    ? getApiErrorMessage(updateMutation.error, 'Failed to update request')
    : null
  const selectCandidateErrorMessage = selectCandidateMutation.error
    ? getApiErrorMessage(selectCandidateMutation.error, 'Failed to select candidate')
    : null
  const isAwaitingSelection = request.status === 'AWAITING_SELECTION'
  const candidates = request.candidates ?? []

  return (
    <div className="max-w-2xl mx-auto">
      <div className="mb-8">
        <Link
          to="/requests"
          className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Requests
        </Link>
        <h1 className="text-3xl font-bold">Request Details</h1>
        <p className="text-muted-foreground">Request ID: {request.id}</p>
      </div>

      <div className="space-y-6">
        <div className="rounded-xl border bg-card p-6">
          <div className="flex items-start justify-between mb-6">
            <div>
              <h2 className="text-xl font-semibold">{request.game_name}</h2>
              <p className="text-muted-foreground">{request.game_console}</p>
            </div>
            <RequestStatusBadge status={request.status} />
          </div>

          <div className="grid grid-cols-2 gap-4 mb-6">
            <div>
              <p className="text-sm text-muted-foreground">Requested</p>
              <p className="font-medium">{formatDateTime(request.requested_at)}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Priority</p>
              <p className="font-medium">{request.priority}</p>
            </div>
            {request.approved_at && (
              <div>
                <p className="text-sm text-muted-foreground">Approved</p>
                <p className="font-medium">{formatDateTime(request.approved_at)}</p>
              </div>
            )}
            {request.completed_at && (
              <div>
                <p className="text-sm text-muted-foreground">Completed</p>
                <p className="font-medium">{formatDateTime(request.completed_at)}</p>
              </div>
            )}
            {request.source_id && (
              <div>
                <p className="text-sm text-muted-foreground">Source ID</p>
                <p className="font-medium break-all">{request.source_id}</p>
              </div>
            )}
            {request.source_url && (
              <div>
                <p className="text-sm text-muted-foreground">Source URL</p>
                <p className="font-medium break-all">{request.source_url}</p>
              </div>
            )}
          </div>

          {hashEntries.length > 0 && (
            <div className="rounded-lg bg-muted p-4 mb-6">
              <p className="text-sm text-muted-foreground mb-2">Hashes</p>
              <div className="font-mono text-sm space-y-1">
                {hashEntries.map(([algo, value]) => (
                  <div key={algo}>
                    <span className="text-muted-foreground">
                      {HASH_LABELS[algo] ?? algo.toUpperCase()}:{' '}
                    </span>
                    <code>{value}</code>
                  </div>
                ))}
              </div>
            </div>
          )}

          {request.error_message && (
            <div className="mb-6 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
              <AlertCircle className="h-5 w-5 flex-shrink-0" />
              <p className="text-sm">{request.error_message}</p>
            </div>
          )}

          {mutationErrorMessage && (
            <div className="mb-6 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
              <AlertCircle className="h-5 w-5 flex-shrink-0" />
              <p className="text-sm">{mutationErrorMessage}</p>
            </div>
          )}

          {isAwaitingSelection && (
            <div className="border-t pt-6">
              <h3 className="text-lg font-semibold mb-2">Select a download candidate</h3>
              <p className="text-sm text-muted-foreground mb-4">
                No candidate exactly matched the requested hashes for automatic download.
              </p>

              {candidates.length === 0 ? (
                <p className="text-sm text-muted-foreground mb-4">No candidates available</p>
              ) : (
                <div className="space-y-3 mb-4">
                  {candidates.map((candidate, index) => (
                    <CandidateCard
                      key={`${candidate.source_type}-${candidate.source_id}-${index}`}
                      candidate={candidate}
                      index={index}
                      isAdmin={isAdmin}
                      selectDisabled={updateMutation.isPending || selectCandidateMutation.isPending}
                      isSelecting={
                        selectCandidateMutation.isPending &&
                        selectCandidateMutation.variables === index
                      }
                      onSelect={() => selectCandidateMutation.mutate(index)}
                    />
                  ))}
                </div>
              )}

              {!isAdmin && (
                <p className="text-sm text-muted-foreground mb-4">
                  An admin must select a candidate to continue this download.
                </p>
              )}

              {selectCandidateErrorMessage && (
                <div className="mb-4 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
                  <AlertCircle className="h-5 w-5 flex-shrink-0" />
                  <p className="text-sm">{selectCandidateErrorMessage}</p>
                </div>
              )}

              {isAdmin && (
                <div className="flex flex-wrap gap-3">
                  <button
                    onClick={() => updateMutation.mutate('DENIED')}
                    disabled={updateMutation.isPending || selectCandidateMutation.isPending}
                    className="px-4 py-2 rounded-lg bg-red-600 text-white font-medium flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <X className="h-4 w-4" />
                    Deny request
                  </button>
                </div>
              )}
            </div>
          )}

          {isAdmin && request.status === 'PENDING' && (
            <div className="flex flex-wrap gap-3">
              <button
                onClick={() => updateMutation.mutate('APPROVED')}
                disabled={updateMutation.isPending}
                className="px-4 py-2 rounded-lg bg-green-600 text-white font-medium flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <Check className="h-4 w-4" />
                Approve
              </button>
              <button
                onClick={() => updateMutation.mutate('DENIED')}
                disabled={updateMutation.isPending}
                className="px-4 py-2 rounded-lg bg-red-600 text-white font-medium flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <X className="h-4 w-4" />
                Deny
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function CandidateCard({
  candidate,
  index,
  isAdmin,
  selectDisabled,
  isSelecting,
  onSelect,
}: {
  candidate: RequestCandidate
  index: number
  isAdmin: boolean
  selectDisabled: boolean
  isSelecting: boolean
  onSelect: () => void
}) {
  const hashEntries = getCandidateHashEntries(candidate.hashes ?? {})
  const region = getCandidateRegion(candidate)

  return (
    <div className="rounded-lg border p-4">
      <div className="flex items-start justify-between gap-4 mb-3">
        <div className="min-w-0">
          <p className="font-medium">{candidate.game_name}</p>
          {candidate.game_console && (
            <p className="text-sm text-muted-foreground">{candidate.game_console}</p>
          )}
        </div>
        {isAdmin && (
          <button
            onClick={onSelect}
            aria-label={`Select candidate ${index + 1}: ${candidate.game_name}`}
            disabled={selectDisabled}
            className="px-4 py-2 rounded-lg bg-primary text-primary-foreground font-medium flex-shrink-0 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isSelecting ? 'Selecting…' : 'Select'}
          </button>
        )}
      </div>

      <div className="text-sm text-muted-foreground space-y-1 mb-3">
        <p className="break-all">
          <span className="font-medium text-foreground">Source:</span> {candidate.source_type} (
          {candidate.source_id})
        </p>
        {candidate.file_size != null && (
          <p>
            <span className="font-medium text-foreground">Size:</span>{' '}
            {formatBytes(candidate.file_size)}
          </p>
        )}
        {region && (
          <p>
            <span className="font-medium text-foreground">Region:</span> {region}
          </p>
        )}
      </div>

      {hashEntries.length > 0 ? (
        <div className="font-mono text-sm space-y-1 mb-3">
          {hashEntries.map((entry) => (
            <div key={entry.algo}>
              <span className="text-muted-foreground">{entry.label}: </span>
              <code title={entry.value}>{truncate(entry.value, 24)}</code>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground mb-3">No hashes provided by source</p>
      )}

      {candidate.download_url && (
        <p className="text-sm text-muted-foreground truncate" title={candidate.download_url}>
          {truncate(candidate.download_url, 80)}
        </p>
      )}
    </div>
  )
}
