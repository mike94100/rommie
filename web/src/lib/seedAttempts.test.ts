import { describe, expect, it } from 'vitest'

import {
  buildHashComparisonRows,
  formatRecheckProgress,
  formatSeedAttemptState,
  getSeedAttemptBadgeClass,
} from './seedAttempts'

describe('buildHashComparisonRows', () => {
  it('skips algorithms with no value on either side', () => {
    const rows = buildHashComparisonRows({ md5: 'abc' }, null)
    expect(rows).toEqual([{ algo: 'md5', expected: 'abc', actual: null, match: null }])
  })

  it('marks equal hashes as a match and different ones as a mismatch', () => {
    const rows = buildHashComparisonRows(
      { crc32: '1111', sha1: 'aaaa' },
      { crc32: '1111', sha1: 'bbbb' },
    )
    expect(rows).toEqual([
      { algo: 'crc32', expected: '1111', actual: '1111', match: true },
      { algo: 'sha1', expected: 'aaaa', actual: 'bbbb', match: false },
    ])
  })

  it('compares hashes case-insensitively', () => {
    const rows = buildHashComparisonRows(
      { md5: 'abcdef0123', sha1: 'AAAA1111' },
      { md5: 'ABCDEF0123', sha1: 'aaaa1111' },
    )
    expect(rows).toEqual([
      { algo: 'md5', expected: 'abcdef0123', actual: 'ABCDEF0123', match: true },
      { algo: 'sha1', expected: 'AAAA1111', actual: 'aaaa1111', match: true },
    ])
  })

  it('includes algorithms only present in actual hashes', () => {
    const rows = buildHashComparisonRows({}, { sha256: 'deadbeef' })
    expect(rows).toEqual([
      { algo: 'sha256', expected: '', actual: 'deadbeef', match: false },
    ])
  })

  it('treats empty-string actual values as missing', () => {
    const rows = buildHashComparisonRows({ md5: 'abc' }, { md5: '' })
    expect(rows).toEqual([{ algo: 'md5', expected: 'abc', actual: null, match: null }])
  })

  it('returns no rows when both sides are empty', () => {
    expect(buildHashComparisonRows(null, null)).toEqual([])
    expect(buildHashComparisonRows(undefined, undefined)).toEqual([])
  })
})

describe('getSeedAttemptBadgeClass', () => {
  it('colours known states distinctly', () => {
    expect(getSeedAttemptBadgeClass('checking')).toContain('blue')
    expect(getSeedAttemptBadgeClass('mismatched')).toContain('yellow')
    expect(getSeedAttemptBadgeClass('failed')).toContain('red')
    expect(getSeedAttemptBadgeClass('linked')).toContain('green')
  })

  it('falls back to muted for unknown states', () => {
    expect(getSeedAttemptBadgeClass('something-else')).toContain('muted')
  })
})

describe('formatSeedAttemptState', () => {
  it('capitalises the state label', () => {
    expect(formatSeedAttemptState('mismatched')).toBe('Mismatched')
    expect(formatSeedAttemptState('checking')).toBe('Checking')
  })
})

describe('formatRecheckProgress', () => {
  it('normalises 0-1 fractions to percentages', () => {
    expect(formatRecheckProgress(0)).toBe('0%')
    expect(formatRecheckProgress(0.5)).toBe('50%')
    expect(formatRecheckProgress(1)).toBe('100%')
  })

  it('leaves 0-100 values as percentages', () => {
    expect(formatRecheckProgress(42)).toBe('42%')
    expect(formatRecheckProgress(100)).toBe('100%')
  })
})
