import { describe, expect, it } from 'vitest'

import { deriveOriginBase } from './api'

describe('deriveOriginBase', () => {
  it('strips the /api suffix from a relative base', () => {
    expect(deriveOriginBase('/api')).toBe('')
  })

  it('keeps a bare origin unchanged', () => {
    expect(deriveOriginBase('http://localhost:8000')).toBe('http://localhost:8000')
  })

  it('strips /api from an absolute base with trailing slash', () => {
    expect(deriveOriginBase('http://localhost:8000/api/')).toBe('http://localhost:8000')
  })

  it('does not strip a path that merely contains /api', () => {
    expect(deriveOriginBase('http://localhost:8000/apiary')).toBe('http://localhost:8000/apiary')
  })
})
