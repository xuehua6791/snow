export const datasets: Record<string, string> = {
  profile: '公司概况', industry: '行业分类', price: '历史行情', income: '利润表',
  balance: '资产负债表', cashflow: '现金流量表', indicators: '来源财务指标',
  valuation: '历史估值', dividend: '分红', disclosure: '财报公告',
}

export const labels: Record<string, string> = {
  revenue: '营业收入', cost: '营业成本', net_income: '净利润', parent_net_income: '归母净利润',
  adjusted_parent_profit: '扣非归母净利润', pretax: '利润总额', income_tax: '所得税费用',
  interest_expense: '利息费用', assets: '总资产', liability: '总负债', equity: '净资产',
  parent_equity: '归母净资产', current_assets: '流动资产', current_liability: '流动负债',
  cash: '货币资金', goodwill: '商誉', operating_cash: '经营活动现金流净额', capex: '资本支出',
  short_loans: '短期借款', long_loans: '长期借款', bonds: '应付债券', lease_liability: '租赁负债',
  current_noncurrent_liab: '一年内到期的非流动负债',
  roe: '净资产收益率', roa: '总资产收益率', roic: '投入资本回报率', gross_margin: '毛利率',
  net_margin: '净利率', revenue_growth: '营业收入增长率', adjusted_profit_growth: '扣非利润增长率',
  operating_cash_to_profit: '经营现金流 / 净利润', fcf: '自由现金流', debt_asset_ratio: '资产负债率',
  interest_bearing_debt: '有息负债', current_ratio: '流动比率', interest_coverage: '利息保障倍数',
  goodwill_to_equity: '商誉 / 净资产', pe: '市盈率', pb: '市净率', dividend_yield: '股息率',
  fcf_yield: '自由现金流收益率', pe_ttm: '来源市盈率 TTM', market_cap: '来源总市值',
}

export const states: Record<string, string> = {
  ok: '有效', cached: '使用缓存', failed: '获取失败', empty: '无可用数据',
  missing_input: '输入缺失', insufficient_history: '历史数据不足', invalid_input: '输入无效',
  zero_denominator: '分母为零', negative_denominator: '分母为负',
  invalid_tax_rate: '有效税率超出范围', annual_required: '仅年度适用',
  unmatched_market_date: '估值时点未对齐', financial_rules_pending: '金融行业待单独定义',
  real_estate_rules_pending: '房地产行业待单独定义', cyclical_rules_pending: '周期行业待单独定义',
  unknown_industry_rules_pending: '行业未知，适用规则待确认',
}

export function displayValue(value: string | null, unit: string): string {
  if (value === null || !Number.isFinite(Number(value))) return '缺失'
  const number = Number(value)
  if (unit === 'ratio') return number.toLocaleString('zh-CN', { style: 'percent', maximumFractionDigits: 2 })
  const format = (n: number) => n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
  if (unit === 'CNY' && Math.abs(number) >= 1e8) return format(number / 1e8) + ' 亿元'
  return format(number) + (unit === 'CNY' ? ' 元' : unit === 'multiple' ? ' 倍' : '')
}

export function displayDate(value: string | null): string {
  return value ? value.slice(0, 19).replace('T', ' ') + ' UTC' : '暂无'
}

// Stored detail ratings and their original rule thresholds remain on a 0–100 scale.
export function detailedScore(value?: number | null): string {
  return value == null ? '暂缺' : (value * 10).toFixed(1)
}
