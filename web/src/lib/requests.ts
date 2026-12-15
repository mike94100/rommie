/** Shared types and pure helpers for download requests. */

export type RequestStatus =
  | 'PENDING'
  | 'APPROVED'
  | 'AWAITING_SELECTION'
  | 'DENIED'
  | 'DOWNLOADING'
  | 'COMPLETED'
  | 'FAILED'

export interface RequestCandidate {
  source_id: string
  source_type: string
  game_name: string
  game_console: string
  download_url: string
  hashes: Record<string, string>
  file_size: number | null
  metadata: Record<string, unknown>
}

export interface DownloadRequestItem {
  id: string
  user_id: string
  game_id: string | null
  game_name: string
  game_console: string
  game_hashes: Record<string, string>
  source_id: string | null
  source_url: string | null
  status: RequestStatus
  candidates: RequestCandidate[]
  priority: number
  requested_at: string
  approved_at: string | null
  approved_by: string | null
  completed_at: string | null
  error_message: string | null
  celery_task_id: string | null
}

const REQUEST_STATUS_LABELS: Record<string, string> = {
  PENDING: 'Pending',
  APPROVED: 'Approved',
  AWAITING_SELECTION: 'Awaiting selection',
  DENIED: 'Denied',
  DOWNLOADING: 'Downloading',
  COMPLETED: 'Completed',
  FAILED: 'Failed',
}

export const CANDIDATE_HASH_ALGOS = ['crc32', 'md5', 'sha1', 'sha256'] as const

const CANDIDATE_HASH_LABELS: Record<string, string> = {
  crc32: 'CRC32',
  md5: 'MD5',
  sha1: 'SHA-1',
  sha256: 'SHA-256',
}

export interface CandidateHashEntry {
  algo: string
  label: string
  value: string
}

/** Hash entries for a candidate, in preferred-algo order, skipping empties. */
export function getCandidateHashEntries(
  hashes: Record<string, string> | null | undefined,
): CandidateHashEntry[] {
  if (!hashes) return []
  const entries: CandidateHashEntry[] = []
  const preferred = new Set<string>(CANDIDATE_HASH_ALGOS)
  for (const algo of CANDIDATE_HASH_ALGOS) {
    const value = hashes[algo]
    if (typeof value === 'string' && value.trim() !== '') {
      entries.push({ algo, label: CANDIDATE_HASH_LABELS[algo] ?? algo.toUpperCase(), value: value.trim() })
    }
  }
  for (const [algo, value] of Object.entries(hashes)) {
    if (preferred.has(algo)) continue
    if (typeof value === 'string' && value.trim() !== '') {
      entries.push({ algo, label: CANDIDATE_HASH_LABELS[algo] ?? algo.toUpperCase(), value: value.trim() })
    }
  }
  return entries
}

export function getCandidateRegion(
  candidate: Pick<RequestCandidate, 'metadata'>,
): string | null {
  const region = candidate.metadata?.region
  if (typeof region === 'string' && region.trim() !== '') return region.trim()
  if (typeof region === 'number' && Number.isFinite(region)) return String(region)
  return null
}

export function getRequestStatusBadgeClass(status: string): string {
  switch (status) {
    case 'PENDING':
      return 'bg-yellow-100 text-yellow-800'
    case 'APPROVED':
      return 'bg-green-100 text-green-800'
    case 'AWAITING_SELECTION':
      return 'bg-purple-100 text-purple-800'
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
  const label = REQUEST_STATUS_LABELS[status]
  if (label) return label
  return status.charAt(0) + status.slice(1).toLowerCase()
}
