import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, AlertCircle, Check, X } from 'lucide-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { formatDateTime, getApiErrorMessage } from '../lib/utils'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'
import { useAuth } from '../hooks/useAuth'
import { RequestStatusBadge } from '../components/RequestStatusBadge'
import type { DownloadRequestItem } from '../lib/requests'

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
