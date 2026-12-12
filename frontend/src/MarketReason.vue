<script setup lang="ts">
import type { ResearchEntry } from './research'
import { displayValue } from './display'
defineProps<{ row: ResearchEntry; earnings: { period: string; source: string }[] }>()
</script>

<template>
  <p v-if="row.score == null">未评分原因 · {{ row.reason }}</p>
  <template v-else>
    <p>{{ row.security }} · {{ row.industry }} · 第 {{ row.rank }} 名</p>
    <p>研究分 {{ row.score.toFixed(2) }} / 1000 · 仅供研究排序</p>
    <p>{{ row.reason }}</p>
    <dl>
      <div><dt>财务质量 60%</dt><dd>{{ row.quality_percentile }} 分位 · {{ row.peer_count }} 家</dd></div>
      <div><dt>净资产收益率</dt><dd>{{ displayValue(row.roe, 'ratio') }}</dd></div>
      <div><dt>净利率</dt><dd>{{ displayValue(row.net_margin, 'ratio') }}</dd></div>
      <div><dt>每股经营现金流</dt><dd>{{ displayValue(row.operating_cash_per_share, 'CNY') }}</dd></div>
      <div><dt>财报披露</dt><dd>{{ row.disclosed }}</dd></div>
      <div><dt>低市盈率 40%</dt><dd>{{ row.value_percentile }} 分位 · {{ row.valuation_peers }} 家</dd></div>
      <div><dt>市盈率 TTM</dt><dd>{{ displayValue(row.pe_ttm, 'multiple') }}</dd></div>
      <div><dt>行情时刻</dt><dd>{{ row.quote_timestamp_shanghai }}</dd></div>
      <div><dt>总市值</dt><dd>{{ displayValue(row.market_cap_cny, 'CNY') }}</dd></div>
      <div><dt>归母净利 TTM</dt><dd>{{ displayValue(row.net_income_ttm_cny, 'CNY') }}</dd></div>
    </dl>
    <p v-for="(entry, index) in row.earnings_inputs" :key="index" class="muted">
      {{ earnings[index]?.period }} · {{ displayValue(entry.parent_net_income_cny, 'CNY') }} · 公告 {{ entry.disclosed }}
    </p>
  </template>
</template>
