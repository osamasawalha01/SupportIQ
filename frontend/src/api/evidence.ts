import type {
  ChatEvent, ErrorCode, EvidenceItem, EvidenceQuery, EvidenceResult, FeedbackReceipt, FeedbackSubmission, SourceSpan,
} from './generated/evidence/types.gen'

const MAX_RESPONSE_BYTES = 256 * 1024
const SOURCE_REVISION = /^[0-9a-f]{40}$/
const codes = {
  invalid_request: 422, body_too_large: 413, unsupported_media_type: 415, not_ready: 503,
  busy: 503, retrieval_unavailable: 503, deadline_exceeded: 504, integrity_error: 500,
  internal_error: 500, feedback_unavailable: 503, invalid_feedback_capability: 403,
  feedback_citation_unavailable: 422, feedback_conflict: 409,
} satisfies Record<ErrorCode, number>

export type Failure = ErrorCode | 'network' | 'timeout' | 'invalid_response'
type Reply<T> = { data: T } | { error: Failure }

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function nonempty(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0
}

function positive(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0
}

export function canonicalUrl(value: string): boolean {
  try {
    const url = new URL(value)
    return url.origin === 'https://developers.cloudflare.com' && !url.username && !url.password && !/[?#]/.test(value)
  } catch {
    return false
  }
}

function sourceSpan(value: unknown): value is SourceSpan {
  if (!record(value) || !record(value.source)) return false
  const { path, commit, sha256 } = value.source
  return positive(value.start_line) && positive(value.end_line) && value.end_line >= value.start_line
    && typeof commit === 'string' && SOURCE_REVISION.test(commit)
    && typeof sha256 === 'string' && /^[0-9a-f]{64}$/.test(sha256)
    && typeof path === 'string' && path.startsWith('src/content/')
    && !/[<>:"\\|?*\u0000-\u001f]/u.test(path)
    && path.split('/').every((part) => part.length > 0 && !/[. ]$/.test(part))
}

export function sourceUrl(span: SourceSpan): string {
  const path = span.source.path.split('/').map(encodeURIComponent).join('/')
  return `https://github.com/cloudflare/cloudflare-docs/blob/${span.source.commit}/${path}#L${span.start_line}-L${span.end_line}`
}

function evidenceItem(value: unknown, reference=false): value is EvidenceItem {
  return record(value) && positive(value.rank)
    && [value.evidence_id, value.chunk_id, value.document_id, value.title, reference ? "reference" : value.excerpt, value.attribution, value.license].every(nonempty)
    && Array.isArray(value.headings) && value.headings.every(nonempty)
    && typeof value.canonical_url === 'string' && canonicalUrl(value.canonical_url)
    && Array.isArray(value.source_spans) && value.source_spans.length > 0 && value.source_spans.every(sourceSpan)
}

export function evidenceResult(value: unknown, reference=false): value is EvidenceResult {
  if (!record(value) || !nonempty(value.request_id) || !nonempty(value.release_id)
    || typeof value.retrieval_ms !== 'number' || !Number.isFinite(value.retrieval_ms) || value.retrieval_ms < 0
    || !Array.isArray(value.evidence) || value.evidence.length > 20 || !value.evidence.every(item=>evidenceItem(item,reference))) return false
  if (value.status !== (value.evidence.length ? 'evidence_found' : 'no_eligible_evidence')) return false
  const grant = value.feedback
  return grant == null || (record(grant) && typeof grant.capability === 'string' && /^[A-Za-z0-9_-]{43}$/.test(grant.capability)
    && typeof grant.expires_at === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(grant.expires_at) && Number.isFinite(Date.parse(grant.expires_at)))
}

export async function readJson(response: Response): Promise<unknown> {
  if (response.headers.get('Content-Type')?.split(';')[0]?.trim().toLowerCase() !== 'application/json' || !response.body) {
    throw new Error('Unexpected response format')
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let size = 0
  let body = ''
  try {
    for (;;) {
      const chunk = await reader.read()
      if (chunk.done) break
      size += chunk.value.byteLength
      if (size > MAX_RESPONSE_BYTES) throw new Error('Response exceeds limit')
      body += decoder.decode(chunk.value, { stream: true })
    }
    return JSON.parse(body + decoder.decode()) as unknown
  } catch (error) {
    void reader.cancel().catch(() => {})
    throw error
  } finally {
    reader.releaseLock()
  }
}

async function post<T>(path: '/v1/evidence/search' | '/v1/feedback', body: EvidenceQuery | FeedbackSubmission,
  valid: (value: unknown) => value is T, deadline: number, cancelled: AbortSignal): Promise<Reply<T>> {
  const timeout = AbortSignal.timeout(deadline)
  const signal = AbortSignal.any([timeout, cancelled])
  let response: Response
  try {
    response = await fetch(path, {
      method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' },
      credentials: 'omit', cache: 'no-store', redirect: 'error', signal,
    })
  } catch {
    return { error: timeout.aborted ? 'timeout' : 'network' }
  }
  try {
    const value = await readJson(response)
    if (response.status === 200 && valid(value)) return { data: value }
    if (record(value) && typeof value.code === 'string' && Object.hasOwn(codes, value.code)
      && nonempty(value.request_id) && codes[value.code as ErrorCode] === response.status) return { error: value.code as ErrorCode }
  } catch {
    if (timeout.aborted) return { error: 'timeout' }
  }
  return { error: 'invalid_response' }
}

export function search(body: EvidenceQuery, signal: AbortSignal) {
  return post('/v1/evidence/search', body, value=>evidenceResult(value), 12_000, signal)
}

export async function recordEvent(body: ChatEvent) {
  try {
    const response = await fetch('/v1/conversation/events', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      credentials: 'omit', cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(3000),
    })
    return response.status === 204
  } catch { return false }
}

export async function computeStatus(cancelled: AbortSignal, monitoring?: (enabled: boolean) => void): Promise<'cpu' | 'cuda' | 'cuda_unavailable' | undefined> {
  try {
    const response = await fetch('/health/ready', {
      credentials: 'omit', cache: 'no-store', redirect: 'error',
      signal: AbortSignal.any([cancelled, AbortSignal.timeout(3_000)]),
    })
    const value = await readJson(response)
    if (!record(value)) return undefined
    if (response.status === 200 && value.status === 'ready' && nonempty(value.release_id)
      && (value.compute_device === 'cpu' || value.compute_device === 'cuda')) {
      if (!cancelled.aborted) monitoring?.(value.conversation_monitoring === true)
      return value.compute_device
    }
    if (response.status === 503 && value.status === 'unavailable' && value.problem === 'cuda_unavailable') return 'cuda_unavailable'
  } catch {
    // Search has its own readiness and error handling.
  }
  return undefined
}

export function submitFeedback(body: FeedbackSubmission, signal: AbortSignal) {
  return post('/v1/feedback', body, (value): value is FeedbackReceipt => record(value) && value.status === 'saved', 3_000, signal)
}
