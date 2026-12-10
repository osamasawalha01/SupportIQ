import { mkdir, readFile } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { expect, test as base } from '@playwright/test'
import type { DashboardReceiptViews } from '../src/api/generated/dashboard/types.gen'

const origin = 'https://localhost:8443'
const prefix = '/v1/browser-dashboard/'
const csrf = 'c'.repeat(43)
const fraction = { numerator: 99, denominator: 120 }
const comparison = { baseline: { numerator: 93, denominator: 120 }, promoted: fraction }
const digest = 'a'.repeat(64)
const receipt = {
  schema_version: 1, runtime_generation: 'disabled', runtime_generation_metrics: 'unavailable',
  independent_adjudication: 'pending', held_out_evaluation: 'deferred',
  retrieval: { kind: 'historical_development', receipt_sha256: digest, comparison_sha256: digest, release_id: 'test-release',
    benchmark_version: 'fixture-benchmark', benchmark_sha256: digest, scorer_version: '1', promoted_profile_sha256: digest,
    baseline_profile_sha256: digest, baseline_budget: 2000, promoted_budget: 3000, scenario_groups: 60, scenario_families: 48,
    coverage: Object.fromEntries(['overall', 'straightforward', 'multi_document', 'en', 'msa', 'ar_jo', 'ar_en_mixed'].map((key) => [key, comparison])),
    promoted_evidence_availability: { numerator: 240, denominator: 240 }, paired_gains: 6, paired_losses: 0,
    baseline_latency: { requests: 30, warm_requests: 29, warm_http_p95_ms: 86 },
    promoted_latency: { requests: 30, warm_requests: 29, warm_http_p95_ms: 99 },
  },
  corpus: { kind: 'release_manifest', verification: 'manifest_only', manifest_sha256: digest, release_id: 'test-release',
    upstream_commit: 'b'.repeat(40), articles: 152, chunks: 1243, restricted_articles: fraction, restricted_chunks: fraction },
  grouping: { kind: 'synthetic_evaluation', partition: 'acceptance', label_review: 'ai_assisted_pending_human_review',
    automated_merge_status: 'rejected', acceptance_sha256: digest, performance_sha256: digest, dataset_freeze_sha256: digest,
    observations: 80, precision: { numerator: 24, denominator: 52 }, eligible_pair_recall: { numerator: 24, denominator: 65 },
    false_merges: 28, benchmark_rows: 10000, grouping_seconds: 0.05, additional_working_set_mib_upper_bound: 0.95 },
  local_generation: { state: 'unavailable', reason: 'missing' }, groq_generation: { state: 'unavailable', reason: 'missing' },
} satisfies DashboardReceiptViews

type Harness = { owner: boolean; suppressed: boolean; operations: number; remaining: number; delay?: Promise<void>; evaluationDelay?: () => Promise<void>;
  diagnostics?: boolean; diagnosticRuns?: number; diagnosticCancels?: number; diagnosticDelay?: Promise<void> }

const test = base.extend<{ harness: Harness }>({
  harness: async ({ context }, use) => {
    // Browser-only fixture. Every request is fulfilled locally without a TLS connection.
    const state: Harness = { owner: false, suppressed: false, operations: 0, remaining: 300_000 }
    await context.route('**/*', async (route) => {
      const url = new URL(route.request().url())
      if (url.origin !== origin) return route.abort()
      const path = url.pathname
      if (path.startsWith(prefix)) {
        const action = path.slice(prefix.length)
        expect(route.request().headers()['x-supportiq']).toBe('dashboard')
        if (action === 'login') state.owner = true
        if (!state.owner) return route.fulfill({ status: 401, json: { error: 'session_required' } })
        if (action === 'logout') {
          expect(route.request().headers()['x-csrf-token']).toBe(csrf)
          state.owner = false
          return route.fulfill({ status: 204 })
        }
        if (action === 'operations') {
          expect(route.request().headers()['x-csrf-token']).toBe(csrf)
          state.operations++
          await state.delay
          return route.fulfill({ json: { schema_version: 1, kind: 'operational', cohort: { schema_version: 1, week_start_utc: '2026-12-07' },
            metric: 'no_eligible_evidence_rate', ...(state.suppressed ? { state: 'suppressed' } : { state: 'visible', value: { numerator: 3, denominator: 8 } }),
          } }).catch(() => {})
        }
        if (action === 'evaluation') {
          await state.evaluationDelay?.()
          return route.fulfill({ json: receipt })
        }
        if (action.startsWith('diagnostics')) {
          if (!state.diagnostics) return route.fulfill({ status: 404 })
          const ticket = '00000000-0000-4000-8000-000000000001'
          if (action === 'diagnostics') return route.fulfill({
            json: { code: 'ready', ticket, targets: [{ target_id: 'edge', operations: ['dns_lookup', 'tls_check'] }] },
          })
          expect(route.request().headers()['x-csrf-token']).toBe(csrf)
          const payload = route.request().postDataJSON()
          expect(payload.ticket).toBe(ticket)
          if (action === 'diagnostics/cancel') {
            state.diagnosticCancels = (state.diagnosticCancels ?? 0) + 1
            return route.fulfill({ json: { code: 'cancelled' } })
          }
          state.diagnosticRuns = (state.diagnosticRuns ?? 0) + 1
          await state.diagnosticDelay
          return route.fulfill({ json: { code: 'completed', ticket, result: {
            schema_version: 1, target_id: payload.target_id, operation: 'dns_lookup', code: 'observed',
            measured_at_utc: '2030-01-01T00:00:00Z', duration_ms: 12,
            observation: { operation: 'dns_lookup', record_type: 'AAAA', records: [{ value: '2001:db8::1', ttl_seconds: 60 }] },
          } } }).catch(() => {})
        }
        return route.fulfill({ json: { csrf, remaining_ms: state.remaining, status: { schema_version: 1, status: 'ready', persistence: 'configured' } } })
      }
      if (/^\/assets\/[A-Za-z0-9_.-]+\.(js|css)$/.test(path)) {
        return route.fulfill({ body: await readFile(resolve('dist', path.slice(1))), contentType: path.endsWith('.js') ? 'text/javascript' : 'text/css' })
      }
      return route.fulfill({ body: await readFile(resolve('dist/index.html')), contentType: 'text/html' })
    })
    await use(state)
  },
})

test('gates four bilingual pages and renders receipt provenance', async ({ page, harness }) => {
  await page.goto(`${origin}/en/dashboard/retrieval-quality`)
  await expect(page.getByRole('table')).toHaveCount(0)
  await page.getByLabel('Owner secret').fill('synthetic secret')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('table')).toContainText('99 / 120')
  await expect(page.getByText('fixture-benchmark', { exact: true })).toBeHidden()
  await page.getByText('Provenance', { exact: true }).click()
  await expect(page.getByText('fixture-benchmark', { exact: true })).toBeVisible()
  const artifacts = process.env.SUPPORTIQ_PHASE53_FIXTURES
  if (artifacts) {
    await mkdir(artifacts, { recursive: true })
    await page.screenshot({ path: join(artifacts, 'owner-fixture-en.png'), fullPage: true })
  }
  await page.getByRole('link', { name: 'Knowledge review' }).click()
  await expect(page.getByText('Automatic merging rejected')).toBeVisible()
  await page.getByRole('link', { name: 'Corpus & experiments' }).click()
  await expect(page.getByText('1,243', { exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'العربية' }).click()
  await page.setViewportSize({ width: 320, height: 840 })
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
  await page.getByRole('link', { name: 'نظرة عامة' }).click()
  await expect(page.getByRole('main')).toBeFocused()
  const refresh = page.getByRole('button', { name: 'حدّث البيانات التشغيلية' })
  await expect(refresh).toBeEnabled()
  expect(harness.operations).toBe(0)
  await refresh.click()
  await expect(page.locator('[data-operational-state]')).toHaveAttribute('data-operational-state', 'visible')
  if (artifacts) await page.screenshot({ path: join(artifacts, 'owner-fixture-ar.png'), fullPage: true })
  harness.suppressed = true
  await refresh.click()
  await expect(page.locator('[data-operational-state]')).toHaveText('محجوب')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
})

test('withholds a receipt arriving after the session deadline', async ({ page, harness }) => {
  harness.owner = true
  harness.remaining = 50
  harness.evaluationDelay = () => new Promise<void>((resolve) => setTimeout(resolve, 300))
  await page.addInitScript(() => {
    new MutationObserver(() => {
      if (document.querySelector('[data-owner-view]')) document.documentElement.dataset.ownerViewDisclosed = 'true'
    }).observe(document, { childList: true, subtree: true })
  })
  await page.goto(`${origin}/en/dashboard/retrieval-quality`)
  await expect(page.getByText('Owner access expired. Sign in again.')).toBeVisible()
  await expect(page.getByRole('table')).toHaveCount(0)
  expect(await page.locator('html').getAttribute('data-owner-view-disclosed')).toBeNull()
})

test('runs an explicit Arabic diagnostic and isolates its technical literals', async ({ page, harness }) => {
  harness.owner = true
  harness.diagnostics = true
  await page.setViewportSize({ width: 320, height: 840 })
  await page.goto(`${origin}/ar/dashboard`)
  await page.getByLabel('نوع السجل').selectOption('AAAA')
  expect(harness.diagnosticRuns ?? 0).toBe(0)
  const run = page.getByRole('button', { name: 'شغّل الفحص' })
  await run.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByText('2001:db8::1')).toHaveAttribute('dir', 'ltr')
  await expect(page.getByRole('status')).toContainText('سُجّلت الملاحظة')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
})

test('cancels a pending diagnostic and withholds its delayed reply', async ({ page, harness }) => {
  harness.owner = true
  harness.diagnostics = true
  let release = () => {}
  harness.diagnosticDelay = new Promise<void>(resolve => { release = resolve })
  try {
    await page.goto(`${origin}/en/dashboard`)
    await page.getByLabel('Record type').selectOption('AAAA')
    await page.getByRole('button', { name: 'Run check' }).click()
    await expect.poll(() => harness.diagnosticRuns).toBe(1)
    await page.getByRole('button', { name: 'Cancel check' }).click()
    await expect.poll(() => harness.diagnosticCancels).toBe(1)
    release()
    await expect(page.getByRole('status')).toContainText('Diagnostic cancelled')
    await expect(page.getByText('2001:db8::1')).toHaveCount(0)
  } finally { release() }
})

test('discards a diagnostic reply while hidden and allows another check', async ({ page, harness }) => {
  harness.owner = true
  harness.diagnostics = true
  let release = () => {}
  harness.diagnosticDelay = new Promise<void>(resolve => { release = resolve })
  try {
    await page.goto(`${origin}/en/dashboard`)
    await page.getByLabel('Record type').selectOption('AAAA')
    const run = page.getByRole('button', { name: 'Run check' })
    await run.click()
    await expect.poll(() => harness.diagnosticRuns).toBe(1)
    // Model a reply arriving before the owner workspace processes visibilitychange.
    await page.evaluate(() => Object.defineProperty(document, 'hidden', { configurable: true, value: true }))
    release()
    await expect(run).toBeEnabled()
    await expect(page.getByText('2001:db8::1')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Cancel check' })).toHaveCount(0)
    await page.evaluate(() => Object.defineProperty(document, 'hidden', { configurable: true, value: false }))
    await run.click()
    await expect(page.getByText('2001:db8::1')).toBeVisible()
  } finally { release() }
})

test('clears protected results after logout, history restore, expiry and delayed responses', async ({ page, context, harness }) => {
  harness.owner = true
  await page.goto(`${origin}/en/dashboard`)
  const other = await context.newPage()
  await other.goto(`${origin}/en/dashboard/knowledge-review`)
  await expect(other.getByText('Automatic merging rejected')).toBeVisible()
  await other.bringToFront()
  const refresh = page.getByRole('button', { name: 'Refresh operational data' })
  let release = () => {}
  harness.delay = new Promise<void>((resolve) => { release = resolve })
  try {
    await page.bringToFront()
    await refresh.click()
    await expect.poll(() => harness.operations).toBe(1)
    await page.getByRole('button', { name: 'Sign out' }).click()
    await expect(page.getByLabel('Owner secret')).toBeVisible()
    release()
    await expect(page.locator('[data-operational-state]')).toHaveCount(0)
    await expect(other.locator('[data-owner-view]')).toHaveCount(0)
    await page.goto(`${origin}/en`)
    await page.goBack()
    await expect(page.locator('[data-owner-view]')).toHaveCount(0)
    harness.owner = true
    harness.remaining = 1_000
    await page.goto(`${origin}/en/dashboard/retrieval-quality`)
    await expect(page.getByRole('table')).toBeVisible()
    await expect(page.getByText('Owner access expired. Sign in again.')).toBeVisible()
    await expect(page.getByRole('table')).toHaveCount(0)
  } finally {
    release()
  }
})
