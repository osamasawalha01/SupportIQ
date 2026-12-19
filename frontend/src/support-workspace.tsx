import { streamTurn } from './api/chat'
import { privatePost, OwnerRequestError } from './api/owner'
import { chatCopy } from './chat-copy'
import { clearGrant, newChat, privateTurn, startTurn, updateChat } from './conversation'
import type { ContextMode, Conversation, Turn } from './conversation'
import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { computeStatus, recordEvent, search, sourceUrl, submitFeedback } from './api/evidence'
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

export function SupportWorkspace({ locale,csrf }: { locale: Locale; csrf?:string }) {
  const copy = supportCopy[locale]
  const [query, setQuery] = useState('')
  const labels = chatCopy[locale]
  const [chats, setChats] = useState<Conversation[]>(() => [newChat()])
  const chat = chats[0]!
  const latest = chat.turns.at(-1)
  const pending = latest?.state === 'searching'
  const [context, setContext] = useState(true)
  const [contextMode, setContextMode] = useState<ContextMode>('auto')
  const [tracking, setTracking] = useState(false)
  const [unsynced, setUnsynced] = useState(false)
  const [changing, setChanging] = useState(false)
  const [invalid, setInvalid] = useState('')
  const input = useRef<HTMLTextAreaElement>(null)
  const feed = useRef<HTMLDivElement>(null)
  const [device, setDevice] = useState<Awaited<ReturnType<typeof computeStatus>>>()
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])
  useEffect(() => {
    if(csrf) return
    const controller = new AbortController()
    void computeStatus(controller.signal, setTracking).then((value) => {
      if (!controller.signal.aborted) setDevice(value)
    })
    return () => controller.abort()
  }, [csrf])


  useEffect(() => {
    const el = feed.current
    if (el && el.lastElementChild instanceof HTMLElement) el.scrollTop = el.lastElementChild.offsetTop
  }, [latest?.id, latest?.state])

  useEffect(() => {
    const grants = chats.flatMap(c => c.turns).flatMap(t => t.result?.feedback
      ? [{ id: t.id, expires: Date.parse(t.result.feedback.expires_at) }] : [])
    const first = grants.sort((a, b) => a.expires - b.expires)[0]
    if (!first) return
    const timer = window.setTimeout(() => {
      setChats(all => clearGrant(all, first.id, 'expired'))
    }, Math.min(2_147_483_647, Math.max(0, first.expires - Date.now())))
    return () => window.clearTimeout(timer)
  }, [chats])

  function change(next: Conversation, remove = false) {
    current.current?.abort()
    current.current = null
    setQuery('')
    setInvalid('')
    setContext(true)
    setContextMode('auto')
    const rest = chats.filter(c => c.id !== next.id)
    const discarded = remove ? next : rest[7]
    if (csrf && discarded?.handle) void privatePost('chat/delete', csrf, {
      conversation: discarded.handle, thread: discarded.id,
    }).catch(() => setUnsynced(true))
    setChats(remove ? (rest.length ? rest : [newChat()]) : [next, ...rest].slice(0, 8))
    input.current?.focus()
  }

  function put(turn: Turn, resetContext = false) {
    setChats(all => all.map(c => c.id === chat.id ? updateChat(c, turn, resetContext) : c))
  }

  function resolve() {
    setChats([{ ...chat, resolved: !chat.resolved, contextBoundary: latest?.id }, ...chats.slice(1)])
    setContextMode('auto')
    if(csrf && chat.handle) {
      setChanging(true)
      void privatePost('chat/event',csrf,{conversation:chat.handle,thread:chat.id,kind:chat.resolved?'reopened':'resolved'})
        .catch(()=>setUnsynced(true)).finally(()=>setChanging(false))
    } else if (!csrf && tracking) void recordEvent({ conversation: chat.id, kind: chat.resolved ? 'reopened' : 'resolved' })
      .then(ok => { if (!ok) setUnsynced(true) })
  }

  async function run(replay?: Turn) {
    if (current.current || changing) return
    const text = replay?.request.query ?? query
    if (!text.trim() || Array.from(text).length > 2000) {
      setInvalid(copy.invalid)
      return
    }
    const boundary = chat.turns.findIndex(turn => turn.id === chat.contextBoundary)
    const history = chat.turns.slice(boundary + 1)
    const turn = csrf ? privateTurn(text, chat, contextMode, replay)
      : startTurn(text, history, context && !chat.resolved, replay?.request)
    if (turn.request.previous_question && Array.from(turn.request.previous_question + '\n' + turn.request.query).length > 2000) {
      setInvalid(labels.tooLong)
      return
    }
    setInvalid('')
    if (!replay) setQuery('')
    if (csrf) setContextMode('auto')
    put(turn, Boolean(csrf) && contextMode === 'off')
    input.current?.focus()
    if (turn.state !== 'searching') {
      const ar = /\p{Script=Arabic}/u.test(text)
      if (tracking) void recordEvent({ conversation: chat.id, kind: turn.state === 'greeting' ? 'greeting' : 'clarification',
        language: ar ? /[a-z]/i.test(text) ? 'mixed' : 'ar' : 'en' }).then(ok => { if (!ok) setUnsynced(true) })
      return
    }
    const attempt = new AbortController()
    current.current = attempt
    if(csrf) {
      const live=()=>current.current===attempt && !attempt.signal.aborted
      try {
        await streamTurn(csrf,chat.id,chat.handle,turn,attempt.signal,(handle,enabled)=>{
          if(!live()) return
          setTracking(enabled)
          setChats(all=>all.map(c=>c.id===chat.id?{...c,handle}:c))
        },next=>{if(live()) put(next)},()=>setUnsynced(true),locale==='ar')
      } catch {
        if(live()) put({...turn,state:'failed',error:'network'})
      } finally { if(live()) current.current=null }
      return
    }
    const start = performance.now()
    const reply = await search(tracking ? { ...turn.request, conversation: chat.id } : turn.request, attempt.signal)
    if (current.current !== attempt || attempt.signal.aborted) return
    current.current = null
    const elapsed = Math.round(performance.now() - start)
    put('data' in reply ? { ...turn, state: 'sources', result: reply.data, elapsed }
      : { ...turn, state: 'failed', error: reply.error, elapsed })
  }

  function cancel() {
    current.current?.abort()
    current.current = null
    if (latest) put({ ...latest, state: 'cancelled',answer:undefined,progress:undefined })
    input.current?.focus()
  }

  return <div className="chat-layout">
    <aside className="chat-rail">
      <button className="primary-action w-full" onClick={() => change(newChat())} disabled={!latest || pending}>＋ {labels.newChat}</button>
      <h2 className="mt-5 mb-2 text-sm font-semibold text-ink-muted">{labels.history}</h2>
      <div className="chat-list">{chats.map(c => <button key={c.id} className="nav-link" aria-current={chat.id === c.id ? 'page' : undefined}
        disabled={pending} onClick={() => { if (chat.id !== c.id) change(c) }}>
        <span className="truncate" dir="auto">{c.turns[0]?.request.query ?? labels.newChat}</span>
        {c.resolved && <span aria-label={labels.resolved}>✓</span>}
      </button>)}</div>
      <p className="mt-4 text-xs leading-5 text-ink-muted">{csrf
        ? locale === 'ar' ? 'تعرض علامة التبويب حتى ٨ محادثات و٣٠ تبادلًا لكل محادثة. يمسح التحديث العرض، وقد يبقى سياق محدود في ذاكرة الخادم حتى انتهاء الجلسة.'
          : 'This tab shows up to 8 chats and 30 exchanges per chat. Refresh clears the view. Limited context may remain in server memory until the session ends.'
        : labels.temporary}</p>
      {latest && <button className="mt-3 min-h-10 text-sm underline" disabled={pending} onClick={() => change(chat, true)}>{labels.remove}</button>}
    </aside>
    <section className="chat-body">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
        <h2 className="text-xl font-semibold">{csrf ? (locale==='ar'?'آدم · مساعد ذكاء اصطناعي':'Adam · AI assistant') : labels.mode}</h2>
        {latest && !pending && <button className="secondary-action text-sm" disabled={changing} aria-pressed={chat.resolved}
          onClick={resolve}>
          {chat.resolved ? '✓ ' + labels.reopen : labels.resolve}</button>}
      </div>
      <p className="py-3 text-sm text-ink-muted">{csrf ? (locale==='ar'?'الإجابات التقنية المولّدة معطّلة. يمكنني البحث عن مراجع وتسجيل الملاحظات للمراجعة.':'Generated technical answers are off. I can find references and collect feedback for review.') : labels.policy}</p>
      {tracking && <p className="text-xs text-ink-muted">{locale === 'ar' ? 'تُحفظ بيانات النشاط دون نص الرسائل. لا يؤدي حذف المحادثة إلى حذف بيانات النشاط.' : 'Activity metadata is saved without message text. Deleting a chat keeps that metadata.'}</p>}
      {unsynced && <p role="alert">{locale === 'ar' ? 'تعذّر تأكيد حفظ بعض التغييرات.' : 'Some activity updates could not be confirmed.'}</p>}
      <div ref={feed} className="chat-feed" aria-label={labels.history} role="region" tabIndex={0}>
        {!latest && <div className="welcome">
          <svg viewBox="0 0 48 48" aria-hidden="true" width="48" height="48" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M9 7h30a5 5 0 0 1 5 5v19a5 5 0 0 1-5 5H23L12 44v-8H9a5 5 0 0 1-5-5V12a5 5 0 0 1 5-5Z"/><path d="M14 17h20M14 25h12"/></svg>
          <h2 className="text-3xl font-semibold tracking-tight">{labels.welcome}</h2>
          <div className="flex flex-wrap justify-center gap-2">{labels.examples.map(example =>
            <button className="secondary-action text-sm" key={example} onClick={() => { setQuery(example); input.current?.focus() }}>{example}</button>)}</div>
        </div>}
        {chat.turns.map(turn => <Message key={turn.id} csrf={csrf} handle={chat.handle} turn={turn} locale={locale} active={turn === latest}
          onSaved={() => setChats(all => clearGrant(all, turn.id, 'saved'))} />)}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm text-ink-muted">
        {csrf ? <>
          <label className="flex flex-wrap items-center gap-2">{labels.contextMode}
            <select className="field" value={contextMode} disabled={pending} onChange={e => setContextMode(e.target.value as ContextMode)}>
              <option value="auto">{labels.auto}</option>
              <option value="continue">{labels.continueIssue}</option>
              <option value="off">{labels.fresh}</option>
            </select>
          </label>
          <details><summary>{labels.human}</summary><p>{labels.humanHelp}</p></details>
        </> : <label className="flex items-center gap-2"><input type="checkbox" checked={context} onChange={e => setContext(e.target.checked)} />{labels.context}</label>}
        {latest && !pending && !['greeting','clarify'].includes(latest.state) &&
          <button className="min-h-10 text-accent underline" disabled={changing} onClick={() => void run(latest)}>↻ {labels.again}</button>}
      </div>
      {invalid && <p role="alert">{invalid}</p>}
      <form className="composer" onSubmit={e => { e.preventDefault(); void run() }}>
        <label className="sr-only" htmlFor="support-query">{copy.label}</label>
        <textarea ref={input} id="support-query" dir="auto" rows={2} value={query} disabled={changing} autoComplete="off"
          placeholder={copy.placeholder} onChange={e => setQuery(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void run() }
            if (e.key === 'Escape' && pending) cancel()
          }} />
        {pending ? <button className="secondary-action" type="button" onClick={cancel}>{copy.cancel}</button>
          : <button className="primary-action" disabled={changing} type="submit">{copy.search}</button>}
      </form>
      <div className="mt-3 flex flex-wrap justify-between gap-2 text-xs text-ink-muted">
        <span>{labels.privacy}</span>
        {device === 'cuda_unavailable' ? <p role="alert">{copy.cudaUnavailable}</p>
          : device && <span>{copy.compute} <bdi dir="ltr">{device === 'cpu' ? 'CPU' : 'NVIDIA CUDA'}</bdi></span>}
      </div>
    </section>
  </div>
}

type Access={csrf?:string;handle?:string}
function Message({ csrf,handle,turn, locale, active, onSaved }: Access & { turn: Turn; locale: Locale; active: boolean; onSaved: () => void }) {
  const { result, request, state, error } = turn
  const language = /\p{Script=Arabic}/u.test(request.query) ? 'ar' : /[a-z]/i.test(request.query) ? 'en' : locale
  const text = chatCopy[language]
  const copy = supportCopy[locale]
  const [expanded, setExpanded] = useState(false)
  const [rating, setRating] = useState(false)
  const info = turn.answer ?? turn.progress ?? (state === 'greeting' ? text.greet : state === 'clarify' ? text.clarify
    : state === 'cancelled' ? text.cancelled : state === 'searching' ? copy.searching
    : error ? (error === 'integrity_error' ? text.integrity : supportCopy[language][searchFailure(error)])
    : result?.evidence.length ? text.found : supportCopy[language].empty)
  return <article className="turn">
    <p className="user-message" dir="auto">{request.query}</p>
    {turn.usedContext && <p className="text-xs text-ink-muted">{text.used}</p>}
    {!csrf && request.previous_question && <p className="text-xs text-ink-muted">{text.used} · <bdi>{request.previous_question}</bdi></p>}
    {csrf && <strong>{language==='ar'?'آدم':'Adam'}</strong>}
    <p className="whitespace-pre-wrap" dir="auto" role={active ? error ? 'alert' : 'status' : undefined}>{info}</p>
    {result && <section aria-label={copy.results} data-evidence-result={active ? result.request_id : undefined}>
      {result.evidence.length > 0 && <details className="sources" onToggle={e => setExpanded(e.currentTarget.open)}>
        <summary>{chatCopy[locale].sources} ({result.evidence.length}) · <bdi>{Math.round(result.retrieval_ms)} ms</bdi></summary>
        {(active || expanded) && <Sources result={result} locale={locale} />}
      </details>}
      {result.feedback ? active
        ? <Feedback csrf={csrf} handle={handle} result={result} grant={result.feedback} locale={locale} onSaved={onSaved} />
        : <details onToggle={e => setRating(e.currentTarget.open)}>
          <summary className="text-sm text-ink-muted">{copy.feedback}</summary>
          {rating && <Feedback csrf={csrf} handle={handle} result={result} grant={result.feedback} locale={locale} onSaved={onSaved} />}
        </details>
        : <p className="text-xs text-ink-muted" aria-live="polite">{turn.feedbackStatus ? copy[turn.feedbackStatus] : chatCopy[locale].unavailable}</p>}
    </section>}
  </article>
}

function Sources({ result, locale }: { result: EvidenceResult; locale: Locale }) {
  const copy = supportCopy[locale]
  return <ol className="grid gap-4">
            {result.evidence.map((item) => <li key={item.evidence_id} className="evidence-card">
              <h3 className="flex items-baseline gap-2 text-lg font-semibold"><bdi dir="ltr" className="shrink-0 text-accent">#{item.rank}</bdi><bdi dir="auto">{item.title}</bdi></h3>
              {item.headings.length > 0 && <p className="text-sm text-ink-muted" dir="auto">{item.headings.join(' / ')}</p>}
              <p className="my-4 whitespace-pre-wrap break-words" dir="auto">{item.excerpt ?? item.evidence_id}</p>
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
}

function Feedback({ csrf,handle,result, grant, locale, onSaved }: Access & { result: EvidenceResult; grant: FeedbackGrant; locale: Locale; onSaved: () => void }) {
  const copy = supportCopy[locale]
  const id = useId()
  const [code, setCode] = useState<FeedbackCode | ''>('')
  const [citation, setCitation] = useState('')
  const [status, setStatus] = useState<'sending' | 'unconfirmed' | 'expired' | 'conflict' | 'citationUnavailable'>()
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
    if(csrf) {
      try {
        await privatePost('chat/feedback',csrf,{...payload,conversation:handle},attempt.signal)
        if(!attempt.signal.aborted) onSaved()
      } catch(error) {
        if(!attempt.signal.aborted) setStatus(error instanceof OwnerRequestError && error.status===403?'expired':
          error instanceof OwnerRequestError && error.status===409?'conflict':'unconfirmed')
      } finally {current.current=null}
      return
    }
    const reply = await submitFeedback(payload, attempt.signal)
    if (current.current !== attempt || attempt.signal.aborted) return
    current.current = null
    if ('data' in reply) onSaved()
    else if (reply.error === 'invalid_feedback_capability') setStatus('expired')
    else if (reply.error === 'feedback_conflict') setStatus('conflict')
    else if (reply.error === 'feedback_citation_unavailable') setStatus('citationUnavailable')
    else setStatus('unconfirmed')
  }

  const terminal = status === 'expired' || status === 'conflict' || status === 'citationUnavailable'
  return <div className="mt-3 border-t border-line pt-2">
    <h3 className="font-semibold">{copy.feedback}</h3>
    {csrf && !grant.temporary && <p className="text-sm text-ink-muted">{locale==='ar'?'لإبلاغ فريق المراجعة عن نقص في المعلومات، اختر «تفصيل مفقود». لا تتوفر محادثة مباشرة مع موظف.':'Choose “Missing detail” to flag a gap for review. Live handoff is unavailable.'}</p>}
    {grant.temporary && <p className="text-xs text-ink-muted">{chatCopy[locale].session}</p>}
    {!terminal && <form className="rating-form" onSubmit={send}>
      <label htmlFor={id + '-reason'}>{copy.reason}</label>
      <select id={id + '-reason'} className="field" required disabled={Boolean(status)} value={code}
        onChange={(event) => setCode(feedbackCodes.find((value) => value === event.target.value) ?? '')}>
        <option value="">{copy.select}</option>
        {feedbackCodes.map((value) => <option key={value} value={value}>{copy.codes[value]}</option>)}
      </select>
      {result.evidence.length > 0 && <>
        <label htmlFor={id + '-citation'}>{copy.citation}</label>
        <select id={id + '-citation'} className="field" disabled={Boolean(status)} value={citation} onChange={(event) => setCitation(event.target.value)}>
          <option value="">{copy.general}</option>
          {result.evidence.map((item) => <option key={item.evidence_id} dir="auto" value={item.chunk_id}>#{item.rank} · {item.title}</option>)}
        </select>
      </>}
      {csrf && !grant.temporary && !status && <button type="button" className="secondary-action justify-self-start" onClick={()=>{setCode('missing_detail');setCitation('')}}>{locale==='ar'?'اختيار الإبلاغ عن نقص للمراجعة':'Select gap for review'}</button>}
      <button className="secondary-action justify-self-start" type="submit" disabled={!code || status === 'sending'}>
        {status === 'unconfirmed' ? copy.retry : copy.send}
      </button>
    </form>}
    {status && <p className="mt-2 text-ink-muted" role="status">{copy[status]}</p>}
  </div>
}
