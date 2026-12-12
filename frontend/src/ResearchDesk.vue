<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { get, send } from './api'
import UiButton from './ui/UiButton.vue'
import UiState from './ui/UiState.vue'
import UiDisclosure from './ui/UiDisclosure.vue'
import UiScoreboard from './ui/UiScoreboard.vue'
import { labels, detailedScore } from './display'

type Score = { score: number | null; coverage: number }
type Result = { security: string; name?: string | null; id?: string; status: string; overall?: number | null; groups?: {quality: Score; valuation: Score} }
type Batch = { id: string; total: number; finished: boolean; results: Result[] }
type Group = { id: string; name: string; symbols: string[] }
type Import = { symbols: string[]; invalid: string[]; available_symbols: string[]; duplicates: number; unsupported_links: number; limit: number; source?: string; group_name?: string; source_count?: number; skipped_count?: number }
type Factor = { group: string; metric: string; weight: number; input: string | null; points: number | null; status: string; zero_point_at: string; full_points_at: string }
type Explanation = { version: string; generator: string; assessment: string; highlights: Factor[]; cautions: Factor[]; unverified: string[] }
type Evidence = { id: number; period: string | null; disclosed: string | null; source: string; revision: number; retrieved_utc: string }
type Snapshot = Result & {
  rules_version: string; annual_period: string | null; valuation_date: string | null; confidence: string; industry: string | null
  as_of: string; factors: Factor[]; risks: { code: string; severity: string }[]; evidence: Evidence[]
}
const statusText: Record<string, string> = {
  provisional: '暂定', high_coverage: '覆盖充分', unscored: '覆盖不足', veto: '触发否决',
  missing_security: '尚未导入证券数据', invalid_input: '输入校验失败',
  insufficient_coverage: '覆盖不足', sector_rules_unavailable: '行业规则待核验',
  security_status_unverified: '证券状态待核验', market_date_unmatched: '市场数据日期未匹配',
  negative_parent_equity: '归母净资产为负', delisted: '已退市', delisting_risk: '退市风险', fraud_confirmed: '已确认财务造假',
  notice: '提示', warning: '警告', listed_name_risk_warning: '证券简称有风险标记',
  missing_input: '缺失输入', unmatched_market_date: '市场数据日期未匹配',
  negative_denominator: '负值分母', zero_denominator: '零值分母', ok: '有效',
}
const customLabels: Record<string, string> = { fcf_margin: '自由现金流率', historical_pe_percentile: '历史市盈率百分位' }

const props = defineProps<{ snapshotId?: string }>()
const guidance: Record<string, string> = {
  independent_veto: '风险否决，优先核查相关证据。',
  complete_evidence_first: '先补齐关键数据，再复评。',
  research_candidate: '进入研究清单，复查估值与风险依据。',
  monitor_key_factors: '持续跟踪，关注较弱指标的变化。',
}
const availableGroups = ref<Group[]>([])
const selectedGroupId = ref('')
const symbols = ref<string[]>([])
const count = ref(0)
const contents = ref('')
const groupName = ref('')
const preview = ref<Import>()
const batch = ref<Batch>()
const details = ref<Snapshot>()
const explanation = ref<Explanation>()
const busy = ref(false)
const batchRunning = ref(false)
const active = ref(true)
const error = ref('')
const online = ref(navigator.onLine)

const pending = computed(() => batch.value && !batch.value.finished)
const scanned = computed(() => batch.value?.results.length ?? 0)
const failed = computed(() => batch.value?.results.filter(row => ['missing_security', 'invalid_input'].includes(row.status)) ?? [])

function selectGroup() {
  const group = availableGroups.value.find(item => item.id === selectedGroupId.value)
  symbols.value = group ? [...group.symbols] : []
  count.value = symbols.value.length
}

function adjustSelection() {
  const group = availableGroups.value.find(item => item.id === selectedGroupId.value)
  if (group) symbols.value = group.symbols.filter(symbol => symbols.value.includes(symbol))
  count.value = symbols.value.length
}

async function guarded(action: () => Promise<void>) {
  error.value = ''
  try { await action() } catch (failure) { error.value = (failure as Error).message }
}

async function getFile(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  await guarded(async () => {
    if (file.size > 480_000) throw new Error('文件过大，请分批导入。')
    const bytes = await file.arrayBuffer()
    const utf8 = new TextDecoder().decode(bytes)
    contents.value = utf8.includes('\ufffd') ? new TextDecoder('gb18030').decode(bytes) : utf8
    preview.value = undefined
  })
}

async function prepare() {
  busy.value = true
  preview.value = undefined
  try { await guarded(async () => {
    preview.value = await send<Import>('/watchlists/preview', { content: contents.value })
    if (preview.value.group_name && !groupName.value.trim()) groupName.value = preview.value.group_name
  }) } finally { busy.value = false }
}

async function saveGroup() {
  if (!preview.value?.symbols.length) return
  busy.value = true
  try { await guarded(async () => {
    const saved = await send<Group>('/watchlists', { name: groupName.value, symbols: preview.value!.symbols })
    availableGroups.value.unshift(saved)
    selectedGroupId.value = saved.id
    selectGroup()
    groupName.value = ''
    preview.value = undefined
    contents.value = ''
  }) } finally { busy.value = false }
}

function restoreId(): string | null {
  try { return localStorage.getItem('vc-active-batch') } catch { return null }
}

function saveId(id: string) {
  try { localStorage.setItem('vc-active-batch', id) } catch { /* Continue in this tab if storage is unavailable. */ }
}

async function advance() {
  if (batchRunning.value || !batch.value) return
  batchRunning.value = true
  try {
    while (active.value && batch.value && !batch.value.finished) {
      batch.value = await send<Batch>('/rating-batches/' + encodeURIComponent(batch.value.id) + '/run?count=4')
    }
  } finally { batchRunning.value = false }
}

async function start(selected: string[]) {
  await guarded(async () => {
    if (!selected.length) return
    details.value = undefined
    batch.value = await send<Batch>('/rating-batches', { symbols: selected })
    saveId(batch.value.id)
    await advance()
  })
}

async function openSnapshot(id: string, focusDetails = true) {
  explanation.value = undefined
  await guarded(async () => {
    const path = '/ratings/' + encodeURIComponent(id)
    details.value = await get<Snapshot>(path)
    if (focusDetails) {
      await nextTick()
      const title = document.getElementById('score-title')
      title?.focus({ preventScroll: true })
      title?.scrollIntoView({ block: 'start' })
    }
    const readout = await get<Explanation>(path + '/explanation')
    if (details.value?.id === id) explanation.value = readout
  })
}

watch(() => props.snapshotId, (id) => {
  if (id && /^[a-f0-9]{64}$/.test(id) && online.value) void openSnapshot(id, false)
}, { immediate: true })

function updateOnline() { online.value = navigator.onLine }
onMounted(() => {
  window.addEventListener('online', updateOnline)
  window.addEventListener('offline', updateOnline)
  void guarded(async () => {
    if (!online.value) return
    availableGroups.value = await get<Group[]>('/watchlists')
    const id = restoreId()
    if (id) batch.value = await get<Batch>('/rating-batches/' + encodeURIComponent(id))
  })
})
onBeforeUnmount(() => {
  active.value = false
  window.removeEventListener('online', updateOnline)
  window.removeEventListener('offline', updateOnline)
})
</script>

<template>
  <header class="page-heading"><h1>{{ snapshotId ? '评测详情' : '批量评测' }}</h1><p>{{ snapshotId ? '查看企业质量、估值水平和风险依据。' : '导入股票分组，查看逐股评分和研究依据。' }}</p></header>
  <section v-if="details" class="panel research" aria-labelledby="score-title">
    <div class="section-heading">
      <div><h2 id="score-title" tabindex="-1">{{ details.name || details.security }} · 评测详情</h2><p class="code">{{ details.security }}</p></div>
      <span class="badge" :data-tone="details.confidence === 'veto' ? 'danger' : details.confidence === 'high_coverage' ? undefined : 'warning'">
        {{ statusText[details.confidence] || details.confidence }}
      </span>
    </div>
    <p class="muted">评测日 {{ details.as_of }} · 规则 {{ details.rules_version }}</p>
    <UiScoreboard :scores="[
      { label: '综合评分', score: details.overall, primary: true },
      { label: '企业质量', score: details.groups?.quality.score },
      { label: '估值水平', score: details.groups?.valuation.score },
    ]" />
    <p class="muted">详评按企业质量 75%、估值 25% 计算，风险可独立否决。分项满分 100。</p>
    <p class="muted">财报期 {{ details.annual_period ?? '暂缺' }} · 行情日 {{ details.valuation_date ?? '暂缺' }}</p>
    <UiDisclosure open>
      <template #title>风险提示 · {{ details.risks.length }} 项</template>
      <UiState v-for="risk in details.risks" :key="risk.code" :tone="risk.severity === 'veto' ? 'error' : 'warning'"
        :title="statusText[risk.severity] || risk.severity">{{ statusText[risk.code] || risk.code }}</UiState>
      <p v-if="!details.risks.length" class="muted">此快照没有记录风险提示。</p>
    </UiDisclosure>
    <div v-if="explanation" class="research-note">
      <h3>研究简评</h3>
      <p>{{ guidance[explanation.assessment] }}</p>
      <p v-if="explanation.highlights.length">相对较强 {{ explanation.highlights.map(x => labels[x.metric] || customLabels[x.metric] || x.metric).join('、') }}</p>
      <p v-if="explanation.cautions.length">优先核对 {{ explanation.cautions.map(x => labels[x.metric] || customLabels[x.metric] || x.metric).join('、') }}</p>
      <small class="muted">{{ explanation.generator === 'local_model' ? '本地模型辅助' : '规则摘要' }} · {{ explanation.version }}</small>
    </div>
    <UiDisclosure v-for="dimension in [{ key: 'quality', label: '企业质量明细' }, { key: 'valuation', label: '估值水平明细' }]" :key="dimension.key">
      <template #title>{{ dimension.label }}</template>
      <dl>
        <div v-for="item in details.factors.filter(row => row.group === dimension.key)" :key="item.metric">
          <dt>{{ labels[item.metric] || customLabels[item.metric] || item.metric }}</dt>
          <dd v-if="item.points !== null">
            {{ item.points }} 分 · 权重 {{ item.weight }} · 输入 {{ item.input ?? '暂缺' }}
            <small class="muted">（零分 {{ item.zero_point_at }}，满分 {{ item.full_points_at }}）</small>
          </dd>
          <dd v-else>{{ statusText[item.status] || item.status }}</dd>
        </div>
      </dl>
    </UiDisclosure>
    <UiDisclosure>
      <template #title>证据来源 · {{ details.evidence.length }} 条</template>
      <p v-for="entry in details.evidence" :key="entry.id" class="muted">
        {{ entry.period || '资料' }} · {{ entry.source }} · 版本 {{ entry.revision }}
        <span v-if="entry.disclosed"> · 披露 {{ entry.disclosed }}</span>
      </p>
    </UiDisclosure>
  </section>

  <section class="panel research">
    <h2>股票分组</h2>
    <UiState v-if="!online" tone="warning" title="当前离线">恢复连接后可继续读取分组和评测。</UiState>
    <UiState v-if="error" tone="error">{{ error }}</UiState>

    <UiDisclosure>
      <template #title>导入股票分组</template>
      <form @submit.prevent="prepare" class="research-form">
        <label for="stock-list">同花顺分组分享链接、股票代码或 CSV</label>
        <textarea id="stock-list" v-model="contents" rows="4" maxlength="160000" required
          placeholder="粘贴完整分享链接（含 # 后参数），或粘贴证券代码。"></textarea>
        <input aria-label="选择 CSV 文件" type="file" accept=".csv,.txt,text/csv,text/plain" @change="getFile" />
        <UiButton :disabled="busy || !online" type="submit">预览导入</UiButton>
      </form>
      <div v-if="preview" class="import-preview" role="status">
        <p>识别 {{ preview.symbols.length }} 只，本地有数据 {{ preview.available_symbols.length }} 只，去重 {{ preview.duplicates }} 只。</p>
        <p v-if="preview.invalid.length">未识别的代码 {{ preview.invalid.slice(0, 20).join('、') }}</p>
        <p v-if="preview.source === 'ths_share'">同花顺分享 {{ preview.source_count }} 项 · 跳过非 A 股或不匹配代码 {{ preview.skipped_count }} 项</p>
        <p v-if="preview.unsupported_links">该链接格式不支持。可粘贴同花顺公开分组链接、代码或 CSV。</p>
        <p v-if="preview.symbols.length > preview.limit">每组最多 {{ preview.limit }} 只，请分批导入。</p>
        <form v-else-if="preview.symbols.length" @submit.prevent="saveGroup" class="research-form">
          <div class="symbols">{{ preview.symbols.join(' · ') }}</div>
          <label for="group-name">分组名称</label>
          <input id="group-name" v-model="groupName" maxlength="80" required />
          <UiButton :disabled="busy" type="submit">保存分组</UiButton>
        </form>
      </div>
    </UiDisclosure>

    <form v-if="availableGroups.length" class="research-form" @submit.prevent="start(symbols.slice(0, count))">
      <label for="group">评测分组</label>
      <select id="group" v-model="selectedGroupId" @change="selectGroup" required>
        <option value="">选择分组</option>
        <option v-for="group in availableGroups" :key="group.id" :value="group.id">{{ group.name }}</option>
      </select>
      <UiDisclosure v-if="selectedGroupId">
        <template #title>选择股票 · {{ symbols.length }} 只</template>
        <div class="checklist">
          <label v-for="symbol in availableGroups.find(x => x.id === selectedGroupId)?.symbols" :key="symbol">
            <input v-model="symbols" type="checkbox" :value="symbol" @change="adjustSelection" /> {{ symbol }}
          </label>
        </div>
      </UiDisclosure>
      <label v-if="symbols.length" for="rating-count">评测数量</label>
      <input v-if="symbols.length" id="rating-count" v-model.number="count" type="number" required min="1" :max="symbols.length" />
      <UiButton type="submit" :disabled="!count || batchRunning || !online">开始评测</UiButton>
    </form>
    <UiState v-else tone="empty">先导入一组股票，即可按数量或整组评测。</UiState>
  </section>

  <section v-if="batch" class="panel research" aria-live="polite">
    <h2>评测结果</h2>
    <p>{{ scanned }} / {{ batch.total }} 已完成</p>
    <progress :value="scanned" :max="batch.total">{{ scanned }}</progress>
    <UiButton v-if="pending && !batchRunning" :disabled="!online" variant="secondary" @click="guarded(advance)">继续评测</UiButton>
    <UiButton v-if="batch.finished && failed.length" :disabled="batchRunning || !online"
      @click="start(failed.map(row => row.security))">重试失败项</UiButton>
    <ul class="rating-list">
      <li v-for="row in batch.results" :key="row.security">
        <UiButton v-if="row.id" type="button" class="rating-result" variant="secondary" @click="openSnapshot(row.id)">
          {{ row.name || row.security }} <small>{{ row.security }}</small>
        </UiButton>
        <strong v-else>{{ row.security }}</strong>
        <span class="muted">{{ statusText[row.status] || row.status }}</span>
        <dl v-if="row.groups">
          <div><dt>综合（千分制）</dt><dd>{{ detailedScore(row.overall) }}</dd></div>
          <div><dt>质量 / 估值</dt><dd>{{ detailedScore(row.groups.quality.score) }} / {{ detailedScore(row.groups.valuation.score) }}</dd></div>
        </dl>
      </li>
    </ul>
  </section>

</template>
