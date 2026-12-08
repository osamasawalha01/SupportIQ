import { expect, test as base } from '@playwright/test'
import { preview } from 'vite'

const test = base.extend<{ offlineRequests: void }, { origin: string }>({
  // Playwright discovers fixture dependencies from this destructured parameter.
  origin: [async ({}, use) => {
    const server = await preview({ preview: { host: '127.0.0.1', port: 0 } })
    try {
      const address = server.httpServer.address()
      if (!address || typeof address === 'string') throw new Error('Local preview did not open a TCP port')
      await use(`http://127.0.0.1:${address.port}`)
    } finally {
      await server.close()
    }
  }, { scope: 'worker' }],
  offlineRequests: [async ({ page, origin }, use) => {
    const unexpected: string[] = []
    await page.route('**/*', async (route) => {
      const url = new URL(route.request().url())
      if (url.origin !== origin || url.pathname.startsWith('/v1/')) {
        unexpected.push(url.origin + url.pathname)
        await route.abort()
      } else {
        await route.continue()
      }
    })
    await use()
    expect(unexpected).toEqual([])
  }, { auto: true }],
})

test('loads the English workspace with keyboard access to main content', async ({ page, origin }) => {
  await page.goto(origin)
  await expect(page).toHaveURL(/\/en$/)
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await expect(page.locator('html')).toHaveAttribute('dir', 'ltr')
  await expect(page.getByRole('heading', { name: 'Evidence search' })).toBeVisible()
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Skip to main content' })
  await expect(skip).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('main')).toBeFocused()
})

test('preserves the dashboard route when switching languages and reflows at 320 px', async ({ page, origin }) => {
  await page.setViewportSize({ width: 320, height: 700 })
  await page.goto(`${origin}/en/dashboard/retrieval-quality`)
  await page.getByRole('link', { name: 'العربية' }).click()

  await expect(page).toHaveURL(/\/ar\/dashboard\/retrieval-quality$/)
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar')
  await expect(page.locator('header bdi')).toHaveAttribute('dir', 'ltr')
  await expect(page.getByRole('heading', { name: 'جودة الاسترجاع' })).toBeVisible()
  await expect(page.getByRole('main')).toBeFocused()
  await expect(page.getByRole('link', { name: 'جودة الاسترجاع' })).toHaveAttribute('aria-current', 'page')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)

  await page.getByRole('link', { name: 'مراجعة المعرفة' }).click()
  await expect(page.getByRole('heading', { name: 'مراجعة المعرفة' })).toBeVisible()
  await page.getByRole('link', { name: 'مجموعة الوثائق والتجارب' }).click()
  await expect(page.getByRole('heading', { name: 'مجموعة الوثائق والتجارب' })).toBeVisible()
  await page.getByRole('link', { name: 'نظرة عامة' }).click()
  await expect(page.getByRole('heading', { name: 'نظرة عامة' })).toBeVisible()
  await page.getByRole('link', { name: 'English' }).click()
  await expect(page).toHaveURL(/\/en\/dashboard$/)
})
