import { describe, expect, it } from 'vitest'
import { displayDate, displayValue } from '../src/display'

describe('财务字段展示', () => {
  it('保留零、负值和空值的差异', () => {
    expect(displayValue(null, 'ratio')).toBe('缺失')
    expect(displayValue('0', 'ratio')).toBe('0%')
    expect(displayValue('-0.125', 'ratio')).toBe('-12.5%')
  })
  it('展示标准币种缩放及时间基准', () => {
    expect(displayValue('125000000', 'CNY')).toBe('1.25 亿元')
    expect(displayDate('2026-12-10T07:00:00')).toBe('2026-12-10 07:00:00 UTC')
    expect(displayDate(null)).toBe('暂无')
  })
})
