import { describe, expect, it } from 'vitest'
import { applyLock, emptyLocks, lockCount, mins, pctChange, urgency } from './format'

describe('urgency', () => {
  it('bands by P90 days to safety stock', () => {
    expect(urgency(0.4)).toBe('critical')
    expect(urgency(2)).toBe('soon')
    expect(urgency(4)).toBe('watch')
    expect(urgency(9)).toBe('ok')
    expect(urgency(null)).toBe('ok')
  })
})

describe('locks', () => {
  it('keeps a customer in one lock type only', () => {
    let l = applyLock(emptyLocks(), 'C01', { kind: 'force', day: 1 })
    expect(l.force_day).toEqual({ C01: 1 })
    l = applyLock(l, 'C01', { kind: 'exclude' })
    expect(l.force_day).toEqual({})
    expect(l.exclude).toEqual(['C01'])
    l = applyLock(l, 'C01', { kind: 'pin', day: 0, tanker: 'W-LOX-1' })
    expect(l.exclude).toEqual([])
    expect(l.pin).toEqual({ C01: [0, 'W-LOX-1'] })
    expect(lockCount(l)).toBe(1)
    expect(lockCount(applyLock(l, 'C01', { kind: 'clear' }))).toBe(0)
  })
})

describe('helpers', () => {
  it('computes change and minutes', () => {
    expect(pctChange(100, 80)).toBeCloseTo(-20)
    expect(pctChange(0, 5)).toBe(0)
    expect(mins('07:30')).toBe(450)
  })
})
