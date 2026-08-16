import { describe, expect, it } from 'vitest'
import { typedSuspenseOptions } from '../typed-suspense-query'

describe('typedSuspenseOptions', () => {
  it('preserves queryKey from input options', () => {
    const opts = typedSuspenseOptions<readonly { id: number }[]>({
      queryKey: ['projects'],
      queryFn: async () => [{ id: 1 }] as const,
    })

    expect(opts.queryKey).toEqual(['projects'])
  })

  it('returns queryFn whose result is castable to T', async () => {
    type Project = { id: number; name: string }
    const opts = typedSuspenseOptions<readonly Project[]>({
      queryKey: ['projects'],
      queryFn: async () => [{ id: 1, name: 'X' }],
    })

    const result = await (opts.queryFn as () => Promise<readonly Project[]>)()
    expect(result).toEqual([{ id: 1, name: 'X' }])
  })
})
