import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { computeStatus, search, sourceUrl, submitFeedback } from './api/evidence'
import type { Failure } from './api/evidence'
import type { EvidenceResult, FeedbackCode, FeedbackGrant, FeedbackSubmission } from './api/generated/evidence/types.gen'
import type { Locale } from './navigation'
import { feedbackCodes, supportCopy } from './support-copy'

function searchFailure(error: Failure) {
  switch (error) {
    case 'invalid_request': case 'body_too_large': return 'invalid'
    case 'deadline_exceeded': case 'timeout': return 'timeout'
    case 'not_ready': case 'retrieval_unavailable': case 'network': return 'unavailable'
    case 'busy': return 'busy'
    default: return 'error'
  }
}

export function SupportWorkspace({ locale }: { locale: Locale }) {
  const copy = supportCopy[locale]
  const [query, setQuery] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<ReturnType<typeof searchFailure>>()
  const [result, setResult] = useState<EvidenceResult>()
  const [device, setDevice] = useState<Awaited<ReturnType<typeof computeStatus>>>()
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])
  useEffect(() => {
    const controller = new AbortController()
    void computeStatus(controller.signal).then((value) => {
      if (!controller.signal.aborted) setDevice(value)
    })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const grant = result?.feedback
    if (!grant) return
    const timer = window.setTimeout(() => {
      setResult((active) => active === result ? { ...result, feedback: null } : active)
    }, Math.min(2_147_483_647, Math.max(0, Date.parse(grant.expires_at) - Date.now())))
    return () => window.clearTimeout(timer)
  }, [result])

  async function run(event: FormEvent) {
    event.preventDefault()
    if (current.current) return
    setError(undefined)
    const length = Array.from(query).length
    if (!query.trim() || length > 2000) {
      setError('invalid')
      return
    }
    const attempt = new AbortController()
    current.current = attempt
    setResult(undefined)
    setPending(true)
    const reply = await search({ query }, attempt.signal)
    if (current.current !== attempt || attempt.signal.aborted) return
    current.current = null
    setPending(false)
    if ('data' in reply) setResult(reply.data)
    else setError(searchFailure(reply.error))
  }

  function cancel() {
    current.current?.abort()
    current.current = null
    setPending(false)
  }

  return (
    <div className="mt-6">
      {device === 'cuda_unavailable' && <p className="mb-3 text-red-900" role="alert">{copy.cudaUnavailable}</p>}
      {(device === 'cpu' || device === 'cuda') && <p className="mb-3 text-sm text-ink-muted">
        {copy.compute} <bdi dir="ltr">{device === 'cpu' ? 'CPU' : 'NVIDIA CUDA'}</bdi>
      </p>}
      <form onSubmit={run} className="grid gap-3">
        <label className="font-semibold" htmlFor="support-query">{copy.label}</label>
        <textarea id="support-query" className="field resize-y" dir="auto" rows={3} value={query}
          placeholder={copy.placeholder} onChange={(event) => setQuery(event.target.value)} />
        <div className="flex flex-wrap gap-3">
          <button className="primary-action" type="submit" disabled={pending}>{copy.search}</button>
          {pending && <button className="secondary-action" type="button" onClick={cancel}>{copy.cancel}</button>}
        </div>
      </form>
      <p className="mt-3 text-ink-muted" role="status">{pending ? copy.searching : result?.status === 'no_eligible_evidence' ? copy.empty : ''}</p>
      {error && <p className="mt-4 rounded-lg bg-red-50 p-3 text-red-900" role="alert">{copy[error]}</p>}
      {result && <section className="mt-5" aria-label={copy.results} data-evidence-result={result.request_id}>
        {result.evidence.length > 0 && <>
          <h2 className="mb-4 text-xl font-semibold">{copy.results}</h2>
          <ol className="grid gap-4">
            {result.evidence.map((item) => <li key={item.evidence_id} className="evidence-card">
              <h3 className="flex items-baseline gap-2 text-lg font-semibold"><bdi dir="ltr" className="shrink-0 text-accent">#{item.rank}</bdi><bdi dir="auto">{item.title}</bdi></h3>
              {item.headings.length > 0 && <p className="text-sm text-ink-muted" dir="auto">{item.headings.join(' / ')}</p>}
              <p className="my-4 whitespace-pre-wrap break-words" dir="auto">{item.excerpt}</p>
              <div className="text-sm text-ink-muted"><bdi>{item.attribution}</bdi> · <bdi>{item.license}</bdi></div>
              <a className="source-link" href={item.canonical_url} target="_blank" rel="noreferrer">{copy.official}</a>
              <details className="mt-2 text-sm">
                <summary className="cursor-pointer">{copy.provenance}</summary>
                <ul className="mt-2 space-y-2">{item.source_spans.map((span, index) =>
                  <li key={index}><a className="source-link" href={sourceUrl(span)} target="_blank" rel="noreferrer">
                    <bdi dir="ltr">{span.source.path}:{span.start_line}–{span.end_line}</bdi>
                  </a></li>,
                )}</ul>
              </details>
            </li>)}
          </ol>
        </>}
        {result.feedback && <Feedback key={result.request_id} result={result} grant={result.feedback} locale={locale} />}
      </section>}
    </div>
  )
}

function Feedback({ result, grant, locale }: { result: EvidenceResult; grant: FeedbackGrant; locale: Locale }) {
  const copy = supportCopy[locale]
  const [code, setCode] = useState<FeedbackCode | ''>('')
  const [citation, setCitation] = useState('')
  const [status, setStatus] = useState<'sending' | 'saved' | 'unconfirmed' | 'expired' | 'conflict' | 'citationUnavailable'>()
  const frozen = useRef<FeedbackSubmission | null>(null)
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])

  async function send(event: FormEvent) {
    event.preventDefault()
    if (current.current || !code) return
    if (Date.parse(grant.expires_at) <= Date.now()) {
      setStatus('expired')
      return
    }
    const payload = frozen.current ?? { capability: grant.capability, code, citation: citation || null }
    frozen.current = payload
    const attempt = new AbortController()
    current.current = attempt
    setStatus('sending')
    const reply = await submitFeedback(payload, attempt.signal)
    if (current.current !== attempt || attempt.signal.aborted) return
    current.current = null
    if ('data' in reply) setStatus('saved')
    else if (reply.error === 'invalid_feedback_capability') setStatus('expired')
    else if (reply.error === 'feedback_conflict') setStatus('conflict')
    else if (reply.error === 'feedback_citation_unavailable') setStatus('citationUnavailable')
    else setStatus('unconfirmed')
  }

  const terminal = status === 'saved' || status === 'expired' || status === 'conflict' || status === 'citationUnavailable'
  return <div className="mt-6 border-t border-line pt-5">
    <h2 className="text-lg font-semibold">{copy.feedback}</h2>
    {!terminal && <form className="mt-3 grid max-w-2xl gap-3" onSubmit={send}>
      <label htmlFor="feedback-code">{copy.reason}</label>
      <select id="feedback-code" className="field" required disabled={Boolean(status)} value={code}
        onChange={(event) => setCode(feedbackCodes.find((value) => value === event.target.value) ?? '')}>
        <option value="">{copy.select}</option>
        {feedbackCodes.map((value) => <option key={value} value={value}>{copy.codes[value]}</option>)}
      </select>
      {result.evidence.length > 0 && <>
        <label htmlFor="feedback-citation">{copy.citation}</label>
        <select id="feedback-citation" className="field" disabled={Boolean(status)} value={citation} onChange={(event) => setCitation(event.target.value)}>
          <option value="">{copy.general}</option>
          {result.evidence.map((item) => <option key={item.evidence_id} dir="auto" value={item.chunk_id}>#{item.rank} · {item.title}</option>)}
        </select>
      </>}
      <button className="secondary-action justify-self-start" type="submit" disabled={!code || status === 'sending'}>
        {status === 'unconfirmed' ? copy.retry : copy.send}
      </button>
    </form>}
    <p className="mt-2 text-ink-muted" role="status">{status ? copy[status] : ''}</p>
  </div>
}
