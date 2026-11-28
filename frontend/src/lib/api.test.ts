import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiFetch } from './api'

function mockFetch(status: number, body: unknown) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })))
}

afterEach(() => vi.unstubAllGlobals())

describe('apiFetch', () => {
  it('returns JSON on success', async () => {
    mockFetch(200, { ok: true })
    await expect(apiFetch('/x')).resolves.toEqual({ ok: true })
  })

  it('throws ApiError with the backend error shape', async () => {
    mockFetch(409, { error: { code: 'ROOM_UNAVAILABLE', message: 'Room is gone' } })
    const err = await apiFetch('/x').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 409, code: 'ROOM_UNAVAILABLE', message: 'Room is gone' })
  })

  it('returns the body for accepted non-2xx statuses', async () => {
    mockFetch(503, { status: 'degraded' })
    await expect(apiFetch('/x', { acceptStatus: [503] })).resolves.toEqual({ status: 'degraded' })
  })

  it('maps network failures to NETWORK_ERROR', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))
    await expect(apiFetch('/x')).rejects.toMatchObject({ code: 'NETWORK_ERROR', status: 0 })
  })
})
