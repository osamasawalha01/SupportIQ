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

type Harness = { role?:'user'|'admin'; temporary?:boolean; owner: boolean; suppressed: boolean; operations: number; remaining: number; delay?: Promise<void>; evaluationDelay?: () => Promise<void>;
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
        if(action==='password') {
          state.owner=false
          state.temporary=false
          return route.fulfill({json:{changed:true}})
        }
        if(action==='users') return route.fulfill({json:{users:[]}})
        if(action==='manage') return route.fulfill({json:{users:[{id:'example',name:'Demo Person',username:'demo',active:true,temporary:true}]}})
        if (action === 'logout') {
          expect(route.request().headers()['x-csrf-token']).toBe(csrf)
          state.owner = false
          return route.fulfill({ status: 204 })
        }
        if(state.role==='user'){
          expect(['session','login']).toContain(action)
          return route.fulfill({json:{role:'user',temporary:state.temporary,csrf,remaining_ms:state.remaining}})
        }
        if (['providers','preference','conversations'].includes(action)) {
          expect(route.request().headers()['x-csrf-token']).toBe(csrf)
          if (action === 'providers') await state.delay
          if (action === 'conversations') return route.fulfill({ json: { enabled: true, rows: [{
            scope: 'fc82ccec-0000-4000-8000-000000000001', started: '2026-12-08T12:00:00Z', updated: '2026-12-08T12:01:12Z',
            turns: 3, responses: 3, latest_signal: 'fc82ccec-0000-4000-8000-000000000002',
            searches: 2, languages: ['ar'], latency_ms: 210, empty_count: 1, failures: null,
            votes: 1, useful: 0, feedback: ['missing_detail'], resolved: true, provider: 'documentation',
          }] } })
          return route.fulfill({json:{active:false, models:{disabled:'—',ollama:'qwen3:8b'}, configured:{ollama:true},
            selected:action==='preference' ? route.request().postDataJSON().selected : 'disabled'}})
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
        return route.fulfill({ json: { role:state.role,csrf, remaining_ms: state.remaining, status: { schema_version: 1, status: 'ready', persistence: 'configured' } } })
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
  await page.getByLabel('Username').fill('test-owner')
  await page.getByLabel('Password').fill('synthetic secret')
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
  await expect(page.getByText('Session expired. Sign in again.')).toBeVisible()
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
    await expect(page.getByLabel('Password')).toBeVisible()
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
    await expect(page.getByText('Session expired. Sign in again.')).toBeVisible()
    await expect(page.getByRole('table')).toHaveCount(0)
  } finally {
    release()
  }
})

test('reviewer drilldown, knowledge signals and inactive preference', async ({page,harness})=>{
  harness.owner = true
  await page.goto(`${origin}/en/dashboard/conversations`)
  await page.getByText(/#fc82ccec/).click()
  await expect(page.getByText('72.0')).toBeVisible()
  await expect(page.getByText('Missing detail')).toBeVisible()
  await page.goto(`${origin}/en/dashboard/knowledge-review`)
  await page.getByText('Refresh conversation activity').click()
  await expect(page.getByText(/#fc82ccec/)).toBeVisible()
  await page.goto(`${origin}/en/dashboard/settings`)
  await page.getByRole('button',{name:'Select ollama'}).click()
  await expect(page.getByRole('button',{name:'Selected ollama'})).toBeDisabled()
  await expect(page.getByText('Answer generation is disabled')).toBeVisible()
  await page.goto(`${origin}/ar/dashboard/conversations`)
  await expect(page.locator('html')).toHaveAttribute('dir','rtl')
  await expect(page.getByText(/#fc82ccec/)).toBeVisible()
})

test('unified login directs Admin to settings and permits same-session chat',async({page,harness})=>{
  harness.role='admin'
  await page.goto(origin+'/en')
  await page.getByLabel('Username').fill('admin')
  await page.getByLabel('Password',{exact:true}).fill('synthetic example')
  await page.getByRole('button',{name:'Sign in'}).click()
  await expect(page).toHaveURL(origin+'/en/dashboard')
  let release!: () => void
  harness.delay = new Promise<void>(done => { release = done })
  const checking = page.waitForRequest(request => request.url().endsWith('/providers'))
  await page.locator('a[href="/en/dashboard/settings"]').click()
  await checking
  await expect(page.getByText('Manage users')).toHaveCount(0)
  release()
  await page.getByText('Manage users').click()
  await page.getByLabel('Full name').fill('Demo Person')
  await page.getByLabel('Username').fill('demo')
  await page.getByLabel('Temporary password').fill('synthetic example')
  await page.getByLabel('Confirm password').fill('synthetic example')
  await page.getByRole('button',{name:'Create user'}).click()
  await expect(page.getByRole('button',{name:'Deactivate'})).toBeVisible()
  await page.locator('a.brand').click()
  await expect(page.getByText('Adam · AI assistant')).toBeVisible()
})

test('temporary login, private streamed chat, cancellation, Arabic and logout',async({page,harness})=>{
  harness.role='user'
  harness.temporary=true
  async function login(){
    await page.getByLabel('Username').fill('demo')
    await page.getByLabel('Password',{exact:true}).fill('synthetic example')
    await page.getByRole('button',{name:'Sign in'}).click()
  }
  await page.goto(origin+'/en/dashboard')
  await login()
  await expect(page).toHaveURL(origin+'/en')
  await expect(page.locator('textarea')).toHaveCount(0)
  await page.getByLabel('Current password').fill('synthetic example')
  await page.getByLabel('New password').fill('changed synthetic example')
  await page.getByLabel('Confirm password').fill('changed synthetic example')
  await page.getByRole('button',{name:'Save'}).click()
  await login()
  await expect(page.getByText('Admin dashboard')).toHaveCount(0)
  let release!:()=>void
  const wait=new Promise<void>(resolve=>{release=resolve})
  let delayed!:()=>void
  const sent=new Promise<void>(resolve=>{delayed=resolve})
  await page.route('**/v1/chat/turn',async route=>{
    expect(route.request().headers()['x-csrf-token']).toBe(csrf)
    const {query}=route.request().postDataJSON()
    if(query==='late'){delayed();await wait}
    const frames=[{event:'start',conversation:'demo',monitoring:true},{event:'greeting',text:query==='hello'?'Hi, I’m Adam':query==='late'?'LATE RESULT':'أنا آدم'}]
    await route.fulfill({contentType:'application/x-ndjson',body:frames.map(x=>JSON.stringify(x)+'\n').join('')}).catch(()=>{})
  })
  async function ask(q:string) {
    await page.locator('textarea').fill(q)
    await page.locator('textarea').press('Enter')
  }
  await ask('hello')
  await expect(page.getByText('Hi, I’m Adam')).toBeVisible()
  await ask('late')
  await sent
  await page.getByRole('button',{name:'Cancel search'}).click()
  release()
  await expect(page.getByText('Search cancelled.')).toBeVisible()
  await page.getByRole('button',{name:'Dark mode'}).click()
  await page.setViewportSize({width:360,height:780})
  await page.locator('a[lang=ar]').click()
  await expect(page.locator('html')).toHaveAttribute('dir','rtl')
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark')
  await ask('مرحبا')
  await expect(page.getByText('أنا آدم',{exact:true})).toBeVisible()
  await expect(page.getByText('LATE RESULT')).toHaveCount(0)
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  await page.locator('a[lang=en]').click()
  await page.getByRole('button',{name:'Sign out'}).click()
  await expect(page.locator('textarea')).toHaveCount(0)
})

test('keeps authenticated issue context within the selected chat and lifecycle', async ({ page, harness }) => {
  harness.role = 'user'
  harness.temporary = false
  const requests: { query: string; thread: string; parent?: string; mode: string; conversation?: string }[] = []
  await page.route('**/v1/chat/turn', async route => {
    const body = route.request().postDataJSON()
    requests.push(body)
    const frames = [
      { event: 'start', conversation: body.conversation ?? `chat-${requests.length}`, monitoring: false },
      { event: 'references', receipt: 'receipt-' + requests.length, data: {
        status: 'no_eligible_evidence', request_id: 'synthetic', release_id: 'synthetic',
        retrieval_ms: 1, evidence: [], feedback: null,
      } },
    ]
    await route.fulfill({ contentType: 'application/x-ndjson', body: frames.map(frame => JSON.stringify(frame) + '\n').join('') })
  })
  let acknowledge!: () => void
  const reopened = new Promise<void>(resolve => { acknowledge = resolve })
  await page.route('**/v1/chat/event', async route => {
    if (route.request().postDataJSON().kind === 'reopened') await reopened
    await route.fulfill({ json: { updated: true } })
  })
  await page.route('**/v1/chat/delete', route => route.fulfill({ json: { deleted: true } }))
  await page.goto(origin + '/en')
  await page.getByLabel('Username').fill('demo')
  await page.getByLabel('Password', { exact: true }).fill('synthetic example')
  await page.getByRole('button', { name: 'Sign in' }).click()
  const context = page.getByRole('combobox', { name: 'Context for this message' })
  const submit = async (query: string) => {
    const expected = requests.length + 1
    await page.locator('textarea').fill(query)
    await page.locator('textarea').press('Enter')
    await expect.poll(() => requests.length).toBe(expected)
    await expect(page.getByRole('button', { name: 'Search again' })).toBeVisible()
  }
  await submit('Error 522')
  await context.selectOption('continue')
  await submit('Only after enabling the firewall')
  await submit('What about TLS?')
  expect(requests[1]).toMatchObject({ parent: 'receipt-1', mode: 'continue' })
  expect(requests.at(-1)).toMatchObject({ parent: 'receipt-2', mode: 'continue' })
  await context.selectOption('off')
  await submit('Correction: the error is 525')
  expect(requests.at(-1)?.mode).toBe('fresh')
  expect(requests.at(-1)?.parent).toBeUndefined()
  await submit('What about the origin?')
  expect(requests.at(-1)?.parent).toBe('receipt-4')
  await page.getByRole('button', { name: 'Mark resolved' }).click()
  const reopening = page.waitForRequest(request =>
    request.url().endsWith('/v1/chat/event') && request.postDataJSON().kind === 'reopened')
  await page.getByRole('button', { name: /Reopen chat/ }).click()
  try {
    await reopening
    await expect(page.locator('textarea')).toBeDisabled()
    await expect(page.locator('.composer button[type=submit]')).toBeDisabled()
    await expect(page.getByRole('button', { name: 'Search again' })).toBeDisabled()
  } finally { acknowledge() }
  await expect(page.locator('textarea')).toBeEditable()
  await context.selectOption('continue')
  await submit('What about DNS?')
  expect(requests.at(-1)?.parent).toBeUndefined()
  await page.getByRole('button', { name: 'Delete chat' }).click()
  await submit('DNSSEC')
  expect(requests.at(-1)).toEqual({ query: 'DNSSEC', thread: expect.any(String), mode: 'auto' })
  expect(requests.at(-1)?.thread).not.toEqual(requests[0]?.thread)
  for (const body of requests) expect(body).not.toHaveProperty('previous_question')
})

for (const { language, routeLocale, fresh, follow, explicit } of [
  { language: 'English', routeLocale: 'en', fresh: 'help me', follow: 'What about TLS?', explicit: 'Origin port 443' },
  { language: 'Arabic', routeLocale: 'ar', fresh: 'مش شغال', follow: 'طيب شو أعمل؟', explicit: 'المنفذ 443' },
  { language: 'mixed Arabic-English', routeLocale: 'ar', fresh: 'help me', follow: 'طيب شو أعمل مع TLS؟', explicit: 'الـorigin على port 443' },
]) {
  test(`keeps a fresh issue separate after clarification and retry in ${language}`, async ({ page, harness }) => {
    harness.role = 'user'
    harness.temporary = false
    const requests: { query: string; previous_question?: string; parent?: string; mode: string }[] = []
    await page.route('**/v1/chat/turn', async route => {
      const body = route.request().postDataJSON()
      requests.push(body)
      const evidence = body.query === 'Error 522' ? [{
        rank: 1, evidence_id: 'e1', chunk_id: 'synthetic-522', document_id: 'cloudflare-522',
        title: 'Error 522', headings: ['Troubleshooting'],
        canonical_url: 'https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522/',
        source_spans: [{ start_line: 15, end_line: 22, source: {
          commit: 'be75601da344ef0b015d0c3b6d31b97b26f684cd', path: 'src/content/docs/support/error-522.mdx', sha256: '1'.repeat(64),
        } }], attribution: 'Cloudflare and contributors', license: 'CC BY 4.0',
      }] : []
      const frames = [
        { event: 'start', conversation: body.conversation ?? 'issue-chat', monitoring: false },
        body.query === fresh ? { event: 'clarification', receipt: 'r'+requests.length, text: 'Clarification fixture' } : { event: 'references', receipt: 'r'+requests.length, data: {
          status: evidence.length ? 'evidence_found' : 'no_eligible_evidence', request_id: 'synthetic', release_id: 'synthetic',
          retrieval_ms: 1, evidence, feedback: null,
        } },
      ]
      await route.fulfill({ contentType: 'application/x-ndjson', body: frames.map(frame => JSON.stringify(frame) + '\n').join('') })
    })
    await page.goto(`${origin}/en`)
    await page.getByLabel('Username').fill('demo')
    await page.getByLabel('Password', { exact: true }).fill('synthetic example')
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByRole('combobox', { name: 'Context for this message' })).toBeEnabled()
    if (routeLocale === 'ar') {
      await page.locator('a[lang=ar]').click()
      // Layout sets lang and moves focus to main in the same navigation effect.
      await expect(page.locator('html')).toHaveAttribute('lang', 'ar')
      await expect(page.getByRole('combobox', { name: 'سياق هذه الرسالة' })).toBeEnabled()
    }
    const context = page.getByRole('combobox', { name: /Context for this message|سياق هذه الرسالة/ })
    const again = page.getByRole('button', { name: /Search again|إعادة البحث/ })
    const submit = async (query: string) => {
      const count = requests.length
      await page.locator('textarea').fill(query)
      await page.locator('textarea').press('Enter')
      await expect.poll(() => requests.length).toBe(count + 1)
      await expect(context).toBeEnabled()
    }
    await submit('Error 522')
    await expect(again).toBeVisible()
    await context.selectOption('off')
    await submit(fresh)
    await expect(page.getByText('Clarification fixture')).toBeVisible()
    expect(requests.at(-1)?.previous_question).toBeUndefined()
    expect(requests.at(-1)?.parent).toBeUndefined()
    expect(requests.at(-1)?.mode).toBe('fresh')
    await expect(context).toHaveValue('auto')
    await submit(follow)
    expect.soft(requests.at(-1)?.previous_question, 'automatic follow-up after reset').toBeUndefined()
    expect(requests.at(-1)?.parent).toBe('r2')
    await again.click()
    await expect.poll(() => requests.length).toBe(4)
    await expect(context).toBeEnabled()
    expect.soft(requests.at(-1)?.previous_question, 'retry of automatic follow-up').toBeUndefined()
    expect(requests.at(-1)).toEqual(requests[2])
    await context.selectOption('off')
    await submit(fresh)
    await context.selectOption('continue')
    await submit(explicit)
    expect.soft(requests.at(-1)?.previous_question, 'explicit continuation after reset').toBeUndefined()
    expect(requests.at(-1)).toMatchObject({ parent: 'r5', mode: 'continue' })
    await context.selectOption('continue')
    await submit(follow)
    expect(requests.at(-1)?.parent).toBe('r6')
    await again.click()
    await expect.poll(() => requests.length).toBe(8)
    expect(requests.at(-1)).toEqual(requests[6])
  })
}
