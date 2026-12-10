import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium, expect } from '@playwright/test'

const baseURL = process.env.VC_BROWSER_URL ?? 'http://127.0.0.1:3000'
const output = resolve(process.env.VC_SCREENSHOTS ?? '../reports')
const browser = await chromium.launch({ executablePath: process.env.VC_CHROMIUM || undefined })
const entities = [
  ['000786', '北新建材'], ['600206', '有研新材'], ['603960', '克来机电'], ['600103', '青山纸业'],
]
await mkdir(output, { recursive: true })
try {
  for (const [width, height] of [[360, 800], [390, 844], [1280, 900]]) {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1,
      isMobile: width < 600, hasTouch: width < 600 })
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    await page.goto(baseURL)
    await expect(page.getByRole('heading', { name: '企业数据验证' })).toBeVisible()
    const field = page.getByLabel('证券代码或企业名称')
    for (const [code, name] of width === 390 ? entities : entities.slice(0, 1)) {
      await field.fill(code)
      await page.getByRole('button', { name: '搜索', exact: true }).click()
      await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
      await expect(page.getByRole('heading', { name: '数据完整度与更新' })).toBeVisible()
    }
    if (width === 390) {
      if (process.env.VC_CHECK_RECOVERED_FAILURE === '1') {
        const recovered = page.locator('details').filter({ hasText: /历史估值 来源市盈率 TTM · 有效/ })
        await recovered.locator('summary').click()
        await expect(recovered.getByText(/JSONDecodeError/)).toBeVisible()
      }
      await field.fill('北新建材')
      await page.getByRole('button', { name: '搜索', exact: true }).click()
      await expect(page.getByRole('heading', { name: '北新建材', exact: true })).toBeVisible()
      await page.getByLabel('报告期').selectOption('2025-12-31')
      await expect(page.getByText('11%', { exact: true })).toBeVisible()
      await page.getByText('利润表', { exact: true }).click()
      await expect(page.getByText('营业收入', { exact: true })).toBeVisible()
      await page.screenshot({ path: resolve(output, 'mobile-390.png'), fullPage: true })
    }
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width, 'viewport overflow')
    assert.deepEqual(errors, [])
    await page.close()
    console.log(`PASS ${width}x${height}`)
  }
} finally {
  await browser.close()
}
