<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { get } from './api'
import UiButton from './ui/UiButton.vue'
import UiState from './ui/UiState.vue'
import UiDisclosure from './ui/UiDisclosure.vue'
import UiTable from './ui/UiTable.vue'
import UiDialog from './ui/UiDialog.vue'
import { Activity } from 'lucide-vue-next'
import { displayValue } from './display'

type Entry = { rank: number; snapshot_id: string; security: string; name: string | null; industry: string | null; overall: number; valuation_date: string }
type Board = {
  id: string; as_of: string; universe_size: number; researched: number; eligible: number
  excluded: Record<string, number>; entries: Entry[]; coverage: number; scored_coverage?: number
  market_dates: string[]; published: boolean
}
type Candidate = { security: string; name: string | null; industry: string | null; disclosed: string; peer_percentile: number | null; peer_count: number | null }
type Screen = { period: string; universe_size: number; covered: number; qualified: number; candidates: Candidate[] }
type QuotedPE = { rank: number; security: string; name: string; industry: string; pe_ttm: string
  market_cap_cny: string; net_income_ttm_cny: string; quote_timestamp_shanghai: string; score: number
  valuation_peers: number; low_pe_percentile: number; peer_percentile: number
  earnings_inputs: { disclosed: string; parent_net_income_cny: string }[] }
type BroadPE = { mode: string; trade_day: string; period: string; matched_financials: number; positive_pe: number
  ranked: number; captures: { accepted: number; requested: number; earliest_quote_shanghai: string
  latest_quote_shanghai: string }; earnings: { period: string; source: string }[]; entries: QuotedPE[] }
type Replay = { status: string; available_snapshots: number; total_return?: number; benchmark_return?: number; periods: unknown[] }
type State = { board: Board | null; research_preview: Board | null; latest_update: { day: string; state: string; failures: number } | null }
const result = ref<State>()
const screen = ref<Screen | null>()
const broad = ref<BroadPE | null>()
const start = ref('')
const end = ref('')
const benchmark = ref('000786')
const replayResult = ref<Replay>()
const replayError = ref('')
const replayBusy = ref(false)
const replayTexts: Record<string, string> = {
  insufficient_point_in_time_coverage: '可回放的历史榜单不足。',
  insufficient_ranked_securities: '历史榜单没有足够入选公司。',
  insufficient_benchmark_data: '参考证券行情不足。',
  insufficient_future_prices: '成交日后的价格区间不足。',
  unpriced_holdings: '部分股票没有可用退出价格，无法计算完整结果。',
  exploratory: '未复权价格诊断，费用及收盘成交为假设。',
}
async function runReplay() {
  replayResult.value = undefined
  replayError.value = ''
  replayBusy.value = true
  try {
    const query = new URLSearchParams({ start: start.value, end: end.value, benchmark: benchmark.value })
    replayResult.value = await get<Replay>('/research/backtest?' + query)
  } catch (error) { replayError.value = (error as Error).message }
  finally { replayBusy.value = false }
}
const failed = ref('')
function openMarketEvidence() {
  const panel = document.getElementById('market-evidence')
  if (!(panel instanceof HTMLDetailsElement)) return
  panel.open = true
  panel.querySelector('summary')?.focus()
}
const industry = ref('')
const includePreview = ref(false)
const limit = ref(30)
const displayed = computed(() => includePreview.value ? result.value?.research_preview : result.value?.board ?? result.value?.research_preview)
const industries = computed(() => [...new Set(displayed.value?.entries.flatMap(row => row.industry ? [row.industry] : []) ?? [])])
const entries = computed(() => (displayed.value?.entries ?? []).filter(entry => !industry.value || entry.industry === industry.value).slice(0, limit.value))
const exclusions: Record<string, string> = {
  name_risk_warning: '证券名称有风险标记', missing_foundation_data: '基础数据不足',
  insufficient_scoring_data: '评分覆盖不足', veto: '触发风险否决',
}
const states: Record<string, string> = { running: '正在更新', failed: '更新失败', partial: '数据覆盖未达发布条件', published: '已生成' }
onMounted(async () => {
  const [board, financial, pe] = await Promise.allSettled([
    get<State>('/value-board'), get<Screen | null>('/market-screen'), get<BroadPE | null>('/market-pe'),
  ])
  if (board.status === 'fulfilled') result.value = board.value
  else failed.value = board.reason instanceof Error ? board.reason.message : '榜单读取失败。'
  if (financial.status === 'fulfilled') screen.value = financial.value
  if (pe.status === 'fulfilled') broad.value = pe.value
})
</script>

<template>
  <header class="page-heading"><h1>价值榜</h1><p>查看市场研究排行、正式榜单和数据覆盖。</p></header>
  <section v-if="broad" class="panel market-hero" aria-labelledby="market-heading">
    <div class="hero-label"><Activity :size="18" aria-hidden="true" />市场研究快照</div>
    <h2 id="market-heading">沪深京 A 股</h2>
    <p class="market-context">{{ broad.trade_day }} · {{ broad.mode === 'close' ? '收盘后' : '盘中' }} · 财报期 {{ broad.period }}</p>
    <dl class="hero-stats">
      <div><dt>可比候选</dt><dd><strong>{{ broad.ranked.toLocaleString('zh-CN') }}</strong><small>有研究分</small></dd></div>
      <div><dt>行情覆盖</dt><dd><strong>{{ broad.captures.accepted.toLocaleString('zh-CN') }}</strong><small>共 {{ broad.captures.requested.toLocaleString('zh-CN') }} 只</small></dd></div>
      <div><dt>匹配利润</dt><dd><strong>{{ broad.matched_financials.toLocaleString('zh-CN') }}</strong><small>同口径财报</small></dd></div>
    </dl>
  </section>
  <section v-if="broad?.entries.length" class="panel">
    <div class="section-heading table-heading">
      <div><h2>{{ broad.mode === 'close' ? '收盘研究排行' : '盘中研究排行' }}</h2><p class="muted">前 5 名 · 研究分 / 100</p></div>
      <UiDialog label="评分口径" title="市场研究分">
        <p>同行财报质量分位占 60%，低 PE 分位占 40%。</p>
        <p>每只股票的行情时间、财报及计算依据见市场 PE 观察。</p>
      </UiDialog>
    </div>
    <UiTable label="市场研究排行前五名">
      <thead><tr><th scope="col">名次</th><th scope="col">证券</th><th scope="col" class="wide-only">行业</th><th scope="col" class="number-col">研究分</th></tr></thead>
      <tbody>
        <tr v-for="row in broad.entries.slice(0, 5)" :key="row.security">
          <td class="numeric">{{ row.rank }}</td>
          <th scope="row">{{ row.name }}<small class="code">{{ row.security }}</small></th>
          <td class="wide-only muted">{{ row.industry }}</td>
          <td class="number-col numeric score-col">{{ row.score.toFixed(2) }}</td>
        </tr>
      </tbody>
    </UiTable>
    <a class="ui-button evidence-link" data-variant="quiet" href="#market-evidence" @click.prevent="openMarketEvidence">查看完整候选与依据</a>
  </section>
  <section class="panel research">
    <h2>正式榜单</h2>
    <UiState v-if="failed" tone="error">{{ failed }}</UiState>
    <UiState v-else-if="!result" tone="loading">正在读取榜单…</UiState>
    <template v-else>
      <p v-if="result.latest_update">最近更新 {{ result.latest_update.day }} · {{ states[result.latest_update.state] || result.latest_update.state }}
        <span v-if="result.latest_update.failures"> · {{ result.latest_update.failures }} 项获取失败</span>
      </p>
      <label v-if="result.board && result.research_preview">
        <input v-model="includePreview" type="checkbox" @change="industry = ''" /> 查看最近候选诊断
      </label>
      <UiState v-if="!displayed" tone="empty">暂时没有可查询的榜单。</UiState>
      <template v-else>
        <UiState v-if="!displayed.published" tone="warning" title="未达到正式发布门槛">下列结果来自当前可详细评分的样本。</UiState>
        <dl>
          <div><dt>评测日期</dt><dd>{{ displayed.as_of }}</dd></div>
          <div><dt>行情日期</dt><dd>{{ displayed.market_dates.join('、') || '暂缺' }}</dd></div>
          <div><dt>已核验范围</dt><dd>{{ displayed.researched }} / {{ displayed.universe_size }} 只</dd></div>
          <div><dt>达到详细评分条件</dt><dd>{{ displayed.eligible }} 只
            <span v-if="displayed.scored_coverage != null">（{{ (displayed.scored_coverage * 100).toFixed(2) }}%）</span>
          </dd></div>
        </dl>
        <div class="research-form">
          <label for="board-industry">行业</label>
          <select id="board-industry" v-model="industry">
            <option value="">全部行业</option>
            <option v-for="value in industries" :key="value">{{ value }}</option>
          </select>
          <label for="board-limit">显示数量</label>
          <select id="board-limit" v-model.number="limit"><option>10</option><option>30</option><option>50</option><option>100</option></select>
        </div>
        <UiState v-if="!entries.length" tone="empty">该范围暂无可评分股票。</UiState>
        <ol v-else class="rating-list">
          <li v-for="row in entries" :key="row.security">
            <span class="muted">第 {{ row.rank }} · {{ row.industry || '行业暂缺' }} · {{ row.valuation_date }}</span>
            <a class="rating-result board-link" :href="'#research/' + row.snapshot_id">{{ row.name || row.security }} · {{ row.overall }} 分</a>
          </li>
        </ol>
        <UiDisclosure><template #title>排除原因</template>
          <p v-for="(count, code) in displayed.excluded" :key="code">{{ exclusions[code] || code }} · {{ count }} 只</p>
        </UiDisclosure>
      </template>
    </template>
  </section>
  <section v-if="screen" class="panel research">
    <h2>财报初筛</h2>
    <p>{{ screen.period }} · 可核验 {{ screen.covered }} / {{ screen.universe_size }} 只 · 符合初筛 {{ screen.qualified }} 只</p>
    <p class="muted">条件为正利润、正经营现金流和正净资产收益率。按行业内 ROE 与净利率平均分位排列。</p>
    <UiDisclosure v-if="screen.candidates.length">
      <template #title>查看候选</template>
      <ul class="rating-list">
        <li v-for="entry in screen.candidates" :key="entry.security">
          <strong>{{ entry.name || entry.security }} · {{ entry.security }}</strong>
          <span class="muted">披露 {{ entry.disclosed }} · {{ entry.industry || '行业暂缺' }}</span>
          <span v-if="entry.peer_percentile != null" class="muted">同行平均分位 {{ entry.peer_percentile }}% · {{ entry.peer_count }} 只</span>
        </li>
      </ul>
    </UiDisclosure>
  </section>
  <section v-if="broad" class="panel research">
    <h2>市场 PE 观察</h2>
    <p>{{ broad.trade_day }} · {{ broad.mode === 'close' ? '收盘后快照' : '盘中快照' }} · 研究观察</p>
    <p class="muted">行情 {{ broad.captures.accepted }} / {{ broad.captures.requested }} 只 · 匹配利润 {{ broad.matched_financials }} 只 · 正 PE {{ broad.positive_pe }} 只 · 可比候选 {{ broad.ranked }} 只</p>
    <p>同行财报质量分位占 60%，低 PE 分位占 40%。数据与正式价值榜分开保留。</p>
    <UiDisclosure id="market-evidence">
      <template #title>查看 PE 候选与计算依据</template>
      <ol class="rating-list">
        <li v-for="row in broad.entries" :key="row.security">
          <UiDisclosure>
            <template #title>第 {{ row.rank }} · {{ row.name }} · {{ row.score.toFixed(2) }} 分</template>
            <p>{{ row.security }} · {{ row.industry }} · 可比 {{ row.valuation_peers }} 只</p>
            <dl>
              <div><dt>市盈率 TTM</dt><dd>{{ row.pe_ttm != null ? Number(row.pe_ttm).toFixed(2) : '暂缺' }}</dd></div>
              <div><dt>行情时刻</dt><dd>{{ row.quote_timestamp_shanghai }}</dd></div>
              <div><dt>总市值</dt><dd>{{ displayValue(row.market_cap_cny, 'CNY') }}</dd></div>
              <div><dt>归母净利 TTM</dt><dd>{{ displayValue(row.net_income_ttm_cny, 'CNY') }}</dd></div>
            </dl>
            <p v-for="(entry, index) in row.earnings_inputs" :key="index" class="muted">
              {{ broad.earnings[index]?.period }} · {{ displayValue(entry.parent_net_income_cny, 'CNY') }} · 来源公告 {{ entry.disclosed }}
            </p>
          </UiDisclosure>
        </li>
      </ol>
    </UiDisclosure>
  </section>
  <section class="panel research">
    <h2>历史验证</h2>
    <UiDisclosure>
      <template #title>查询回放区间</template>
      <form class="research-form" @submit.prevent="runReplay">
        <label for="replay-start">开始日期</label><input id="replay-start" v-model="start" type="date" required />
        <label for="replay-end">结束日期</label><input id="replay-end" v-model="end" type="date" required />
        <label for="benchmark">参考证券代码</label><input id="benchmark" v-model="benchmark" required maxlength="10" />
        <UiButton type="submit" :disabled="replayBusy">检查可用区间</UiButton>
      </form>
      <UiState v-if="replayError" tone="error">{{ replayError }}</UiState>
      <div v-if="replayResult" role="status">
        <p>{{ replayTexts[replayResult.status] || replayResult.status }}</p>
        <p>可用快照 {{ replayResult.available_snapshots }} 份</p>
        <p v-if="replayResult.total_return !== undefined">区间价格变化 {{ (replayResult.total_return * 100).toFixed(2) }}%</p>
      </div>
    </UiDisclosure>
  </section>
</template>
