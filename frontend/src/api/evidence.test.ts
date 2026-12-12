import { expect, it, vi } from 'vitest'
import { canonicalUrl, computeStatus, evidenceResult, readJson } from './evidence'

it('shows only a verified effective device or the fixed unavailable code', async () => {
  const fetcher = vi.fn()
  vi.stubGlobal('fetch', fetcher)
  try {
    const signal = new AbortController().signal
    fetcher.mockResolvedValueOnce(Response.json({ status: 'ready', release_id: 'pinned', compute_device: 'cpu' }))
    await expect(computeStatus(signal)).resolves.toBe('cpu')
    fetcher.mockResolvedValueOnce(Response.json({ status: 'ready', release_id: 'pinned', compute_device: 'cuda' }))
    await expect(computeStatus(signal)).resolves.toBe('cuda')
    fetcher.mockResolvedValueOnce(Response.json({ status: 'unavailable', problem: 'cuda_unavailable' }, { status: 503 }))
    await expect(computeStatus(signal)).resolves.toBe('cuda_unavailable')
    fetcher.mockResolvedValueOnce(Response.json({ status: 'ready', release_id: 'pinned', compute_device: 'other' }))
    await expect(computeStatus(signal)).resolves.toBeUndefined()
    expect(fetcher).toHaveBeenLastCalledWith('/health/ready', expect.objectContaining({ cache: 'no-store', credentials: 'omit' }))
  } finally {
    vi.unstubAllGlobals()
  }
})

it('accepts only canonical HTTPS Cloudflare documentation destinations', () => {
  expect(canonicalUrl('https://developers.cloudflare.com/dns/')).toBe(true)
  for (const bad of ['javascript:alert(1)', 'https://developers.cloudflare.com.other.test/', 'https://name@developers.cloudflare.com/', 'http://developers.cloudflare.com/', 'https://developers.cloudflare.com/#', 'https://developers.cloudflare.com:8443/']) {
    expect(canonicalUrl(bad)).toBe(false)
  }
})

it('validates the shape and consistency of empty evidence responses', () => {
  const empty = { request_id: 'request', release_id: 'release', retrieval_ms: 0, status: 'no_eligible_evidence', evidence: [] }
  expect(evidenceResult(empty)).toBe(true)
  expect(evidenceResult({ ...empty, status: 'evidence_found' })).toBe(false)
  expect(evidenceResult({ ...empty, feedback: { capability: 'bogus' } })).toBe(false)
})

it('bounds streamed bytes and rejects a mismatched media type', async () => {
  const headers = { 'Content-Type': 'application/json' }
  const stream = new ReadableStream({ start(controller) {
    controller.enqueue(new Uint8Array(128 * 1024))
    controller.enqueue(new Uint8Array(128 * 1024 + 1))
    controller.close()
  } })
  await expect(readJson(new Response(stream, { headers }))).rejects.toThrow('exceeds limit')
  await expect(readJson(new Response('<html>'))).rejects.toThrow('format')
  await expect(readJson(new Response('{"value":"صالح"}', { headers }))).resolves.toEqual({ value: 'صالح' })
})
