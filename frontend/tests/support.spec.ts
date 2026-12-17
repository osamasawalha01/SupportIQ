import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test as base } from '@playwright/test'
import { preview } from 'vite'

const searchPath = '/v1/evidence/search'
const feedbackPath = '/v1/feedback'
const exampleQueries = ['What causes Error 522?', 'ما سبب الخطأ 522؟', 'ليش بطلع Error 522؟', 'شو أعمل عند origin timeout؟']

function response(query: string) {
  const arabic = /\p{Script=Arabic}/u.test(query)
  return {
    status: 'evidence_found', request_id: query, release_id: 'synthetic-release', retrieval_ms: 2,
    evidence: Array.from({ length: 12 + query.length % 5 }, (_, index) => ({
      rank: index + 1, evidence_id: `E${index}`, chunk_id: `chunk-${index}`, document_id: 'cloudflare-522',
      title: 'Error 522 · Connection timed out', headings: ['Troubleshooting', 'Origin connectivity'],
      excerpt: (`The connection to the origin timed out. Check origin availability and firewall rules.\n${arabic ? 'تشير نتيجة الفحص إلى انتهاء مهلة الاتصال بالخادم الأصلي.\n' : ''}`).repeat(10)
        + (index === 0 ? '\n<img src=x onerror=alert(1)>\ncurl -I https://example.com' : ''),
      canonical_url: 'https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522/',
      source_spans: [{ start_line: 15, end_line: 22, source: {
        commit: 'be75601da344ef0b015d0c3b6d31b97b26f684cd', path: 'src/content/docs/support/error-522.mdx', sha256: '1'.repeat(64),
      } }], attribution: 'Cloudflare and contributors', license: 'CC BY 4.0',
    })),
    feedback: { capability: 'a'.repeat(43), expires_at: new Date(Date.now() + 60_000).toISOString() },
  }
}

const test = base.extend<{ auditRequests: void }, { origin: string }>({
  origin: [async ({}, use) => {
    const outDir = process.env.SUPPORTIQ_PHASE72_DIST
    const server = await preview({ build: outDir ? { outDir } : undefined, preview: { host: '127.0.0.1', port: 0 }, plugins: [{
      name: 'fixture-search', configurePreviewServer(server) {
        server.middlewares.use(searchPath, (request, reply) => {
          let body = ''
          request.setEncoding('utf8').on('data', (part: string) => { body += part })
          request.on('end', () => {
            const { query } = JSON.parse(body) as { query: string }
            reply.setHeader('Content-Type', 'application/json')
            const payload = response(query)
            if (exampleQueries.includes(query)) {
              payload.evidence = payload.evidence.slice(0, 1)
              payload.evidence[0]!.excerpt = 'Error 522 indicates a timeout between Cloudflare and the origin server. Check that the origin is reachable and that its firewall allows Cloudflare traffic.'
            }
            reply.end(JSON.stringify(payload))
          })
        })
      },
    }] })
    try {
      const address = server.httpServer.address()
      if (!address || typeof address === 'string') throw new Error('Preview did not bind')
      await use(`http://127.0.0.1:${address.port}`)
    } finally {
      await server.close()
    }
  }, { scope: 'worker' }],
  auditRequests: [async ({ page, origin }, use) => {
    const unexpected: string[] = []
    page.on('request', (request) => {
      if (!request.url().startsWith(`${origin}/`)) unexpected.push(request.url())
    })
    await use(undefined)
    expect(unexpected).toEqual([])
  }, { auto: true }],
})

test('links only categorical activity to a monitored conversation', async ({ page, origin }) => {
  await page.route('**/health/ready', route => route.fulfill({json:{
    status:'ready', release_id:'fixture', compute_device:'cpu', conversation_monitoring:true,
  }}))
  const events: unknown[] = []
  await page.route('**/v1/conversation/events',route=>{
    events.push(route.request().postDataJSON())
    return route.fulfill({status:events.length === 3 ? 503 : 204})
  })
  let id: string | undefined
  await page.route(`**${searchPath}`,route=>{
    id = route.request().postDataJSON().conversation
    return route.fulfill({json:response('DNS')})
  })
  await page.goto(`${origin}/en`)
  await expect(page.getByText(/Activity metadata/)).toBeVisible()
  const box = page.locator('#support-query')
  await box.fill('مرحبا!')
  await box.press('Enter')
  await expect.poll(()=>events.length).toBe(1)
  await box.fill('DNS record failure')
  await box.press('Enter')
  await expect(page.getByRole('button',{name:'Search again'})).toBeVisible()
  expect(id).toMatch(/^[a-f0-9-]{36}$/)
  await page.getByRole('button',{name:'Mark resolved'}).click()
  await expect.poll(()=>events.length).toBe(2)
  await page.getByRole('button',{name:'Reopen chat'}).click()
  await expect(page.getByText(/could not be confirmed/)).toBeVisible()
  expect(events).toEqual([{kind:'greeting',language:'ar',conversation:id},
    {kind:'resolved',conversation:id},{kind:'reopened',conversation:id}])
  await page.setViewportSize({ width: 320, height: 600 })
  await page.locator('a[lang=ar]').click()
  await expect(page.locator('html')).toHaveAttribute('dir','rtl')
  expect(await page.locator('.chat-feed').evaluate(el=>el.clientHeight)).toBeGreaterThanOrEqual(256)
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
})

test('keeps contextual chat local, repeats the same request and persists only theme', async ({ page, origin }) => {
  const calls: unknown[] = []
  await page.route(`**${searchPath}`, route => {
    calls.push(route.request().postDataJSON())
    return route.fulfill({ json: response('DNS') })
  })
  await page.goto(`${origin}/en`)
  const box = page.locator('#support-query')
  async function send(text: string) {
    await box.fill(text)
    await box.press('Enter')
  }
  await send('مرحبا!')
  await expect(page.getByRole('status')).toContainText('أهلًا')
  await send('help')
  await expect(page.getByRole('status')).toContainText('Which Cloudflare')
  expect(calls).toHaveLength(0)
  await send('DNS record failure')
  const again = page.getByRole('button', { name: 'Search again' })
  await expect(again).toBeVisible()
  await send('What about CNAME?')
  await expect(again).toBeVisible()
  await again.click()
  await expect(again).toBeVisible()
  const follow = { query: 'What about CNAME?', previous_question: 'DNS record failure' }
  expect(calls).toEqual([{ query: 'DNS record failure' }, follow, follow])
  await page.getByRole('button', { name: 'Mark resolved' }).click()
  await expect(page.getByRole('button', { name: 'Reopen chat' })).toBeVisible()
  await page.getByRole('button', { name: 'New chat' }).first().click()
  await expect(page.locator('.turn')).toHaveCount(0)
  await send('What about TLS?')
  await expect(again).toBeVisible()
  expect(calls.at(-1)).toEqual({ query: 'What about TLS?' })
  await page.getByRole('link', { name: 'العربية' }).click()
  await expect(page.locator('.turn')).toHaveCount(1)
  const theme = page.getByRole('button', { name: 'الوضع الداكن' })
  await theme.click()
  const selected = await page.locator('html').getAttribute('data-theme')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', selected!)
  await expect(page.locator('.turn')).toHaveCount(0)
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual(['supportiq.theme'])
})

test('reports the effective compute device in both languages', async ({ page, origin }) => {
  let device = 'cpu'
  await page.route('**/health/ready', (route) => route.fulfill({
    json: { status: 'ready', release_id: 'synthetic-release', compute_device: device },
  }))
  await page.goto(`${origin}/en`)
  await expect(page.getByText('Search device')).toBeVisible()
  await expect(page.getByText('CPU', { exact: true })).toHaveAttribute('dir', 'ltr')
  device = 'cuda'
  await page.goto(`${origin}/ar`)
  await expect(page.getByText('جهاز تشغيل البحث')).toBeVisible()
  await expect(page.getByText('NVIDIA CUDA', { exact: true })).toHaveAttribute('dir', 'ltr')
})

test('renders 30 warm HTTP responses and preserves bilingual evidence', async ({ page, origin }) => {
  test.setTimeout(45_000)
  const artifactDirectory = process.env.SUPPORTIQ_PHASE52_ARTIFACTS
  if (artifactDirectory) mkdirSync(artifactDirectory, { recursive: true })
  const timings: number[] = []
  for (const locale of ['en', 'ar']) {
    await page.setViewportSize(locale === 'en' ? { width: 1280, height: 1000 } : { width: 390, height: 980 })
    await page.goto(`${origin}/${locale}`)
    const query = page.locator('#support-query')
    const button = page.locator('.composer button[type=submit]')
    await query.fill(exampleQueries[0]!)
    await button.click()
    await expect(page.locator('[data-evidence-result]')).toBeVisible()
    for (let index = 0; index < 15; index++) {
      const text = exampleQueries[index % exampleQueries.length]! + ` (${index + 1})`
      await query.fill(text)
      await page.evaluate((expected) => {
        const form = document.querySelector<HTMLFormElement>('.composer')!
        form.addEventListener('submit', () => {
          performance.clearResourceTimings()
          performance.clearMeasures('evidence-paint')
          const observer = new MutationObserver(() => {
            const result = document.querySelector('[data-evidence-result]')
            if (result?.getAttribute('data-evidence-result') !== expected) return
            observer.disconnect()
            requestAnimationFrame(() => requestAnimationFrame(() => {
              const transfer = performance.getEntriesByName(`${location.origin}/v1/evidence/search`).at(-1) as PerformanceResourceTiming
              performance.measure('evidence-paint', { start: transfer.responseEnd, end: performance.now() })
            }))
          })
          observer.observe(document.body, { childList: true, subtree: true })
        }, { capture: true, once: true })
      }, text)
      await button.click()
      const measured = await page.waitForFunction(() => performance.getEntriesByName('evidence-paint').at(-1)?.duration)
      timings.push(await measured.jsonValue() as number)
      await expect(page.locator('.evidence-card')).toHaveCount(response(text).evidence.length)
    }
    await page.locator('[data-evidence-result] .sources > summary').click()
    await expect(page.getByText('<img src=x onerror=alert(1)>', { exact: false })).toBeVisible()
    await expect(page.locator('img')).toHaveCount(0)
    await expect(page.locator('.source-link').first()).toHaveAttribute('href', response('example').evidence[0]!.canonical_url)
    await page.locator('.evidence-card summary').first().click()
    await expect(page.locator('.evidence-card details a').first()).toHaveAttribute('href', /github\.com\/cloudflare\/cloudflare-docs\/blob\/be75601.*#L15-L22$/)
    if (locale === 'ar') {
      await page.setViewportSize({ width: 320, height: 980 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
      await page.setViewportSize({ width: 390, height: 1200 })
    }
    if (artifactDirectory) {
      await page.locator('[data-evidence-result] .sources > summary').click()
      await query.fill(exampleQueries[locale === 'en' ? 0 : 1]!)
      await button.click()
      await expect(page.locator('.evidence-card')).toHaveCount(1)
      await page.locator('[data-evidence-result] .sources > summary').click()
      await page.evaluate(() => scrollTo(0, 0))
      await page.screenshot({ path: join(artifactDirectory, `${locale}.png`) })
    }
  }
  const sorted = [...timings].sort((a, b) => a - b)
  const metrics = { samples: timings.length, p50_ms: sorted[14], p95_ms: sorted[28], max_ms: sorted[29], timing_ms: timings }
  if (artifactDirectory) writeFileSync(join(artifactDirectory, 'browser-timing.json'), JSON.stringify(metrics, null, 2) + '\n')
  console.log(`Warm evidence render p95 ${metrics.p95_ms?.toFixed(2)} ms over ${metrics.samples} responses`)
  expect(metrics.samples).toBe(30)
  expect(metrics.p95_ms).toBeLessThanOrEqual(150)
})

test('retries an unconfirmed feedback write with the exact payload', async ({ page, origin }) => {
  const payloads: (string | null)[] = []
  const outboundUrls: string[] = []
  const consoleMessages: string[] = []
  const query = 'synthetic private query marker'
  const capability = 'a'.repeat(43)
  page.on('request', (request) => outboundUrls.push(request.url()))
  page.on('console', (message) => consoleMessages.push(message.text()))
  await page.route(`**${feedbackPath}`, async (route) => {
    payloads.push(route.request().postData())
    if (payloads.length === 1) return route.fulfill({ status: 503, json: { code: 'feedback_unavailable', request_id: 'synthetic' } })
    return route.fulfill({ json: { status: 'saved' } })
  })
  await page.goto(`${origin}/en`)
  await page.getByLabel('What do you need help with?').fill(query)
  await page.getByRole('button', { name: 'Send message' }).click()
  await page.getByLabel('Feedback reason').selectOption('citation_issue')
  await page.getByLabel('Citation', { exact: true }).selectOption('chunk-0')
  await page.getByRole('button', { name: 'Send feedback' }).click()
  await expect(page.getByText('The save could not be confirmed.', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Retry the same feedback' }).click()
  await expect(page.getByText('Feedback saved.')).toBeVisible()
  expect(payloads).toHaveLength(2)
  expect(payloads[0]).toBe(payloads[1])
  expect(JSON.parse(payloads[0]!)).toEqual({ capability, citation: 'chunk-0', code: 'citation_issue' })
  for (const entry of [...outboundUrls.map(decodeURIComponent), ...consoleMessages]) {
    expect(entry).not.toContain(query)
    expect(entry).not.toContain(capability)
  }
  expect(page.url()).toBe(`${origin}/en`)
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
})

test('distinguishes empty results, busy, timeout, unavailable and malformed responses', async ({ page, origin }) => {
  await page.route(`**${searchPath}`, async (route) => {
    const { query } = route.request().postDataJSON() as { query: string }
    const failures: Record<string, number> = { busy: 503, deadline_exceeded: 504, retrieval_unavailable: 503 }
    const status = failures[query]
    if (status) return route.fulfill({ status, json: { code: query, request_id: 'synthetic' } })
    if (query === 'invalid source') {
      const invalid = response(query)
      invalid.evidence[0]!.canonical_url = 'https://example.test/not-a-source'
      return route.fulfill({ json: invalid })
    }
    return route.fulfill({ json: { ...response(query), status: 'no_eligible_evidence', evidence: [], feedback: null } })
  })
  await page.goto(`${origin}/en`)
  for (const [query, message] of [
    ['busy', 'Search is busy.'], ['deadline_exceeded', 'Search timed out.'],
    ['retrieval_unavailable', 'Search is unavailable.'], ['invalid source', 'unexpected response'],
  ] as const) {
    await page.locator('#support-query').fill(query)
    await page.getByRole('button', { name: 'Send message' }).click()
    await expect(page.getByRole('alert')).toContainText(message)
    await expect(page.locator('.evidence-card')).toHaveCount(0)
  }
  await page.locator('#support-query').fill('empty')
  await page.getByRole('button', { name: 'Send message' }).click()
  await expect(page.getByRole('status')).toContainText('No eligible evidence found.')
  await expect(page.getByLabel('Feedback reason')).toHaveCount(0)
})

test('ignores pending search and feedback when results are replaced', async ({ page, origin }) => {
  let releaseSearch = () => {}
  let releaseFeedback = () => {}
  const oldSearch = new Promise<void>((resolve) => { releaseSearch = resolve })
  const oldFeedback = new Promise<void>((resolve) => { releaseFeedback = resolve })
  await page.route(`**${searchPath}`, async (route) => {
    const { query } = route.request().postDataJSON() as { query: string }
    if (query === 'first request') await oldSearch
    await route.fulfill({ json: response(query) }).catch(() => {})
  })
  await page.route(`**${feedbackPath}`, async (route) => {
    await oldFeedback
    await route.fulfill({ json: { status: 'saved' } }).catch(() => {})
  })
  await page.goto(`${origin}/en`)
  const submit = page.getByRole('button', { name: 'Send message' })
  const textbox = page.locator('#support-query')
  try {
    await textbox.fill('first request')
    await submit.click()
    await page.getByRole('button', { name: 'Cancel search' }).click()
    await textbox.fill('second request')
    await submit.click()
    releaseSearch()
    await expect(page.locator('[data-evidence-result]')).toHaveAttribute('data-evidence-result', 'second request')
    await page.getByLabel('Feedback reason').selectOption('useful')
    await page.getByLabel('Citation', { exact: true }).selectOption('chunk-1')
    await page.getByRole('button', { name: 'Send feedback' }).click()
    await expect(page.getByText('Sending feedback…')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Send feedback' })).toBeDisabled()
    await textbox.fill('third request')
    await submit.click()
    releaseFeedback()
    await expect(page.locator('[data-evidence-result]')).toHaveAttribute('data-evidence-result', 'third request')
    await expect(page.getByText('Feedback saved.')).toHaveCount(0)
    await expect(page.getByLabel('Feedback reason')).toHaveValue('')
    await expect(page.getByLabel('Citation', { exact: true })).toHaveValue('')
  } finally {
    releaseSearch()
    releaseFeedback()
  }
})

test('allows general feedback for an empty result with a live grant', async ({ page, origin }) => {
  await page.route(`**${searchPath}`, async (route) => {
    const { query } = route.request().postDataJSON() as { query: string }
    const payload = response(query)
    if (query === 'expired') payload.feedback.expires_at = new Date(0).toISOString()
    await route.fulfill({ json: { ...payload, status: 'no_eligible_evidence', evidence: [] } })
  })
  await page.route(`**${feedbackPath}`, async (route) => {
    expect(route.request().postDataJSON()).toMatchObject({ code: 'missing_detail', citation: null })
    await route.fulfill({ json: { status: 'saved' } })
  })
  await page.goto(`${origin}/en`)
  await page.locator('#support-query').fill('empty with grant')
  await page.getByRole('button', { name: 'Send message' }).click()
  await expect(page.getByText('No eligible evidence found.', { exact: false })).toBeVisible()
  await page.getByLabel('Feedback reason').selectOption('missing_detail')
  await expect(page.getByLabel('Citation', { exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Send feedback' }).click()
  await expect(page.getByText('Feedback saved.')).toBeVisible()
  await page.locator('#support-query').fill('expired')
  await page.getByRole('button', { name: 'Send message' }).click()
  await expect(page.locator('[data-evidence-result]')).toHaveAttribute('data-evidence-result', 'expired')
  await expect(page.getByLabel('Feedback reason')).toHaveCount(0)
})
