import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium, expect } from '@playwright/test'

const root = process.env.VC_UI_TEST_URL
assert.ok(root, 'Set VC_UI_TEST_URL to a seeded local test server')
const output = resolve(process.env.VC_UI_SCREENSHOTS || fileURLToPath(new URL('../../reports/ui-foundation/', import.meta.url)))
const browser = await chromium.launch({
  executablePath: process.env.VC_CHROMIUM || undefined,
  args: ['--no-sandbox'],
})
await mkdir(output, { recursive: true })

const pairings = [
  ['--ink', '--surface'], ['--muted', '--surface'], ['--muted', '--surface-subtle'],
  ['--accent-ink', '--accent'], ['--accent', '--accent-soft'], ['--warning', '--warning-soft'],
  ['--danger', '--danger-soft'], ['--hero-ink', '--hero'], ['--hero-muted', '--hero'],
  ['--hero-highlight', '--hero'],
]
const luminance = hex => {
  if (/^#[0-9a-f]{3}$/i.test(hex)) hex = '#' + [...hex.slice(1)].map(c => c + c).join('')
  assert.match(hex, /^#[0-9a-f]{6}$/i)
  return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0)
}
let minContrast = Infinity
function inspectTokens(values) {
  for (const [a, b] of pairings) {
    const [lighter, darker] = [luminance(values[a]), luminance(values[b])].sort((x, y) => y - x)
    const ratio = (lighter + 0.05) / (darker + 0.05)
    minContrast = Math.min(ratio, minContrast)
    assert.ok(ratio >= 4.5, `${a} / ${b} contrast ${ratio.toFixed(2)}`)
  }
}

async function checkLayout(page, width, theme) {
  const measured = await page.evaluate(names => {
    const root = document.documentElement
    const style = getComputedStyle(root)
    return {
      scrollWidth: root.scrollWidth,
      viewport: root.clientWidth,
      theme: root.dataset.theme,
      nav: [...document.querySelectorAll('.app-nav a')].map(link => ({
        width: link.getBoundingClientRect().width,
        height: link.getBoundingClientRect().height,
      })),
      tokens: Object.fromEntries(names.map(name => [name, style.getPropertyValue(name).trim()])),
    }
  }, [...new Set(pairings.flat())])
  assert.equal(measured.theme, theme)
  assert.equal(measured.viewport, width)
  assert.ok(measured.scrollWidth <= width, `Horizontal overflow ${width}/${theme}: ${measured.scrollWidth}`)
  assert.equal(measured.nav.length, 3)
  assert.ok(measured.nav.every(link => link.width >= 44 && link.height >= 44))
  inspectTokens(measured.tokens)
}

const real = await fetch(new URL('/api/v1/value-board', root)).then(r => r.json())
const record = (real.board || real.research_preview)?.entries[0]
assert.ok(record?.snapshot_id, 'Use captured company and rating data for the browser checks')

try {
  for (const width of [360, 375, 390, 430, 1440]) {
    for (const colorScheme of ['light', 'dark']) {
      const context = await browser.newContext({
        viewport: { width, height: width === 1440 ? 1000 : 844 }, colorScheme,
        isMobile: width < 920, hasTouch: width < 920, locale: 'zh-CN',
        reducedMotion: 'reduce', serviceWorkers: 'block',
      })
      const page = await context.newPage()
      const errors = []
      page.on('pageerror', error => errors.push(error.message))
      await page.goto(root + '#board')
      await expect(page.getByRole('table', { name: '市场研究排行前五名' })).toBeVisible()
      await checkLayout(page, width, colorScheme)
      const heroCountsFit = await page.locator('.hero-stats strong').evaluateAll(counts => counts.map(count => {
        const range = document.createRange()
        range.selectNodeContents(count)
        const column = count.closest('div').getBoundingClientRect()
        return range.getClientRects().length === 1 && range.getBoundingClientRect().right <= column.right + 1
      }))
      assert.deepEqual(heroCountsFit, [true, true, true], `Market counts wrap or overflow at ${width}px`)
      if (colorScheme === 'light' || width === 390 || width === 1440) {
        await page.screenshot({ path: resolve(output, `board-${width}-${colorScheme}.png`) })
      }
      if (width === 390 && colorScheme === 'light') {
        const opener = page.getByRole('button', { name: '评分口径' })
        await opener.click()
        await expect(page.getByRole('dialog')).toBeVisible()
        await page.keyboard.press('Escape')
        await expect(opener).toBeFocused()
        await page.locator('tbody tr').first().getByRole('button').click()
        await expect(page.getByRole('dialog')).toContainText('财务质量 60%')
        await expect(page.getByRole('dialog')).toContainText('低市盈率 40%')
        await page.screenshot({ path: resolve(output, 'reason-390-light.png') })
        await page.keyboard.press('Escape')
        await page.getByRole('link', { name: '查看完整候选与依据' }).click()
        assert.equal(new URL(page.url()).hash, '#board')
        await expect(page.locator('#market-evidence')).toHaveAttribute('open', '')
        const evidence = page.locator('#market-evidence')
        await evidence.getByRole('button', { name: '末页' }).click()
        await expect(evidence).toContainText('5561–5582')
        await page.getByLabel('评分状态').selectOption('unscored')
        await expect(evidence).toContainText('共 3045 只')
        await page.getByLabel('代码或名称').fill('920001')
        await evidence.getByRole('button', { name: '查询证券' }).click()
        await expect(evidence).toContainText('共 1 只')
        await evidence.getByText(/纬达光电.*未评分/).click()
        await expect(evidence.getByText(/未评分原因.*近四季/)).toBeVisible()
        await checkLayout(page, width, colorScheme)
      }

      await page.getByRole('link', { name: '公司数据', exact: true }).click()
      await page.getByLabel('证券代码或企业名称').fill('000786')
      await page.getByRole('button', { name: '搜索', exact: true }).click()
      await expect(page.getByRole('heading', { name: '北新建材', exact: true })).toBeVisible()
      await expect(page.getByRole('img', { name: '最近不复权收盘价走势图' }).locator('canvas').first()).toBeVisible()
      await checkLayout(page, width, colorScheme)
      if (width === 390 && colorScheme === 'light') {
        await page.evaluate(() => window.scrollTo(0, 0))
        await page.screenshot({ path: resolve(output, 'company-390-light.png') })
        const periods = await page.getByLabel('报告期').locator('option').evaluateAll(items => items.map(item => item.value))
        assert.ok(periods.length > 1)
        await page.getByLabel('报告期').selectOption(periods[1])
        await expect(page.getByLabel('报告期')).toHaveValue(periods[1])
        await expect(page.getByText('利润表', { exact: true })).toBeVisible()
      }

      await page.goto(root + '#research/' + record.snapshot_id)
      await expect(page.locator('#score-title')).toBeVisible()
      await expect(page.getByText('综合评分', { exact: true })).toBeVisible()
      await page.getByText('企业质量明细', { exact: true }).click()
      await checkLayout(page, width, colorScheme)
      if (width === 390 && colorScheme === 'dark') {
        await page.evaluate(() => window.scrollTo(0, 0))
        await page.screenshot({ path: resolve(output, 'rating-390-dark.png') })
      }
      assert.deepEqual(errors, [])
      console.log(`PASS ${width}px ${colorScheme}: market, company/chart and rating`)
      await context.close()
    }
  }

  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme: 'light' })
  const page = await context.newPage()
  await page.goto(root + '#research')
  await page.getByRole('button', { name: /切换主题/ }).click()
  await page.getByRole('button', { name: /切换主题/ }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByText('导入股票分组', { exact: true }).click()
  if (process.env.VC_UI_WRITE_TESTS === '1') {
    await page.getByLabel('同花顺分组分享链接、股票代码或 CSV').fill('000786\n920002\n000786')
    await page.getByRole('button', { name: '预览导入' }).click()
    await expect(page.getByText(/识别 2 只.*去重 1 只/)).toBeVisible()
    await page.getByLabel('分组名称').fill('界面回归测试')
    await page.getByRole('button', { name: '保存分组' }).click()
    await page.getByRole('button', { name: '开始评测' }).click()
    await expect(page.getByText('2 / 2 已完成')).toBeVisible()
    await expect(page.getByText('暂缺', { exact: false }).first()).toBeVisible()
    console.log('PASS real local import, deduplication, save, batch and visible missing score')
  }
  await context.setOffline(true)
  await expect(page.getByText('当前离线', { exact: true })).toBeVisible()
  assert.ok(await page.getByRole('button', { name: '预览导入' }).isDisabled())
  await context.close()
  console.log(`PASS persistent theme, offline state and token contrast; minimum ${minContrast.toFixed(2)}:1`)
} finally {
  await browser.close()
}
