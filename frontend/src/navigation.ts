export const locales = ['en', 'ar'] as const
export type Locale = (typeof locales)[number]

export const dashboardSections = [
  'overview',
  'conversations',
  'retrieval-quality',
  'knowledge-review',
  'corpus-and-experiments',
  'settings',
] as const

export type DashboardSection = (typeof dashboardSections)[number]
export type Page = 'support' | DashboardSection

export function isLocale(value?: string): value is Locale {
  return locales.some((locale) => locale === value)
}

export function pagePath(locale: Locale, page: Page): string {
  if (page === 'support') return `/${locale}`
  if (page === 'overview') return `/${locale}/dashboard`
  return `/${locale}/dashboard/${page}`
}
