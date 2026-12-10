#!/usr/bin/env node
/**
 * Layout check for the static portfolio site.
 *
 * Serves the repo root with `python3 -m http.server` unless LAYOUT_CHECK_URL is set,
 * then opens Chromium and WebKit (in parallel).
 *
 * Fails when the page scrolls horizontally, `[data-box]` elements overlap
 * (a box that contains another is not an overlap), a `[data-box]` element is
 * clipped, or a `[data-one-line]` element wraps onto more than one line.
 */

import { spawn } from 'node:child_process'
import { chromium, webkit } from '@playwright/test'

const VIEWPORTS = [
  { name: '320x568', width: 320, height: 568 },
  { name: '375x667', width: 375, height: 667 },
  { name: '390x844', width: 390, height: 844 },
  { name: '390x680', width: 390, height: 680 },
  { name: '1280x800', width: 1280, height: 800 },
]

const SCHEMES = ['light', 'dark']

const PAGES = [
  { name: 'home', path: '/' },
  { name: 'experience', path: '/experience.html' },
  { name: 'posts', path: '/posts/' },
  { name: 'contact', path: '/contact/' },
  { name: 'dashboard', path: '/dashboard/' },
]

const TOLERANCE_PX = 1

const browserTypes = { chromium, webkit }

function selectedBrowsers() {
  const raw = process.env.LAYOUT_CHECK_BROWSERS || 'chromium,webkit'
  const names = raw.split(',').map((name) => name.trim()).filter(Boolean)
  for (const name of names) {
    if (!browserTypes[name]) {
      throw new Error(`Unknown browser "${name}". Use chromium and/or webkit.`)
    }
  }
  return names
}

function siteUrl(port, path = '/') {
  const base = `http://127.0.0.1:${port}`
  return new URL(path, base).href
}

function startStaticServer(port) {
  const child = spawn('python3', ['-m', 'http.server', String(port), '--bind', '127.0.0.1'], {
    cwd: process.cwd(),
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let log = ''
  child.stdout.on('data', (chunk) => {
    log += chunk
  })
  child.stderr.on('data', (chunk) => {
    log += chunk
  })
  return { child, log: () => log }
}

async function waitForServer(url, child, log) {
  const deadline = Date.now() + 30_000
  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      throw new Error(`http.server exited ${child.exitCode}\n${log()}`)
    }
    try {
      const response = await fetch(url)
      if (response.ok) return
    } catch {
      /* server not up yet */
    }
    await new Promise((resolve) => setTimeout(resolve, 200))
  }
  throw new Error(`Timed out waiting for ${url}\n${log()}`)
}

function describeFailures(failures) {
  return failures.map((failure) => {
    if (failure.kind === 'horizontal-overflow') {
      return `  horizontal overflow: scrollWidth ${failure.scrollWidth} > clientWidth ${failure.clientWidth}`
    }
    if (failure.kind === 'overlap') {
      return `  overlap: ${failure.a} × ${failure.b} (x ${failure.overlapX}px, y ${failure.overlapY}px)`
    }
    if (failure.kind === 'clipped') {
      if (failure.via === 'ancestor') {
        return `  clipped: ${failure.label} border box is cut by a clipping ancestor`
      }
      return `  clipped: ${failure.label} scroll ${failure.scrollWidth}×${failure.scrollHeight} client ${failure.clientWidth}×${failure.clientHeight}`
    }
    if (failure.kind === 'wrap') {
      return `  wrapped: ${failure.label} is ${failure.lines} lines`
    }
    if (failure.kind === 'missing-markers') {
      return `  missing markers: page has no [data-box] elements`
    }
    if (failure.kind === 'theme-not-light') {
      return `  theme not light: ${failure.detail}`
    }
    if (failure.kind === 'dashboard-cards' || failure.kind === 'dashboard-trend') {
      return `  dashboard: ${failure.detail}`
    }
    if (failure.kind === 'dashboard-trend-align') {
      return `  dashboard trend align: ${failure.detail}`
    }
    if (failure.kind === 'dashboard-note') {
      return `  dashboard note: ${failure.detail}`
    }
    if (failure.kind === 'dashboard-metric-overflow') {
      return `  dashboard metric overflow: ${failure.detail}`
    }
    return `  ${JSON.stringify(failure)}`
  })
}

async function settle(page) {
  await page.evaluate(async () => {
    if (document.fonts?.ready) {
      await Promise.race([
        document.fonts.ready,
        new Promise((resolve) => setTimeout(resolve, 8000)),
      ])
    }
  })
}

async function assertLightTheme(page) {
  return page.evaluate(() => {
    const root = getComputedStyle(document.documentElement)
    const expected = {
      '--background': '#ffffff',
      '--surface': '#f6f6f6',
      '--foreground': '#111111',
      '--muted': '#5f5f5f',
      '--border': '#dedede',
      '--accent': '#111111',
      '--accent-soft': '#f1f1f1',
    }
    const failures = []
    const colorScheme = root.getPropertyValue('color-scheme').trim()
    if (colorScheme !== 'light') {
      failures.push({
        kind: 'theme-not-light',
        detail: `color-scheme is "${colorScheme}" (expected "light")`,
      })
    }
    for (const [token, value] of Object.entries(expected)) {
      const actual = root.getPropertyValue(token).trim().toLowerCase()
      if (actual !== value) {
        failures.push({
          kind: 'theme-not-light',
          detail: `${token} is "${actual}" (expected "${value}")`,
        })
      }
    }
    const bodyBg = getComputedStyle(document.body).backgroundColor
    // rgb(255, 255, 255) or #ffffff depending on engine serialization
    const isWhite =
      bodyBg === 'rgb(255, 255, 255)' ||
      bodyBg === 'rgba(255, 255, 255, 1)' ||
      bodyBg.toLowerCase() === '#ffffff'
    if (!isWhite) {
      failures.push({
        kind: 'theme-not-light',
        detail: `body backgroundColor is "${bodyBg}" (expected white)`,
      })
    }
    return failures
  })
}

async function measure(page) {
  return page.evaluate((tolerance) => {
    function px(value) {
      return Math.round(value * 10) / 10
    }

    function describe(el) {
      const tag = el.tagName.toLowerCase()
      const testid = el.getAttribute('data-testid')
      if (testid) return `${tag}[data-testid="${testid}"]`
      const text = (el.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 40)
      return text ? `${tag} "${text}"` : tag
    }

    function clips(overflow) {
      return overflow === 'hidden' || overflow === 'clip' || overflow === 'scroll' || overflow === 'auto'
    }

    function lineCount(el) {
      const text = (el.innerText || '').replace(/\s+/g, ' ').trim()
      if (!text) return 1
      const range = document.createRange()
      range.selectNodeContents(el)
      const rects = [...range.getClientRects()].filter((rect) => rect.width > 0.5 && rect.height > 0.5)
      const tops = []
      for (const rect of rects) {
        if (!tops.some((top) => Math.abs(top - rect.top) <= 2)) tops.push(rect.top)
      }
      return Math.max(1, tops.length)
    }

    const failures = []
    const doc = document.documentElement
    const scrollWidth = Math.max(doc.scrollWidth, document.body?.scrollWidth ?? 0)
    const clientWidth = doc.clientWidth
    if (scrollWidth > clientWidth + tolerance) {
      failures.push({
        kind: 'horizontal-overflow',
        scrollWidth,
        clientWidth,
      })
    }

    const boxes = [...document.querySelectorAll('[data-box]')]
    const measured = boxes.map((el) => ({
      el,
      label: describe(el),
      rect: el.getBoundingClientRect(),
    }))

    for (let i = 0; i < measured.length; i += 1) {
      for (let j = i + 1; j < measured.length; j += 1) {
        const a = measured[i]
        const b = measured[j]
        if (a.el.contains(b.el) || b.el.contains(a.el)) continue
        const overlapX = Math.min(a.rect.right, b.rect.right) - Math.max(a.rect.left, b.rect.left)
        const overlapY = Math.min(a.rect.bottom, b.rect.bottom) - Math.max(a.rect.top, b.rect.top)
        if (overlapX > tolerance && overlapY > tolerance) {
          failures.push({
            kind: 'overlap',
            a: a.label,
            b: b.label,
            overlapX: px(overlapX),
            overlapY: px(overlapY),
          })
        }
      }
    }

    for (const el of boxes) {
      const style = getComputedStyle(el)
      const overflowY = el.scrollHeight - el.clientHeight
      const overflowX = el.scrollWidth - el.clientWidth
      if (
        (clips(style.overflowY) && overflowY > tolerance) ||
        (clips(style.overflowX) && overflowX > tolerance)
      ) {
        failures.push({
          kind: 'clipped',
          via: 'scroll',
          label: describe(el),
          scrollWidth: el.scrollWidth,
          scrollHeight: el.scrollHeight,
          clientWidth: el.clientWidth,
          clientHeight: el.clientHeight,
        })
        continue
      }

      const rect = el.getBoundingClientRect()
      if (rect.width < 1 && rect.height < 1) continue
      let parent = el.parentElement
      while (parent) {
        const parentStyle = getComputedStyle(parent)
        const parentRect = parent.getBoundingClientRect()
        const cutX =
          clips(parentStyle.overflowX) &&
          (rect.left < parentRect.left - tolerance || rect.right > parentRect.right + tolerance)
        const cutY =
          clips(parentStyle.overflowY) &&
          (rect.top < parentRect.top - tolerance || rect.bottom > parentRect.bottom + tolerance)
        if (cutX || cutY) {
          failures.push({ kind: 'clipped', via: 'ancestor', label: describe(el) })
          break
        }
        parent = parent.parentElement
      }
    }

    for (const el of document.querySelectorAll('[data-one-line]')) {
      const lines = lineCount(el)
      if (lines > 1) {
        failures.push({ kind: 'wrap', label: describe(el), lines })
      }
    }

    return failures
  }, TOLERANCE_PX)
}

async function openPage(context, pageDef, port) {
  const page = await context.newPage()
  const url = siteUrl(port, pageDef.path)
  await page.goto(url, { waitUntil: 'domcontentloaded' })
  await page.locator('main#content').waitFor({ timeout: 15_000 })
  if (pageDef.name === 'dashboard') {
    await page.locator('.dashboard-card').first().waitFor({ timeout: 15_000 })
  }
  await settle(page)
  return page
}

/** Cheap PoC check: four cards, no opening notes, trends share a baseline per row. */
async function assertDashboardTrends(page, viewportWidth) {
  return page.evaluate(
    ({ tolerance, width }) => {
      const cards = [...document.querySelectorAll('.dashboard-card')]
      if (cards.length !== 4) {
        return [
          {
            kind: 'dashboard-cards',
            detail: `expected 4 cards, found ${cards.length}`,
          },
        ]
      }
      if (document.querySelector('.dashboard-card-note')) {
        return [
          {
            kind: 'dashboard-note',
            detail: 'opening note must not render on the page',
          },
        ]
      }
      const samples = cards.map((card) => {
        const trend = card.querySelector('.dashboard-trend')
        if (!trend) return null
        const cardRect = card.getBoundingClientRect()
        const trendRect = trend.getBoundingClientRect()
        return {
          cardTop: cardRect.top,
          top: trendRect.top,
          offset: trendRect.top - cardRect.top,
        }
      })
      if (samples.some((sample) => !sample)) {
        return [
          {
            kind: 'dashboard-trend',
            detail: 'missing .dashboard-trend in a card',
          },
        ]
      }
      const failures = []
      // 40rem grid breakpoint — 2×2; each desktop row shares one absolute baseline.
      if (width >= 640) {
        const rows = []
        for (const sample of samples) {
          let row = rows.find(
            (entry) => Math.abs(entry.cardTop - sample.cardTop) <= tolerance,
          )
          if (!row) {
            row = { cardTop: sample.cardTop, tops: [] }
            rows.push(row)
          }
          row.tops.push(sample.top)
        }
        for (const row of rows) {
          const delta = Math.max(...row.tops) - Math.min(...row.tops)
          if (delta > tolerance) {
            failures.push({
              kind: 'dashboard-trend-align',
              detail: `desktop trend tops in a row differ by ${delta.toFixed(1)}px`,
            })
          }
        }
      } else {
        // Mobile stack: same offset from each card top (shared anatomy).
        const offsets = samples.map((sample) => sample.offset)
        const delta = Math.max(...offsets) - Math.min(...offsets)
        if (delta > tolerance) {
          failures.push({
            kind: 'dashboard-trend-align',
            detail: `mobile trend offsets differ by ${delta.toFixed(1)}px`,
          })
        }
      }
      return failures
    },
    { tolerance: TOLERANCE_PX, width: viewportWidth },
  )
}

/**
 * Inject 4-digit Visits/Views numbers into the borderless stats table and
 * assert no card overflow, cell clipping, sideways scroll, or column overlap.
 * Runs at every viewport (1280 / 375 / 320 / 390).
 */
async function assertDashboardLongMetrics(page, viewportWidth) {
  return page.evaluate(({ tolerance, viewportWidth: width }) => {
    const cards = [...document.querySelectorAll('.dashboard-card')]
    const failures = []
    const docScroll = document.documentElement.scrollWidth - document.documentElement.clientWidth
    if (docScroll > tolerance) {
      failures.push({
        kind: 'dashboard-metric-overflow',
        detail: `viewport ${width}: document sideways scroll ${docScroll.toFixed(1)}px before inject`,
      })
    }
    for (const card of cards) {
      const table = card.querySelector('table.dashboard-stats')
      if (!table) {
        failures.push({
          kind: 'dashboard-metric-overflow',
          detail: `viewport ${width}: missing .dashboard-stats table`,
        })
        continue
      }
      const rows = [...table.querySelectorAll('tbody tr')]
      if (rows.length !== 4) {
        failures.push({
          kind: 'dashboard-metric-overflow',
          detail: `viewport ${width}: expected 4 body rows, found ${rows.length}`,
        })
        continue
      }
      for (const row of rows) {
        const cells = [...row.querySelectorAll('td.dashboard-stat-num')]
        if (cells.length !== 2) {
          failures.push({
            kind: 'dashboard-metric-overflow',
            detail: `viewport ${width}: expected 2 number cells per row`,
          })
          continue
        }
        cells[0].textContent = '3,419'
        cells[1].textContent = '4,856'
      }
      const cardRect = card.getBoundingClientRect()
      const tableRect = table.getBoundingClientRect()
      if (tableRect.right > cardRect.right + tolerance) {
        failures.push({
          kind: 'dashboard-metric-overflow',
          detail: `viewport ${width}: table right ${tableRect.right.toFixed(1)} past card ${cardRect.right.toFixed(1)}`,
        })
      }
      if (table.scrollWidth > table.clientWidth + tolerance) {
        failures.push({
          kind: 'dashboard-metric-overflow',
          detail: `viewport ${width}: table sideways scroll ${table.scrollWidth - table.clientWidth}px`,
        })
      }
      const numCells = [...table.querySelectorAll('td.dashboard-stat-num')]
      for (let i = 0; i < numCells.length; i += 1) {
        const el = numCells[i]
        if (el.scrollWidth > el.clientWidth + tolerance) {
          failures.push({
            kind: 'dashboard-metric-overflow',
            detail: `viewport ${width}: number cell ${i} clipped (${el.scrollWidth}>${el.clientWidth})`,
          })
        }
        const rect = el.getBoundingClientRect()
        if (rect.right > cardRect.right + tolerance) {
          failures.push({
            kind: 'dashboard-metric-overflow',
            detail: `viewport ${width}: number cell ${i} past card edge`,
          })
        }
      }
      // Period + two number columns must not overlap each other.
      for (const row of rows) {
        const cells = [
          row.querySelector('th[scope="row"]'),
          ...row.querySelectorAll('td.dashboard-stat-num'),
        ].filter(Boolean)
        for (let i = 0; i < cells.length; i += 1) {
          for (let j = i + 1; j < cells.length; j += 1) {
            const a = cells[i].getBoundingClientRect()
            const b = cells[j].getBoundingClientRect()
            const overlapX = Math.min(a.right, b.right) - Math.max(a.left, b.left)
            const overlapY = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top)
            if (overlapX > tolerance && overlapY > tolerance) {
              failures.push({
                kind: 'dashboard-metric-overflow',
                detail: `viewport ${width}: row cells ${i}/${j} overlap (${overlapX.toFixed(1)}×${overlapY.toFixed(1)})`,
              })
            }
          }
        }
      }
    }
    const afterScroll = document.documentElement.scrollWidth - document.documentElement.clientWidth
    if (afterScroll > tolerance) {
      failures.push({
        kind: 'dashboard-metric-overflow',
        detail: `viewport ${width}: document sideways scroll ${afterScroll.toFixed(1)}px after inject`,
      })
    }
    return failures
  }, { tolerance: TOLERANCE_PX, viewportWidth })
}

async function runBrowser(name, port) {
  const started = Date.now()
  const browser = await browserTypes[name].launch()
  const failures = []
  try {
    for (const viewport of VIEWPORTS) {
      for (const scheme of SCHEMES) {
        const context = await browser.newContext({
          viewport: { width: viewport.width, height: viewport.height },
          colorScheme: scheme,
          deviceScaleFactor: 1,
        })
        try {
          for (const pageDef of PAGES) {
            const page = await openPage(context, pageDef, port)
            try {
              const found = await measure(page)
              found.push(...(await assertLightTheme(page)))
              const boxes = await page.locator('[data-box]').count()
              if (boxes < 1) found.push({ kind: 'missing-markers' })
              if (pageDef.name === 'dashboard') {
                found.push(...(await assertDashboardTrends(page, viewport.width)))
                found.push(
                  ...(await assertDashboardLongMetrics(page, viewport.width)),
                )
              }
              if (found.length > 0) {
                failures.push({
                  browser: name,
                  viewport: viewport.name,
                  scheme,
                  page: pageDef.name,
                  found,
                })
              }
            } finally {
              await page.close()
            }
          }
        } finally {
          await context.close()
        }
      }
    }
  } finally {
    await browser.close()
  }
  return { name, ms: Date.now() - started, failures }
}

function formatSeconds(ms) {
  return `${(ms / 1000).toFixed(1)}s`
}

function printReport(results, url) {
  const failures = results.flatMap((result) => result.failures)
  const status = failures.length === 0 ? 'PASS' : 'FAIL'
  const checks = results.length * VIEWPORTS.length * SCHEMES.length * PAGES.length
  const lines = [
    `layout-check: ${status}`,
    `url: ${url}`,
    `label: ${process.env.LAYOUT_CHECK_LABEL || 'current'}`,
    `checks: ${checks} (${results.length} browsers × ${VIEWPORTS.length} viewports × ${SCHEMES.length} schemes × ${PAGES.length} pages)`,
    `browsers: ${results.map((result) => `${result.name} ${formatSeconds(result.ms)}`).join(', ')}`,
    `total: ${formatSeconds(results.reduce((sum, result) => sum + result.ms, 0))}`,
  ]
  if (failures.length === 0) {
    console.log(lines.join('\n'))
    return
  }
  console.log(lines.join('\n'))
  console.log('')
  for (const failure of failures) {
    console.log(`${failure.browser} ${failure.scheme} ${failure.viewport} ${failure.page}`)
    console.log(describeFailures(failure.found).join('\n'))
  }
}

async function main() {
  const names = selectedBrowsers()
  const port = Number(process.env.LAYOUT_CHECK_PORT || 8765)
  const externalUrl = process.env.LAYOUT_CHECK_URL
  let server = null
  const url = externalUrl || siteUrl(port, '/')

  if (!externalUrl) {
    server = startStaticServer(port)
    try {
      await waitForServer(url, server.child, server.log)
    } catch (error) {
      server.child.kill('SIGTERM')
      throw error
    }
  }

  try {
    const results = await Promise.all(names.map((name) => runBrowser(name, port)))
    printReport(results, url)
    const failed = results.some((result) => result.failures.length > 0)
    if (server) server.child.kill('SIGTERM')
    process.exit(failed ? 1 : 0)
  } finally {
    if (server && server.child.exitCode === null) server.child.kill('SIGTERM')
  }
}

main().catch((error) => {
  console.error(error instanceof Error ? error.stack || error.message : error)
  process.exit(1)
})
