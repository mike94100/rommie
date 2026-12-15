import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Search, AlertCircle } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { formatDateTime, getApiErrorMessage } from '../lib/utils'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'
import { RequestStatusBadge } from '../components/RequestStatusBadge'
import type { DownloadRequestItem } from '../lib/requests'

interface RequestListResponse {
  total: number
  limit: number
  offset: number
  requests: DownloadRequestItem[]
}

const STATUS_OPTIONS: Array<{ value: string; label: string }> = [
  { value: '', label: 'All Status' },
  { value: 'PENDING', label: 'Pending' },
  { value: 'APPROVED', label: 'Approved' },
  { value: 'AWAITING_SELECTION', label: 'Awaiting selection' },
  { value: 'DENIED', label: 'Denied' },
  { value: 'DOWNLOADING', label: 'Downloading' },
  { value: 'COMPLETED', label: 'Completed' },
  { value: 'FAILED', label: 'Failed' },
]

export function RequestsPage() {
  const [searchText, setSearchText] = useState('')
  const [statusFilter, setStatusFilter] = useState('')

  const { data, isLoading, error, refetch } = useQuery<RequestListResponse, Error>({
    queryKey: ['requests', statusFilter],
    queryFn: async (): Promise<RequestListResponse> => {
      try {
        const params: Record<string, string | number> = { limit: 100, offset: 0 }
        if (statusFilter) params.status = statusFilter
        const response = await api.get('/requests', { params })
        return response.data as RequestListResponse
      } catch (err) {
        throw new Error(getApiErrorMessage(err, 'Failed to load requests'))
      }
    },
    staleTime: 30 * 1000,
  })

  const allRequests = data?.requests ?? []
  const total = data?.total ?? 0
  // No server-side search param: filter the fetched page client-side.
  const query = searchText.trim().toLowerCase()
  const requests =
    query.length === 0
      ? allRequests
      : allRequests.filter(
          (request) =>
            request.game_name.toLowerCase().includes(query) ||
            request.game_console.toLowerCase().includes(query),
        )

  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold mb-2">Download Requests</h1>
          <p className="text-muted-foreground">Manage your download requests</p>
        </div>
        <Link
          to="/search"
          className="px-4 py-2 rounded-lg bg-primary text-primary-foreground font-medium flex items-center gap-2"
        >
          <Plus className="h-5 w-5" />
          New Request
        </Link>
      </div>

      <div className="rounded-xl border bg-card">
        <div className="border-b p-4 flex flex-col sm:flex-row gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <input
              type="text"
              aria-label="Search requests"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Search requests..."
              className="w-full pl-10 pr-4 py-3 rounded-lg border bg-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <select
            aria-label="Filter requests by status"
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

        {isLoading && (
          <div className="p-8 flex justify-center">
            <LoadingSpinner size="md" />
          </div>
        )}

        {error && (
          <div className="p-4 m-4 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
            <AlertCircle className="h-5 w-5 flex-shrink-0" />
            <div>
              <p className="font-medium">Failed to load requests</p>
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

        {!isLoading && !error && requests.length > 0 && (
          <div className="divide-y">
            {requests.map((request) => (
              <RequestRow key={request.id} request={request} />
            ))}
          </div>
        )}

        {!isLoading && !error && requests.length === 0 && (
          <div className="p-4 flex items-center justify-center text-muted-foreground">
            {total === 0 && !statusFilter && !query
              ? 'No requests yet. Create your first request!'
              : 'No requests match your filters.'}
          </div>
        )}

        {!isLoading && !error && total > 0 && (
          <div className="p-4 text-center text-sm text-muted-foreground">
            {query
              ? `Showing ${requests.length} matching of ${allRequests.length} loaded requests (${total} total)`
              : `Showing ${requests.length} of ${total} requests`}
          </div>
        )}
      </div>
    </div>
  )
}

function RequestRow({ request }: { request: DownloadRequestItem }) {
  return (
    <div className="p-4 hover:bg-accent/50 transition-colors">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex-1 min-w-0">
          <h3 className="font-semibold truncate">{request.game_name}</h3>
          <p className="text-sm text-muted-foreground">
            {request.game_console} • Requested {formatDateTime(request.requested_at)} •
            Priority {request.priority}
          </p>
          {request.error_message && (
            <p className="text-sm text-red-600 mt-1">{request.error_message}</p>
          )}
        </div>
        <div className="flex items-center gap-3">
          <RequestStatusBadge status={request.status} />
          <Link
            to={`/requests/${request.id}`}
            className="text-sm text-muted-foreground hover:text-foreground"
          >
            View
          </Link>
        </div>
      </div>
    </div>
  )
}
