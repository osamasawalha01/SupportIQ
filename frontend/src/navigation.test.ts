import { describe, expect, it } from 'vitest'
import { messages } from './messages'
import { dashboardSections, isLocale, locales, pagePath } from './navigation'

describe('localized navigation', () => {
  it('uses fixed internal route segments and localized page titles', () => {
    for (const locale of locales) {
      expect(pagePath(locale, 'support')).toBe(`/${locale}`)
      expect(pagePath(locale, 'overview')).toBe(`/${locale}/dashboard`)
      for (const page of dashboardSections) {
        expect(pagePath(locale, page)).toMatch(new RegExp(`^/${locale}/dashboard(?:/${page})?$`))
        expect(messages[locale].pages[page].trim()).not.toBe('')
      }
    }
  })

  it('accepts only the implemented UI locales', () => {
    expect(locales.every(isLocale)).toBe(true)
    for (const value of [undefined, 'ar-jo', 'https://example.com']) {
      expect(isLocale(value)).toBe(false)
    }
  })
})
