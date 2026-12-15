import { describe, expect, it } from 'vitest'

import {
  formatRequestStatus,
  getCandidateHashEntries,
  getCandidateRegion,
  getRequestStatusBadgeClass,
} from './requests'

describe('formatRequestStatus', () => {
  it('labels AWAITING_SELECTION as "Awaiting selection"', () => {
    expect(formatRequestStatus('AWAITING_SELECTION')).toBe('Awaiting selection')
  })

  it('labels known statuses', () => {
    expect(formatRequestStatus('PENDING')).toBe('Pending')
    expect(formatRequestStatus('APPROVED')).toBe('Approved')
    expect(formatRequestStatus('DENIED')).toBe('Denied')
    expect(formatRequestStatus('DOWNLOADING')).toBe('Downloading')
    expect(formatRequestStatus('COMPLETED')).toBe('Completed')
    expect(formatRequestStatus('FAILED')).toBe('Failed')
  })

  it('falls back to capitalised form for unknown statuses', () => {
    expect(formatRequestStatus('SOMETHING_ELSE')).toBe('Something_else')
    expect(formatRequestStatus('')).toBe('')
  })
})

describe('getRequestStatusBadgeClass', () => {
  it('gives AWAITING_SELECTION a style distinct from PENDING', () => {
    expect(getRequestStatusBadgeClass('AWAITING_SELECTION')).toBe('bg-purple-100 text-purple-800')
    expect(getRequestStatusBadgeClass('AWAITING_SELECTION')).not.toBe(
      getRequestStatusBadgeClass('PENDING'),
    )
  })
})

describe('getCandidateHashEntries', () => {
  it('returns preferred algos in order, skipping empties', () => {
    expect(
      getCandidateHashEntries({
        sha256: 'abc123',
        md5: 'def456',
        crc32: '',
        sha1: '  ',
      }),
    ).toEqual([
      { algo: 'md5', label: 'MD5', value: 'def456' },
      { algo: 'sha256', label: 'SHA-256', value: 'abc123' },
    ])
  })

  it('includes non-preferred algos after the preferred ones', () => {
    expect(getCandidateHashEntries({ sha1: 'aaa', custom: 'bbb' })).toEqual([
      { algo: 'sha1', label: 'SHA-1', value: 'aaa' },
      { algo: 'custom', label: 'CUSTOM', value: 'bbb' },
    ])
  })

  it('returns an empty list for empty or missing hashes', () => {
    expect(getCandidateHashEntries({})).toEqual([])
    expect(getCandidateHashEntries({ crc32: '' })).toEqual([])
    expect(getCandidateHashEntries(null)).toEqual([])
    expect(getCandidateHashEntries(undefined)).toEqual([])
  })
})

describe('getCandidateRegion', () => {
  it('returns a trimmed region string when present', () => {
    expect(getCandidateRegion({ metadata: { region: ' USA ' } })).toBe('USA')
  })

  it('returns null when region is missing or unusable', () => {
    expect(getCandidateRegion({ metadata: {} })).toBeNull()
    expect(getCandidateRegion({ metadata: { region: '  ' } })).toBeNull()
    expect(getCandidateRegion({ metadata: { region: null } })).toBeNull()
    expect(getCandidateRegion({ metadata: { region: ['USA'] } })).toBeNull()
  })
})
