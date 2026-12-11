import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { extname, resolve, sep } from 'node:path'
import { chromium, expect } from '@playwright/test'

const root = resolve(process.argv[2])
const host = 'https://valuecompass.invalid'
const archive = JSON.parse(await readFile(resolve(root, 'snapshot.json'), 'utf8'))
const market = archive.endpoints['/market-pe']
const mime = {
  '.html': 'text/html; charset=utf-8', '.js': 'application/javascript',
  '.css': 'text/css', '.png': 'image/png', '.json': 'application/json',
}
const browser = await chromium.launch({ executablePath: process.env.VC_CHROMIUM || undefined })
try {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
  const outside = []
  await context.route('**/*', async route => {
    const target = new URL(route.request().url())
    if (target.origin !== host || target.pathname.startsWith('/api/')) {
      outside.push(target.href)
      await route.abort()
      return
    }
    const path = resolve(root, '.' + (target.pathname === '/' ? '/index.html' : target.pathname))
    assert.ok(path.startsWith(root + sep))
    try {
      await route.fulfill({ body: await readFile(path), contentType: mime[extname(path)] || 'application/octet-stream' })
    } catch {
      await route.abort()
    }
  })
  const page = await context.newPage()
  const pageErrors = []
  page.on('pageerror', error => pageErrors.push(error.message))
  await page.goto(host + '/#board')
  await expect(page.getByRole('status').filter({ hasText: '离线档案' })).toContainText(
    archive.metadata.quote_trade_day,
  )
  await expect(page.getByRole('heading', { name: '市场 PE 观察' })).toBeVisible()
  await expect(page.getByText(`可比候选 ${market.ranked} 只`, { exact: false })).toBeVisible()
  await page.getByText('查看 PE 候选与计算依据', { exact: true }).click()
  const row = page.locator('summary').filter({ hasText: /^第 1 · / })
  await row.click()
  await expect(page.locator('li').filter({ has: row }).getByText('归母净利 TTM', { exact: true })).toBeVisible()
  await page.getByRole('navigation').getByText('公司数据').click()
  await page.getByLabel('证券代码或企业名称').fill('000786')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await expect(page.getByRole('heading', { name: '北新建材', exact: true })).toBeVisible()
  const period = page.getByLabel('报告期')
  await period.selectOption('2025-12-31')
  await expect(page.getByText('利润表', { exact: true })).toBeVisible()
  await page.getByRole('navigation').getByText('已存评测').click()
  await page.getByRole('button', { name: /北新建材/ }).click()
  await expect(page.getByRole('heading', { name: '北新建材 · 评测详情' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '研究简评' })).toBeVisible()
  assert.deepEqual(outside, [])
  assert.deepEqual(pageErrors, [])
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
  console.log('PASS packaged assets, no external requests, company search, market screening and archived rating')
} finally {
  await browser.close()
}
