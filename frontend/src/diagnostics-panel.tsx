import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { readJson } from './api/evidence'
import type { Locale } from './navigation'

const prefix = '/v1/browser-dashboard/diagnostics'
const kinds = ['A', 'AAAA', 'CNAME'] as const
const operations = ['dns_lookup', 'tls_check'] as const
type Operation = typeof operations[number]
type Kind = typeof kinds[number]
type Target = { target_id: string; operations: Operation[] }
type Catalog = { code: 'ready'; ticket: string; targets: Target[] }
type Row = { value: string; ttl_seconds?: number }
type Observation =
  | { operation: 'dns_lookup'; record_type: Kind; records: Row[] }
  | { operation: 'tls_check'; protocol: string; certificate_not_after_utc: string }
type Result = {
  schema_version: 1; target_id: string; operation: Operation; code: string;
  measured_at_utc: string; duration_ms: number; observation?: Observation
}
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/
const targetId = /^[a-z][a-z0-9_-]{0,31}$/
const codes = ['observed', 'denied', 'disabled', 'busy', 'cancelled', 'timeout', 'no_record', 'name_not_found',
  'resolver_error', 'destination_blocked', 'certificate_unverified', 'connection_error', 'protocol_error']
const copy = {
  en: {
    heading: 'Diagnostics', info: 'Run an optional check against a configured target. Results describe one point in time.',
    target: 'Target', operation: 'Check', dns: 'DNS lookup', tls: 'Verified TLS', kind: 'Record type',
    run: 'Run check', cancel: 'Cancel check', loading: 'Running diagnostic…', unavailable: 'Diagnostics unavailable',
    observed: 'Observation recorded', denied: 'Diagnostic access denied', disabled: 'Diagnostics disabled',
    busy: 'Another diagnostic is running', cancelled: 'Diagnostic cancelled', timeout: 'Diagnostic timed out',
    no_record: 'No record returned', name_not_found: 'Name not found', resolver_error: 'Resolver did not complete the check',
    destination_blocked: 'Destination blocked by policy', certificate_unverified: 'Certificate verification failed',
    connection_error: 'Connection failed', protocol_error: 'Invalid diagnostic response', invalid: 'Invalid diagnostic request',
    observation: 'Diagnostic observation', measured: 'Measured at (UTC)', expires: 'Certificate expiry (UTC)',
    value: 'Record', ttl: 'TTL (seconds)',
  },
  ar: {
    heading: 'التشخيص', info: 'شغّل فحصاً اختيارياً لهدف مُهيّأ. تصف النتائج الحالة وقت الفحص.',
    target: 'الهدف', operation: 'الفحص', dns: 'استعلام DNS', tls: 'التحقّق من TLS', kind: 'نوع السجل',
    run: 'شغّل الفحص', cancel: 'ألغِ الفحص', loading: 'جارٍ تنفيذ الفحص…', unavailable: 'التشخيص غير متاح',
    observed: 'سُجّلت الملاحظة', denied: 'رُفض الوصول إلى التشخيص', disabled: 'التشخيص معطّل',
    busy: 'هناك فحص آخر قيد التنفيذ', cancelled: 'أُلغي الفحص', timeout: 'انتهت مهلة الفحص',
    no_record: 'لم يُرجع المحلّل سجلاً', name_not_found: 'الاسم غير موجود', resolver_error: 'لم يُكمل محلّل DNS الفحص',
    destination_blocked: 'الوجهة محظورة حسب السياسة', certificate_unverified: 'تعذّر التحقّق من الشهادة',
    connection_error: 'تعذّر الاتصال', protocol_error: 'استجابة التشخيص غير صالحة', invalid: 'طلب التشخيص غير صالح',
    observation: 'ملاحظة تشخيصية', measured: 'وقت القياس (UTC)', expires: 'انتهاء الشهادة (UTC)',
    value: 'السجل', ttl: 'مدة البقاء (ثانية)',
  },
} as const

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function validCatalog(value: unknown): value is Catalog {
  return record(value) && value.code === 'ready' && typeof value.ticket === 'string' && uuid.test(value.ticket)
    && Array.isArray(value.targets) && value.targets.length <= 32 && value.targets.every((target: unknown) =>
      record(target) && typeof target.target_id === 'string' && targetId.test(target.target_id)
      && Array.isArray(target.operations) && target.operations.length >= 1 && target.operations.length <= 2
      && target.operations.every(op => operations.includes(op)))
}

function utc(value: unknown): value is string {
  return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T[\d:.]+(?:Z|\+00:00)$/.test(value)
    && Number.isFinite(Date.parse(value))
}

export function verifiedResult(
  value: unknown, ticket: string, target: string, operation: Operation, kind: Kind
): Result | undefined {
  if (!record(value) || value.code !== 'completed' || value.ticket !== ticket || !record(value.result)) return
  const result = value.result
  if (result.schema_version !== 1 || result.target_id !== target || result.operation !== operation
    || typeof result.code !== 'string' || !codes.includes(result.code) || !utc(result.measured_at_utc)
    || typeof result.duration_ms !== 'number' || !Number.isInteger(result.duration_ms)
    || result.duration_ms < 0 || result.duration_ms > 5000) return
  const observation = result.observation
  if (result.code !== 'observed') return observation === undefined ? result as Result : undefined
  if (!record(observation) || observation.operation !== operation) return
  if (operation === 'tls_check') {
    if (['TLSv1.2', 'TLSv1.3'].includes(String(observation.protocol))
      && utc(observation.certificate_not_after_utc)) return result as Result
    return
  }
  if (observation.record_type === kind && Array.isArray(observation.records)
    && observation.records.length >= 1 && observation.records.length <= (kind === 'CNAME' ? 1 : 16)
    && observation.records.every((row: unknown) => record(row) && typeof row.value === 'string'
      && /^[A-Za-z0-9.:-]{1,254}$/.test(row.value)
      && (row.ttl_seconds === undefined || (typeof row.ttl_seconds === 'number'
        && Number.isInteger(row.ttl_seconds) && row.ttl_seconds >= 0 && row.ttl_seconds <= 2147483647)))) return result as Result
}

async function request(action: '' | '/run' | '/cancel', csrf: string, signal: AbortSignal, body?: object): Promise<unknown> {
  const headers: Record<string, string> = { 'X-SupportIQ': 'dashboard' }
  if (action) {
    headers['X-CSRF-Token'] = csrf
    headers['Content-Type'] = 'application/json'
  }
  const response = await fetch(prefix + action, {
    method: action ? 'POST' : 'GET', headers, credentials: 'same-origin', cache: 'no-store',
    redirect: 'error', signal: AbortSignal.any([signal, AbortSignal.timeout(5200)]),
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) return { code: response.status === 401 || response.status === 403 ? 'denied' : 'unavailable' }
  return readJson(response)
}

export function DiagnosticsPanel({ locale, csrf }: { locale: Locale; csrf: string }) {
  const t = copy[locale]
  const [catalog, setCatalog] = useState<Catalog>()
  const [targetId, setTargetId] = useState('')
  const [operation, setOperation] = useState<Operation>('dns_lookup')
  const [kind, setKind] = useState<Kind>('A')
  const [status, setStatus] = useState<keyof typeof copy.en>()
  const [result, setResult] = useState<Result>()
  const active = useRef<{ request: AbortController; ticket?: string } | null>(null)
  const target = catalog?.targets.find(item => item.target_id === targetId)
  const chosen = target?.operations.includes(operation) ? operation : target?.operations[0]

  useEffect(() => {
    const controller = new AbortController()
    void request('', csrf, controller.signal).then(value => {
      if (!controller.signal.aborted && validCatalog(value)) {
        setCatalog(value)
        setTargetId(value.targets[0]?.target_id ?? '')
      }
    }).catch(() => undefined)
    return () => {
      controller.abort()
      active.current?.request.abort()
      active.current = null
    }
  }, [csrf])

  async function run(event: FormEvent) {
    event.preventDefault()
    if (active.current || !target || !chosen) return
    const attempt: { request: AbortController; ticket?: string } = { request: new AbortController() }
    active.current = attempt
    setStatus('loading')
    setResult(undefined)
    try {
      const fresh = await request('', csrf, attempt.request.signal)
      if (active.current !== attempt) return
      if (!validCatalog(fresh) || !fresh.targets.some(item => item.target_id === target.target_id && item.operations.includes(chosen))) {
        setStatus('unavailable')
        return
      }
      attempt.ticket = fresh.ticket
      const value = await request('/run', csrf, attempt.request.signal, {
        ticket: fresh.ticket, schema_version: 1, target_id: target.target_id, operation: chosen,
        ...(chosen === 'dns_lookup' ? { record_type: kind } : {}),
      })
      if (active.current !== attempt || attempt.request.signal.aborted) return
      if (document.hidden) {
        setStatus(undefined)
        return
      }
      const accepted = verifiedResult(value, fresh.ticket, target.target_id, chosen, kind)
      setResult(accepted)
      const code = accepted?.code ?? (record(value) ? value.code : undefined)
      setStatus(typeof code === 'string' && [...codes, 'invalid', 'unavailable'].includes(code)
        ? code as keyof typeof copy.en : 'unavailable')
    } catch {
      if (active.current === attempt) setStatus('unavailable')
    } finally {
      if (active.current === attempt) active.current = null
    }
  }

  function cancel() {
    const attempt = active.current
    active.current = null
    attempt?.request.abort()
    setResult(undefined)
    setStatus('cancelled')
    if (attempt?.ticket) void request('/cancel', csrf, new AbortController().signal, {
      ticket: attempt.ticket,
    }).catch(() => undefined)
  }

  return <section className="space-y-3 rounded border p-4" aria-labelledby="diagnostic-heading">
    <h2 id="diagnostic-heading" className="font-semibold">{t.heading}</h2>
    <p className="text-ink-muted">{t.info}</p>
    {!catalog?.targets.length && <p role="status">{t.unavailable}</p>}
    {!!catalog?.targets.length && <form onSubmit={run} className="flex flex-wrap items-end gap-3">
      <label>{t.target}<select className="field block" dir="ltr" value={targetId} disabled={status === 'loading'}
        onChange={event => { setTargetId(event.target.value); setResult(undefined); setStatus(undefined) }}>
        {catalog.targets.map(item => <option key={item.target_id}>{item.target_id}</option>)}
      </select></label>
      <label>{t.operation}<select className="field block" value={chosen} disabled={status === 'loading'}
        onChange={event => { setOperation(event.target.value as Operation); setResult(undefined); setStatus(undefined) }}>
        {target?.operations.map(op => <option key={op} value={op}>{op === 'dns_lookup' ? t.dns : t.tls}</option>)}
      </select></label>
      {chosen === 'dns_lookup' && <label>{t.kind}<select className="field block" dir="ltr" value={kind} disabled={status === 'loading'}
        onChange={event => { setKind(event.target.value as Kind); setResult(undefined); setStatus(undefined) }}>
        {kinds.map(item => <option key={item}>{item}</option>)}
      </select></label>}
      <button type="submit" className="primary-action" disabled={status === 'loading'}>{t.run}</button>
      {status === 'loading' && <button type="button" className="secondary-action" onClick={cancel}>{t.cancel}</button>}
    </form>}
    {!!catalog?.targets.length && status && <p role="status">{t[status]}</p>}
    {result?.observation && <div aria-label={t.observation} className="space-y-2">
      <p>{t.measured} <bdi dir="ltr">{result.measured_at_utc}</bdi></p>
      {result.observation.operation === 'tls_check'
        ? <p><bdi dir="ltr">{result.observation.protocol}</bdi> · {t.expires} <bdi dir="ltr">{result.observation.certificate_not_after_utc}</bdi></p>
        : <table className="text-start"><thead><tr><th scope="col">{t.value}</th><th scope="col">{t.ttl}</th></tr></thead>
          <tbody>{result.observation.records.map(row => <tr key={row.value}><td><bdi dir="ltr">{row.value}</bdi></td>
            <td><bdi dir="ltr">{row.ttl_seconds ?? '—'}</bdi></td></tr>)}</tbody></table>}
    </div>}
  </section>
}
