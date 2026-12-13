import assert from 'node:assert/strict'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { chromium, expect } from '@playwright/test'

const profile = await mkdtemp(join(tmpdir(), 'valuecompass-browser-'))
let context
const base = process.env.VC_BROWSER_URL || 'http://127.0.0.1:3002'
try {
  context = await chromium.launchPersistentContext(profile, {
    executablePath: process.env.VC_CHROMIUM || undefined,
    viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
  })
  const page = context.pages()[0] || await context.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(base)
  await page.getByRole('navigation').getByText('批量评测').click()
  await page.getByText('导入股票分组', { exact: true }).click()
  await page.getByLabel('股票代码或 CSV 内容').fill('000786\n600206\nSZ.000786\n600103')
  await page.getByRole('button', { name: '预览导入' }).click()
  await expect(page.getByText('识别 3 只，本地有数据 3 只，去重 1 只。')).toBeVisible()
  await page.getByLabel('分组名称').fill('隔离测试 · 四家真实样本')
  await page.getByRole('button', { name: '保存分组' }).click()
  await page.getByLabel('评测数量').fill('2')
  await page.getByRole('button', { name: '开始评测' }).click()
  await expect(page.getByText('2 / 2 已完成')).toBeVisible()
  await page.getByRole('button', { name: /北新建材/ }).click()
  await expect(page.getByRole('heading', { name: '北新建材 · 评测详情' })).toBeVisible()
  await expect(page.getByText('评分明细', { exact: true })).toBeVisible()
  await expect(page.getByText(/证据来源/)).toBeVisible()
  await expect(page.getByRole('heading', { name: '研究简评' })).toBeVisible()
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
  const install = await page.evaluate(async () => {
    await navigator.serviceWorker.ready
    const manifest = await (await fetch('/manifest.webmanifest')).json()
    return { display: manifest.display, icons: manifest.icons.length, start: manifest.start_url }
  })
  assert.deepEqual(install, { display: 'standalone', icons: 2, start: '/#research' })
  if (process.env.VC_CHECK_INSTALLABILITY === '1') {
    const cdp = await context.newCDPSession(page)
    const eligibility = await cdp.send('Page.getInstallabilityErrors')
    assert.deepEqual(eligibility.installabilityErrors, [])
    await cdp.detach()
  }
  await page.reload()
  await expect(page.getByText('2 / 2 已完成')).toBeVisible()
  await page.getByRole('navigation').getByText('价值榜').click()
  await expect(page.getByText(/部分数据预览/)).toBeVisible()
  await expect(page.getByRole('heading', { name: '财报初筛' })).toBeVisible()
  const screen = await (await page.request.get(base + '/api/v1/market-screen')).json()
  assert.ok(screen.qualified > 0)
  await expect(page.getByText(new RegExp('符合初筛 ' + screen.qualified + ' 只'))).toBeVisible()
  if (process.env.VC_CHECK_BREADTH === '1') {
    const pe = await (await page.request.get(base + '/api/v1/market-pe')).json()
    assert.ok(pe.matched_financials > 5000 && pe.ranked > 2000 && pe.formal === false)
    await expect(page.getByRole('heading', { name: '市场 PE 观察' })).toBeVisible()
    await page.getByText('查看 PE 候选与计算依据', { exact: true }).click()
    const topName = page.getByText('第 1 · ' + pe.entries[0].name, { exact: false })
    await topName.click()
    await expect(page.locator('li').filter({ has: topName }).getByText('归母净利 TTM', { exact: true })).toBeVisible()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
  }
  await page.getByRole('link', { name: /北新建材/ }).click()
  await expect(page.getByRole('heading', { name: '北新建材 · 评测详情' })).toBeVisible()
  if (process.env.VC_RESEARCH_SCREENSHOT) {
    await page.screenshot({ path: process.env.VC_RESEARCH_SCREENSHOT })
  }
  await context.setOffline(true)
  await page.reload()
  await expect(page.getByText(/当前离线/)).toBeVisible()
  assert.deepEqual(errors, [])
  console.log('PASS 390px import, deduplication, quantity, rating, details, summary, resume, candidate board and PWA offline shell')
} finally {
  if (context) await context.close()
  await rm(profile, { recursive: true, force: true })
}
