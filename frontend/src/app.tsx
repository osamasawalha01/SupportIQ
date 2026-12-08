import { useEffect, useRef } from 'react'
import { Link, Navigate, NavLink, Route, Routes, useLocation, useParams } from 'react-router'
import { messages } from './messages'
import { dashboardSections, isLocale, pagePath } from './navigation'
import type { Locale, Page } from './navigation'
import { SupportWorkspace } from './support-workspace'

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
  const dashboard = page !== undefined && page !== 'support'
  const previousPath = useRef(pathname)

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
          <Link className="brand col-span-2 justify-self-start sm:col-span-1" to={pagePath(locale, 'support')}>
            <span className="brand-mark" aria-hidden="true">S</span>
            <bdi dir="ltr">SupportIQ</bdi>
          </Link>
          <nav aria-label={copy.navigation} className="flex flex-wrap gap-2 sm:justify-center">
            <NavLink className="nav-link" to={pagePath(locale, 'support')} end>
              {copy.support}
            </NavLink>
            <NavLink className="nav-link" to={pagePath(locale, 'overview')}>
              {copy.dashboard}
            </NavLink>
          </nav>
          <Link
            className="language-link"
            lang={nextLocale}
            dir={nextLocale === 'ar' ? 'rtl' : 'ltr'}
            to={pagePath(nextLocale, page ?? 'support')}
          >
            {copy.language}
          </Link>
        </div>
      </header>
      <div className="mx-auto grid max-w-6xl gap-7 px-5 py-8 sm:px-8 sm:py-12 md:grid-cols-[13rem_minmax(0,1fr)]">
        {dashboard && (
          <nav aria-label={copy.dashboard} className="flex flex-wrap items-start gap-2 md:flex-col md:items-stretch">
            {dashboardSections.map((section) => (
              <NavLink key={section} to={pagePath(locale, section)} className="nav-link" end>
                {copy.pages[section]}
              </NavLink>
            ))}
          </nav>
        )}
        <main id="main" tabIndex={-1} className={`panel ${dashboard ? '' : 'md:col-span-2'}`}>
          <h1 className="text-3xl font-semibold sm:text-4xl">{heading}</h1>
          {page === 'support' && <SupportWorkspace locale={locale} />}
          {dashboard && (
            <p className="mt-4 max-w-prose text-ink-muted">
              {copy.dashboardUnavailable}
            </p>
          )}
        </main>
      </div>
    </>
  )
}
