/** Shared types and pure helpers for seed-from-library attempts. */

export interface SeedAttempt {
  id: string
  game_id: string
  state: string
  torrent_hash: string | null
  candidate_path: string | null
  torrent_path: string | null
  library_path: string | null
  expected_hashes: Record<string, string>
  actual_hashes: Record<string, unknown> | null
  recheck_progress: number | null
  error_message: string | null
  created_at: string
  updated_at: string
}

export type SeedAttemptConfirmAction = 'replace' | 'separate' | 'abort'

export interface HashComparisonRow {
  algo: string
  expected: string
  actual: string | null
  match: boolean | null
}

const KNOWN_ALGOS = ['crc32', 'md5', 'sha1', 'sha256']

/**
 * Build display rows for expected-vs-actual hashes. Only algorithms that
 * carry a value on either side are included; `match` is null when there is
 * no actual value to compare against.
 */
export function buildHashComparisonRows(
  expected: Record<string, string> | null | undefined,
  actual: Record<string, unknown> | null | undefined,
): HashComparisonRow[] {
  const algos = [...KNOWN_ALGOS]
  for (const algo of Object.keys(expected ?? {})) {
    if (!algos.includes(algo)) algos.push(algo)
  }
  for (const algo of Object.keys(actual ?? {})) {
    if (!algos.includes(algo)) algos.push(algo)
  }

  const rows: HashComparisonRow[] = []
  for (const algo of algos) {
    const expectedValue = expected?.[algo]
    const actualRaw = actual?.[algo]
    const actualValue =
      actualRaw === null || actualRaw === undefined || actualRaw === ''
        ? null
        : String(actualRaw)
    if (!expectedValue && actualValue === null) continue
    rows.push({
      algo,
      expected: expectedValue ?? '',
      actual: actualValue,
      // Hash casing differs between sources; compare case-insensitively.
      match:
        actualValue === null
          ? null
          : actualValue.toLowerCase() === (expectedValue ?? '').toLowerCase(),
    })
  }
  return rows
}

export function getSeedAttemptBadgeClass(state: string): string {
  switch (state) {
    case 'checking':
      return 'bg-blue-100 text-blue-800'
    case 'matched':
    case 'linked':
      return 'bg-green-100 text-green-800'
    case 'mismatched':
      return 'bg-yellow-100 text-yellow-800'
    case 'separated':
      return 'bg-purple-100 text-purple-800'
    case 'failed':
      return 'bg-red-100 text-red-800'
    case 'aborted':
    default:
      return 'bg-muted text-muted-foreground'
  }
}

export function formatSeedAttemptState(state: string): string {
  return state.length > 0 ? state.charAt(0).toUpperCase() + state.slice(1) : state
}

/**
 * qBittorrent reports torrent progress as a 0-1 fraction while other code
 * paths store 0-100; normalise both to a percentage string.
 */
export function formatRecheckProgress(progress: number): string {
  const percent = progress <= 1 ? progress * 100 : progress
  return `${Math.round(percent)}%`
}
