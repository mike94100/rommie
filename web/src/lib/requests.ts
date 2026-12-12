/** Shared types and pure helpers for download requests. */

export interface DownloadRequestItem {
  id: string
  user_id: string
  game_id: string | null
  game_name: string
  game_console: string
  game_hashes: Record<string, string>
  source_id: string | null
  source_url: string | null
  status: string
  priority: number
  requested_at: string
  approved_at: string | null
  approved_by: string | null
  completed_at: string | null
  error_message: string | null
  celery_task_id: string | null
}

export function getRequestStatusBadgeClass(status: string): string {
  switch (status) {
    case 'PENDING':
      return 'bg-yellow-100 text-yellow-800'
    case 'APPROVED':
      return 'bg-green-100 text-green-800'
    case 'DENIED':
      return 'bg-rose-100 text-rose-800'
    case 'DOWNLOADING':
      return 'bg-blue-100 text-blue-800'
    case 'COMPLETED':
      return 'bg-emerald-100 text-emerald-800'
    case 'FAILED':
      return 'bg-red-100 text-red-800'
    default:
      return 'bg-muted text-muted-foreground'
  }
}

export function formatRequestStatus(status: string): string {
  if (status.length === 0) return status
  return status.charAt(0) + status.slice(1).toLowerCase()
}
