import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, NavLink, Route, Routes, useLocation, useParams } from 'react-router'
import { messages } from './messages'
import { dashboardSections, isLocale, pagePath } from './navigation'
import type { Locale, Page } from './navigation'
import { SupportWorkspace } from './support-workspace'
import { OwnerWorkspace } from './owner-workspace'

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/en" replace />} />
      <Route path="/:locale/*" element={<Workspace />} />
    </Routes>
  )
}

function Workspace() {
  const { locale } = useParams()
  if (!isLocale(locale)) return <Navigate to="/en" replace />
  return <Layout locale={locale} />
}

function Layout({ locale }: { locale: Locale }) {
  const copy = messages[locale]
  const location = useLocation()
  const pathname = location.pathname.replace(/\/$/, '').toLowerCase()
  const nextLocale = locale === 'en' ? 'ar' : 'en'
  const pages: Page[] = ['support', ...dashboardSections]
  const page = pages.find((current) => pagePath(locale, current) === pathname)
  const heading = page ? copy.pages[page] : copy.pageMissing
  const secure=window.location.protocol==='https:' && window.location.hostname==='localhost'
  const [admin,setAdmin]=useState(false)
  const dashboard = page !== undefined && page !== 'support'
  const previousPath = useRef(pathname)
  const [dark, setDark] = useState(() => {
    try {
      const saved = localStorage.getItem('supportiq.theme')
      if (saved === 'dark' || saved === 'light') return saved === 'dark'
    } catch { /* Storage can be disabled. */ }
    return matchMedia('(prefers-color-scheme: dark)').matches
  })

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  }, [dark])

  useEffect(() => {
    document.documentElement.lang = locale
    document.documentElement.dir = locale === 'ar' ? 'rtl' : 'ltr'
    document.title = `${heading} · SupportIQ`
    if (previousPath.current !== pathname) {
      document.getElementById('main')?.focus()
      previousPath.current = pathname
    }
  }, [locale, heading, pathname])

  return (
    <>
      <a className="skip" href="#main">{copy.skip}</a>
      <header className="border-b border-line bg-white">
        <div className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-3 px-5 py-4 sm:grid-cols-[auto_minmax(0,1fr)_auto] sm:gap-x-6 sm:px-8">
          <Link className="brand justify-self-start" to={pagePath(locale, 'support')}>
            <span className="brand-mark" aria-hidden="true">S</span>
            <bdi dir="ltr">SupportIQ</bdi>
          </Link>
          <nav aria-label={copy.navigation} className="col-span-2 row-start-2 flex flex-wrap justify-center gap-2 sm:col-span-1 sm:row-auto">
            <NavLink className="nav-link" to={pagePath(locale, 'support')} end>
              {copy.support}
            </NavLink>
            {(!secure || admin) && <NavLink className="nav-link" to={pagePath(locale, 'overview')}>
              {copy.dashboard}
            </NavLink>}
          </nav>
          <div className="flex gap-2 max-sm:col-start-2 max-sm:row-start-1">
          <button className="language-link" type="button" aria-pressed={dark}
            aria-label={locale === 'ar' ? 'الوضع الداكن' : 'Dark mode'}
            onClick={() => {
              setDark(!dark)
              try { localStorage.setItem('supportiq.theme', dark ? 'light' : 'dark') } catch { /* Session only. */ }
            }}>
            <svg width="19" height="19" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              {dark ? <><circle cx="12" cy="12" r="4"/><path d="M12 1v4m0 14v4M1 12h4m14 0h4M4 4l3 3m10 10 3 3M4 20l3-3M17 7l3-3"/></>
                : <path d="M21 14a9 9 0 0 1-11-11 9 9 0 1 0 11 11Z"/>}
            </svg>
          </button>
          <Link
            className="language-link"
            lang={nextLocale}
            dir={nextLocale === 'ar' ? 'rtl' : 'ltr'}
            to={pagePath(nextLocale, page ?? 'support')}
          >
            {copy.language}
          </Link>
          </div>
        </div>
      </header>
      <div className="mx-auto grid max-w-6xl gap-7 px-3 py-4 sm:px-8 sm:py-6 md:grid-cols-[13rem_minmax(0,1fr)]">
        {dashboard && (!secure || admin) && (
          <nav aria-label={copy.dashboard} className="flex flex-wrap items-start gap-2 md:flex-col md:items-stretch">
            {dashboardSections.map((section) => (
              <NavLink key={section} to={pagePath(locale, section)} className="nav-link" end>
                {copy.pages[section]}
              </NavLink>
            ))}
          </nav>
        )}
        <main id="main" tabIndex={-1} className={dashboard && (!secure || admin) ? 'panel' : 'min-w-0 md:col-span-2'}>
          <h1 className={page === 'support' ? 'sr-only' : 'text-3xl font-semibold sm:text-4xl'}>{secure && !admin ? 'SupportIQ' : heading}</h1>
          {!secure && page === 'support' && <SupportWorkspace locale={locale} />}
          {page && (secure || dashboard) && <OwnerWorkspace onAdmin={setAdmin} key={page==="support"?page:`${locale}:${page}`} locale={locale} page={page} />}
        </main>
      </div>
    </>
  )
}
