import { readJson } from './evidence'
import type { DashboardStatus, DashboardReceiptViews, OperationalMeasurement } from './generated/dashboard/types.gen'

export type OwnerSession = { csrf: string; remaining_ms: number; status?: DashboardStatus }

export class OwnerRequestError extends Error {
  constructor(readonly status: number) { super('Owner request failed') }
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function session(value: unknown): value is OwnerSession {
  return record(value) && typeof value.csrf === 'string' && /^[A-Za-z0-9_-]{43}$/.test(value.csrf)
    && typeof value.remaining_ms === 'number' && Number.isSafeInteger(value.remaining_ms)
    && value.remaining_ms >= 0 && value.remaining_ms <= 900_000
}

export async function ownerRequest<T>(action: 'session' | 'login' | 'logout' | 'evaluation' | 'operations', signal: AbortSignal,
  options: { secret?: string; csrf?: string } = {}): Promise<T> {
  const headers: Record<string, string> = { 'X-SupportIQ': 'dashboard' }
  if (options.secret !== undefined) headers['Content-Type'] = 'application/json'
  if (options.csrf) headers['X-CSRF-Token'] = options.csrf
  const response = await fetch(`/v1/browser-dashboard/${action}`, {
    method: action === 'session' || action === 'evaluation' ? 'GET' : 'POST', headers,
    body: options.secret === undefined ? undefined : JSON.stringify({ secret: options.secret }),
    credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    keepalive: action === 'logout',
    signal: action === 'logout' ? AbortSignal.timeout(5_000) : AbortSignal.any([signal, AbortSignal.timeout(5_000)]),
  })
  if (action === 'logout' && response.status === 204) return undefined as T
  if (response.status !== 200) throw new OwnerRequestError(response.status)
  const value = await readJson(response)
  if (action === 'login' || action === 'session') {
    if (!session(value) || (action === 'session' && (!record(value.status) || value.status.schema_version !== 1
      || value.status.status !== 'ready' || !['configured', 'disabled'].includes(value.status.persistence)))) throw new OwnerRequestError(503)
  } else if (action === 'operations') {
    const row = value as OperationalMeasurement
    if (!record(row) || row.schema_version !== 1 || row.kind !== 'operational'
      || row.metric !== 'no_eligible_evidence_rate' || !record(row.cohort) || typeof row.cohort.week_start_utc !== 'string'
      || !['visible', 'suppressed', 'disabled', 'unavailable'].includes(row.state)) throw new OwnerRequestError(503)
    if (row.state === 'visible') {
      if (!row.value || !Number.isSafeInteger(row.value.numerator) || !Number.isSafeInteger(row.value.denominator)
        || row.value.numerator < 3 || row.value.denominator - row.value.numerator < 3) throw new OwnerRequestError(503)
    } else if (Object.hasOwn(row, 'value')) throw new OwnerRequestError(503)
  } else {
    const view = value as DashboardReceiptViews
    if (!record(view) || view.schema_version !== 1 || view.runtime_generation !== 'disabled'
      || ![view.retrieval, view.grouping, view.corpus, view.local_generation, view.groq_generation].every(record)) throw new OwnerRequestError(503)
  }
  return value as T
}
