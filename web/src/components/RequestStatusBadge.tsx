import { cn } from '../lib/utils'
import { formatRequestStatus, getRequestStatusBadgeClass } from '../lib/requests'

export function RequestStatusBadge({ status }: { status: string }) {
  return (
    <span
      className={cn(
        'px-2 py-1 rounded-full text-xs font-medium',
        getRequestStatusBadgeClass(status),
      )}
    >
      {formatRequestStatus(status)}
    </span>
  )
}
