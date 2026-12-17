import { readJson } from './evidence'
import type { DashboardStatus, DashboardReceiptViews, OperationalMeasurement } from './generated/dashboard/types.gen'

export type OwnerSession = { role?: 'user' | 'admin'; temporary?: boolean; csrf: string; remaining_ms: number; status?: DashboardStatus }

export class OwnerRequestError extends Error {
  constructor(readonly status: number) { super('Access request failed') }
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function session(value: unknown): value is OwnerSession {
  return record(value) && (value.role===undefined || value.role==='admin' || (value.role==='user' && typeof value.temporary==='boolean' && value.status===undefined)) && typeof value.csrf === 'string' && /^[A-Za-z0-9_-]{43}$/.test(value.csrf)
    && typeof value.remaining_ms === 'number' && Number.isSafeInteger(value.remaining_ms)
    && value.remaining_ms >= 0 && value.remaining_ms <= 900_000
}

export async function ownerRequest<T>(action: 'session' | 'login' | 'logout' | 'evaluation' | 'operations' | 'providers' | 'preference' | 'conversations', signal: AbortSignal,
  options: { username?: string; secret?: string; csrf?: string; selected?: string } = {}): Promise<T> {
  const headers: Record<string, string> = { 'X-SupportIQ': 'dashboard' }
  if (options.secret !== undefined || action === 'preference') headers['Content-Type'] = 'application/json'
  if (options.csrf) headers['X-CSRF-Token'] = options.csrf
  const response = await fetch(`/v1/browser-dashboard/${action}`, {
    method: action === 'session' || action === 'evaluation' ? 'GET' : 'POST', headers,
    body: action === 'preference' ? JSON.stringify({ selected: options.selected })
      : options.secret === undefined ? undefined : JSON.stringify({ username: options.username || undefined, secret: options.secret }),
    credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    keepalive: action === 'logout',
    signal: action === 'logout' ? AbortSignal.timeout(5_000) : AbortSignal.any([signal, AbortSignal.timeout(action==='login'?15_000:5_000)]),
  })
  if (action === 'logout' && response.status === 204) return undefined as T
  if (response.status !== 200) throw new OwnerRequestError(response.status)
  const value = await readJson(response)
  if (action === 'login' || action === 'session') {
    if (!session(value) || (action === 'session' && value.role !== 'user' && (!record(value.status) || value.status.schema_version !== 1
      || value.status.status !== 'ready' || !['configured', 'disabled'].includes(value.status.persistence)))) throw new OwnerRequestError(503)
  } else if (action === 'providers' || action === 'preference') {
    if (!record(value) || value.active !== false || !record(value.models) || !record(value.configured)
      || typeof value.selected !== 'string' || !Object.hasOwn(value.models, value.selected)
      || !Object.values(value.models).every(v => typeof v === 'string')
      || !Object.values(value.configured).every(v => typeof v === 'boolean')) throw new OwnerRequestError(503)
  } else if (action === 'conversations') {
    if (!record(value) || typeof value.enabled !== 'boolean' || !Array.isArray(value.rows) || value.rows.length > 50
      || (!value.enabled && value.rows.length > 0) || !value.rows.every(r => record(r)
        && typeof r.scope === 'string' && typeof r.started === 'string' && typeof r.updated === 'string'
        && Date.parse(r.updated) >= Date.parse(r.started) && r.provider === 'documentation' && typeof r.resolved === 'boolean'
        && [r.turns,r.responses,r.searches,r.votes,r.useful,r.empty_count].every(n => Number.isSafeInteger(n) && Number(n) >= 0)
        && (r.latest_signal === null || typeof r.latest_signal === 'string')
        && (r.latency_ms === null || Number.isSafeInteger(r.latency_ms))
        && [r.languages,r.feedback,r.failures].every(a => a === null || (Array.isArray(a) && a.every(s => typeof s === 'string'))))) throw new OwnerRequestError(503)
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

export async function privatePost(path: string, csrf:string, data:unknown, signal?:AbortSignal) {
  const response=await fetch('/v1/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-SupportIQ':'dashboard','X-CSRF-Token':csrf},
    credentials:'same-origin',cache:'no-store',redirect:'error',body:JSON.stringify(data),
    signal:signal ? AbortSignal.any([signal, AbortSignal.timeout(40000)]) : AbortSignal.timeout(path.startsWith('browser-dashboard/')?25000:6000)})
  if (!response.ok) throw new OwnerRequestError(response.status)
  return response
}
