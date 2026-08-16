import { describe, expect, it } from 'vitest'
import { makeNodeKey, parseNodeKey } from '../../types'

describe('node key codec', () => {
  it('round-trips known kinds', () => {
    const ref = { kind: 'assembly' as const, entityId: 7 }
    expect(parseNodeKey(makeNodeKey(ref))).toEqual(ref)
  })
  it('parses new sentinel', () => {
    expect(parseNodeKey('new')).toEqual({ kind: 'new' })
  })
  it('returns null on garbage', () => {
    expect(parseNodeKey('garbage:abc')).toBeNull()
    expect(parseNodeKey('')).toBeNull()
  })
})
