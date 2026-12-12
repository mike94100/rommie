import { describe, expect, it } from 'vitest'

import { cn, formatBytes, getApiErrorMessage, getInitials, truncate } from './utils'

describe('cn', () => {
  it('merges classes and resolves tailwind conflicts', () => {
    expect(cn('p-2', 'p-4')).toBe('p-4')
    expect(cn('text-red-500', false && 'hidden', undefined)).toBe('text-red-500')
  })
})

describe('formatBytes', () => {
  it('formats zero bytes', () => {
    expect(formatBytes(0)).toBe('0 Bytes')
  })

  it('formats kilobytes and megabytes', () => {
    expect(formatBytes(1536)).toBe('1.5 KB')
    expect(formatBytes(1048576)).toBe('1 MB')
  })
})

describe('getInitials', () => {
  it('takes up to two uppercase initials', () => {
    expect(getInitials('Ada Lovelace')).toBe('AL')
    expect(getInitials('Madonna')).toBe('M')
  })
})

describe('truncate', () => {
  it('leaves short strings untouched and ellipsizes long ones', () => {
    expect(truncate('short', 10)).toBe('short')
    expect(truncate('a very long string', 5)).toBe('a ver...')
  })
})

describe('getApiErrorMessage', () => {
  it('extracts a FastAPI string detail', () => {
    const error = { response: { status: 409, data: { detail: 'Attempt is not mismatched' } } }
    expect(getApiErrorMessage(error, 'fallback')).toBe('Attempt is not mismatched')
  })

  it('joins FastAPI 422 validation messages', () => {
    const error = {
      response: {
        status: 422,
        data: {
          detail: [
            { loc: ['body', 'status'], msg: 'field required' },
            { loc: ['body', 'priority'], msg: 'value too small' },
          ],
        },
      },
    }
    expect(getApiErrorMessage(error, 'fallback')).toBe('field required; value too small')
  })

  it('returns string response bodies verbatim', () => {
    expect(getApiErrorMessage({ response: { data: 'boom' } }, 'fallback')).toBe('boom')
  })

  it('falls back for unknown shapes and non-objects', () => {
    expect(getApiErrorMessage(new Error('network'), 'fallback')).toBe('fallback')
    expect(getApiErrorMessage(null, 'fallback')).toBe('fallback')
    expect(getApiErrorMessage({ response: { data: {} } }, 'fallback')).toBe('fallback')
    expect(getApiErrorMessage(undefined, 'fallback')).toBe('fallback')
  })
})
