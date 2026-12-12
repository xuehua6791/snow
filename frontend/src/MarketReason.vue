<script setup lang="ts">
import type { ResearchEntry } from './research'
import { displayValue } from './display'
import UiDisclosure from './ui/UiDisclosure.vue'
const vendors: Record<string, string> = { tencent: '腾讯证券', 'ths-export': '同花顺导入文件', ifind: '同花顺 iFinD' }
defineProps<{ source: string; day: string; row: ResearchEntry; earnings: { period: string; source: string }[] }>()
</script>

<template>
  <p v-if="row.score == null">未评分原因 · {{ row.reason }}</p>
  <template v-else>
    <p>{{ row.security }} · {{ row.industry }} · 第 {{ row.rank }} 名</p>
    <p>研究分 {{ row.score.toFixed(2) }} / 1000 · 仅供研究排序</p>
    <p class="reason-summary">{{ row.reason }}</p>
    <dl>
      <div><dt>财务质量 60%</dt><dd>{{ row.quality_percentile }} 分位 · {{ row.peer_count }} 家</dd></div>
      <div><dt>净资产收益率</dt><dd>{{ displayValue(row.roe, 'ratio') }}</dd></div>
      <div><dt>净利率</dt><dd>{{ displayValue(row.net_margin, 'ratio') }}</dd></div>
      <div><dt>每股经营现金流</dt><dd>{{ displayValue(row.operating_cash_per_share, 'CNY') }}</dd></div>
      <div><dt>财报披露</dt><dd>{{ row.disclosed }}</dd></div>
      <div><dt>低市盈率 40%</dt><dd>{{ row.value_percentile }} 分位 · {{ row.valuation_peers }} 家</dd></div>
      <div><dt>市盈率 TTM</dt><dd>{{ displayValue(row.pe_ttm, 'multiple') }}</dd></div>
      <div><dt>行情来源</dt><dd>{{ vendors[source?.split(':')[0]] ?? '来源待核实' }}</dd></div>
      <div><dt>行情时间</dt><dd>{{ row.quote_timestamp_shanghai?.slice(0, 19).replace('T', ' ') ?? day + ' 日线' }}</dd></div>
      <div><dt>总市值</dt><dd>{{ displayValue(row.market_cap_cny, 'CNY') }}</dd></div>
      <div><dt>归母净利 TTM</dt><dd>{{ displayValue(row.net_income_ttm_cny, 'CNY') }}</dd></div>
    </dl>
    <p v-if="source?.startsWith('ifind:')">市值按收盘价 × 总股本估算</p>
    <UiDisclosure>
      <template #title>计算依据与原始来源</template>
      <p>市盈率 = 总市值 ÷ 近四季归母净利</p>
      <p class="muted">{{ source }}</p>
      <p v-for="(entry, index) in row.earnings_inputs" :key="index" class="muted">
      {{ earnings[index]?.period }} · {{ displayValue(entry.parent_net_income_cny, 'CNY') }} · 公告 {{ entry.disclosed }}
      </p>
      <p v-for="vendor in new Set(earnings.map(item => item.source))" :key="vendor" class="muted">{{ vendor }}</p>
    </UiDisclosure>
  </template>
</template>

<style scoped>
.reason-summary { background: var(--accent-soft); color: var(--ink); padding: 12px; border-radius: 10px; }
.muted { overflow-wrap: anywhere; }
</style>
