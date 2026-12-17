import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ownerRequest, OwnerRequestError } from './api/owner'
import type { OwnerSession } from './api/owner'
import { Monitor, ProviderPanel } from './administration'
import type { Conversations, ProviderState, Selection, DashboardReceiptViews, OperationalMeasurement } from './api/generated/dashboard/types.gen'
import { useNavigate } from 'react-router'
import { Accounts } from './accounts'
import { SupportWorkspace } from './support-workspace'
import { pagePath } from './navigation'
import type { Page, Locale } from './navigation'
import { ownerCopy } from './owner-copy'
import { OwnerMetrics } from './owner-metrics'
import { DiagnosticsPanel } from './diagnostics-panel'

type Notice = 'loading' | 'denied' | 'limited' | 'expired' | 'unavailable'
const channelName = 'supportiq-owner-session'

export function OwnerWorkspace({ locale, page, onAdmin }: { locale: Locale; page: Page; onAdmin:(allowed:boolean)=>void }) {
  const navigate=useNavigate()
  const copy = ownerCopy[locale]
  const secure = location.protocol === 'https:' && location.hostname === 'localhost'
  const [session, setSession] = useState<OwnerSession>()
  const [view, setView] = useState<DashboardReceiptViews>()
  const [monitor,setMonitor] = useState<Conversations>()
  const [provider,setProvider] = useState<ProviderState>()
  const [operation, setOperation] = useState<OperationalMeasurement>()
  const [notice, setNotice] = useState<Notice>()
  const active = useRef<AbortController | null>(null)
  const authorized = useRef<OwnerSession | undefined>(undefined)
  const deadline = useRef<number>(0)
  const timeout = useRef<number | undefined>(undefined)
  const panel = useRef<HTMLDivElement>(null)
  const channel = useRef<BroadcastChannel | null>(null)
  const blocked = useRef(false)

  function hide() {
    if (panel.current) panel.current.hidden = true
  }

  function clear(message?: Notice) {
    hide()
    active.current?.abort()
    active.current = null
    authorized.current = undefined
    deadline.current = 0
    window.clearTimeout(timeout.current)
    onAdmin(false)
    setSession(undefined)
    setView(undefined)
    setMonitor(undefined)
    setProvider(undefined)
    setOperation(undefined)
    setNotice(message)
  }

  function start() {
    active.current?.abort()
    const attempt = new AbortController()
    active.current = attempt
    return attempt
  }

  function current(attempt: AbortController) {
    return active.current === attempt && !attempt.signal.aborted && !document.hidden
  }

  function accept(next: OwnerSession, checkedAt: number) {
    const expiresAt = checkedAt + next.remaining_ms
    const remaining = expiresAt - performance.now()
    if (remaining <= 0) {
      clear('expired')
      return false
    }
    authorized.current = next
    deadline.current = expiresAt
    window.clearTimeout(timeout.current)
    timeout.current = window.setTimeout(() => clear('expired'), remaining)
    onAdmin(next.role!=='user')
    setSession(next)
    return true
  }

  async function revalidate(background = false) {
    if (blocked.current || document.hidden || (background && active.current)) return
    const saved = authorized.current
    if (saved && performance.now() >= deadline.current) {
      clear('expired')
      return
    }
    const attempt = start()
    if (!background) setNotice('loading')
    try {
      const checkedAt = performance.now()
      const updated = await ownerRequest<OwnerSession>('session', attempt.signal)
      if (!current(attempt)) return
      if (saved && saved.csrf!==updated.csrf) { clear('expired'); return }
      if(updated.role==='user' && page!=='support') {
        navigate(pagePath(locale,'support'),{replace:true})
        return
      }
      const receipt = ['support','overview','conversations','settings'].includes(page) || background ? undefined
        : await ownerRequest<DashboardReceiptViews>('evaluation', attempt.signal)
      if (!current(attempt)) return
      if (!accept(updated, checkedAt)) return
      if (receipt) setView(receipt)
      if (!background && (page === 'conversations' || page === 'settings')) {
        active.current = null
        await refresh(page === 'settings' ? 'providers' : 'conversations')
        return
      }
      setNotice(undefined)
      if (panel.current) panel.current.hidden = false
    } catch (error) {
      if (!current(attempt)) return
      if (error instanceof OwnerRequestError && error.status === 401) clear(saved ? 'expired' : undefined)
      else clear('unavailable')
    } finally {
      if (active.current === attempt) active.current = null
    }
  }

  useEffect(() => {
    if (!secure) return
    const updates = new BroadcastChannel(channelName)
    channel.current = updates
    updates.onmessage = () => { blocked.current = true; clear('expired') }
    const onHide = () => {
      if(page==='support' && authorized.current) { hide(); active.current?.abort(); active.current=null }
      else clear()
    }
    const onRestore = () => { if (!document.hidden && !active.current) void revalidate() }
    const onVisibility = () => { if (document.hidden) onHide(); else onRestore() }
    window.addEventListener('pagehide', onHide)
    window.addEventListener('pageshow', onRestore)
    document.addEventListener('visibilitychange', onVisibility)
    const interval = window.setInterval(() => {
      if (authorized.current) void revalidate(true)
    }, 15_000)
    void revalidate()
    return () => {
      hide()
      active.current?.abort()
      active.current = null
      window.clearTimeout(timeout.current)
      window.clearInterval(interval)
      window.removeEventListener('pagehide', onHide)
      window.removeEventListener('pageshow', onRestore)
      document.removeEventListener('visibilitychange', onVisibility)
      updates.close()
      channel.current = null
    }
  }, [secure, page])

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const credentials = new FormData(form)
    const username = String(credentials.get('username') ?? '').trim()
    const secret = credentials.get('secret')
    form.reset()
    if (typeof secret !== 'string' || !secret) return
    blocked.current = false
    const attempt = start()
    setNotice('loading')
    try {
      const granted=await ownerRequest<OwnerSession>('login', attempt.signal, { username, secret })
      if (!current(attempt)) return
      channel.current?.postMessage('session-changed')
      if(granted.role && (granted.role==='user' ? page!=='support' : page!=='overview')){
        navigate(pagePath(locale,granted.role==='user'?'support':'overview'),{replace:true})
        return
      }
      await revalidate()
    } catch (error) {
      if (!current(attempt)) return
      clear(error instanceof OwnerRequestError && error.status === 429 ? 'limited'
        : error instanceof OwnerRequestError && error.status === 401 ? 'denied' : 'unavailable')
    } finally {
      if (active.current === attempt) active.current = null
    }
  }

  async function signOut() {
    const csrf = authorized.current?.csrf
    blocked.current = true
    clear()
    channel.current?.postMessage('session-changed')
    if (!csrf) return
    const attempt = start()
    setNotice('loading')
    try {
      await ownerRequest('logout', attempt.signal, { csrf })
      if (current(attempt)) setNotice(undefined)
    } catch {
      if (current(attempt)) setNotice('unavailable')
    } finally {
      if (active.current === attempt) active.current = null
    }
  }

  async function refresh(action: 'operations' | 'conversations' | 'providers' | 'preference' = 'operations', selected?: Selection) {
    const csrf = authorized.current?.csrf
    if (active.current || !csrf || performance.now() >= deadline.current) return
    const attempt = start()
    if (action === 'operations') setOperation(undefined)
    setNotice('loading')
    try {
      const result = await ownerRequest<OperationalMeasurement | Conversations | ProviderState>(action, attempt.signal, { csrf, selected })
      if (!current(attempt)) return
      const checkedAt = performance.now()
      const updated = await ownerRequest<OwnerSession>('session', attempt.signal)
      if (!current(attempt)) return
      if (!accept(updated, checkedAt)) return
      if ('rows' in result) setMonitor(result)
      else if ('selected' in result) setProvider(result)
      else setOperation(result)
      if (panel.current) panel.current.hidden = false
      setNotice(undefined)
    } catch (error) {
      if (current(attempt)) clear(error instanceof OwnerRequestError && error.status === 401 ? 'expired' : 'unavailable')
    } finally {
      if (active.current === attempt) active.current = null
    }
  }

  if (!secure) return <p className="mt-4 text-ink-muted">{copy.secure}</p>
  return <div className="mt-5 space-y-4">
    {notice && <p role="status" className="text-ink-muted">{copy[notice]}</p>}
    {!session && <form className="max-w-md space-y-3" onSubmit={login} autoComplete="off">
      <h2 className="text-2xl font-semibold">{copy.signIn}</h2>
      <label className="block font-medium" htmlFor="owner-name">{locale === 'ar' ? 'اسم المستخدم' : 'Username'}</label>
      <input id="owner-name" className="field" name="username" autoComplete="username" dir="auto" maxLength={48} />
      <label className="block font-medium" htmlFor="owner-secret">{copy.secret}</label>
      <input id="owner-secret" className="field" name="secret" type="password" autoComplete="current-password" maxLength={64} required />
      <p className="text-sm text-ink-muted">{locale==='ar'?'نسيت كلمة المرور؟ تواصل مع المسؤول.':'Forgot your password? Contact your Admin.'}</p>
      <button className="primary-action" type="submit" disabled={notice === 'loading'}>{copy.signIn}</button>
    </form>}
    {session && <div className="space-y-4" ref={panel} data-owner-view={page}>
      <div className="flex flex-wrap gap-3">
        {page === 'overview' && <button type="button" className="primary-action" onClick={() => void refresh()}
          disabled={notice === 'loading' || session.status?.persistence === 'disabled'}>{copy.refresh}</button>}
        {['overview','conversations','knowledge-review'].includes(page) &&
          <button type="button" className="secondary-action" disabled={notice === 'loading'} onClick={() => void refresh('conversations')}>
            {locale === 'ar' ? 'تحديث نشاط المحادثات' : 'Refresh conversation activity'}
          </button>}
        <button type="button" className="secondary-action" onClick={() => void signOut()}>{copy.signOut}</button>
      </div>
      {session.role==='user' && <Accounts key={session.csrf} ar={locale==='ar'} csrf={session.csrf} forced={session.temporary} self expired={()=>{channel.current?.postMessage('session-changed'); clear()}}/>}
      {page==='support' && !session.temporary && <SupportWorkspace key={session.csrf} csrf={session.csrf} locale={locale} />}
      {page==='settings' && provider && session.role==='admin' && <Accounts ar={locale==='ar'} csrf={session.csrf} expired={()=>clear('expired')}/>}
      {provider && page === 'settings' && <ProviderPanel state={provider} locale={locale} busy={!!notice} save={id=>void refresh('preference',id)} />}
      {monitor && <Monitor data={monitor} locale={locale} overview={page==='overview'} review={page==='knowledge-review'} />}
      {page !== 'support' && page !== 'conversations' && page !== 'settings' && <OwnerMetrics locale={locale} page={page} view={view} status={session.status} operation={operation} />}
      {page === 'overview' && <DiagnosticsPanel key={session.csrf} locale={locale} csrf={session.csrf} />}
    </div>}
  </div>
}
