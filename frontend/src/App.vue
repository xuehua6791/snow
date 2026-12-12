<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, ref } from 'vue'
import { get, type Company, type MetricReport, type Observation, type Quality, type Security, type Update } from './api'
import AppShell from './ui/AppShell.vue'
import UiButton from './ui/UiButton.vue'
import UiState from './ui/UiState.vue'
import UiDisclosure from './ui/UiDisclosure.vue'
import { Search } from 'lucide-vue-next'
import { datasets, displayDate, displayValue, labels, states } from './display'

const ResearchDesk = defineAsyncComponent(() => import('./ResearchDesk.vue'))
const DailyBoard = defineAsyncComponent(() => import('./DailyBoard.vue'))
const pageHash = ref(location.hash)
const showResearch = computed(() => pageHash.value === '#research' || pageHash.value.startsWith('#research/'))
const showBoard = computed(() => pageHash.value === '#board')
const activeSnapshot = computed(() => showResearch.value ? pageHash.value.split('/')[1] : undefined)
function routeResearch() { pageHash.value = location.hash }
window.addEventListener('hashchange', routeResearch)
onBeforeUnmount(() => window.removeEventListener('hashchange', routeResearch))
const PriceChart = defineAsyncComponent(() => import('./PriceChart.vue'))
const query = ref('')
const results = ref<Security[]>([])
const company = ref<Company>()
const reports = ref<Observation[]>([])
const market = ref<Observation[]>([])
const metric = ref<MetricReport>()
const quality = ref<Quality>()
const updates = ref<Update[]>([])
const period = ref('')
const error = ref('')
const searchMessage = ref('')
const searching = ref(false)
const loading = ref(false)
let searchRequest: AbortController | undefined
let detailsRequest: AbortController | undefined
let periodRequest: AbortController | undefined

const points = computed(() => market.value.flatMap(row => {
  const close = row.values.close
  if (row.dataset !== 'price' || !row.period || typeof close !== 'object' || close?.value == null) return []
  return [{ date: row.period, value: Number(close.value) }]
}).sort((a, b) => a.date.localeCompare(b.date)))

const currentReports = computed(() => reports.value.filter(row => row.period === period.value))

async function search() {
  searchRequest?.abort()
  const request = searchRequest = new AbortController()
  if (!query.value.trim()) return
  searching.value = true
  searchMessage.value = ''
  results.value = []
  try {
    const found = await get<Security[]>('/securities?query=' + encodeURIComponent(query.value.trim()), request.signal)
    results.value = found
    if (found.length === 1) await open(found[0])
    if (!found.length) searchMessage.value = '本地数据库没有匹配证券。'
  } catch (failure) {
    if (!request.signal.aborted) searchMessage.value = (failure as Error).message
  } finally {
    if (searchRequest === request) searching.value = false
  }
}

async function open(security: Security) {
  detailsRequest?.abort()
  periodRequest?.abort()
  const request = detailsRequest = new AbortController()
  loading.value = true
  company.value = undefined
  error.value = ''
  const prefix = '/securities/' + encodeURIComponent(security.id)
  try {
    const [detail, statements, metrics, coverage, status, quotes] = await Promise.all([
      get<Company>(prefix, request.signal),
      get<Observation[]>(prefix + '/statements', request.signal),
      get<MetricReport>(prefix + '/metrics', request.signal),
      get<Quality>(prefix + '/quality', request.signal),
      get<Update[]>(prefix + '/updates', request.signal),
      get<Observation[]>(prefix + '/market', request.signal),
    ])
    if (request.signal.aborted) return
    company.value = detail
    reports.value = statements
    metric.value = metrics
    period.value = metrics.period ?? ''
    quality.value = coverage
    updates.value = status
    market.value = quotes
  } catch (failure) {
    if (!request.signal.aborted) error.value = (failure as Error).message
  } finally {
    if (detailsRequest === request) loading.value = false
  }
}

async function changePeriod(event: Event) {
  periodRequest?.abort()
  const request = periodRequest = new AbortController()
  const next = (event.target as HTMLSelectElement).value
  if (!company.value) return
  error.value = ''
  try {
    const data = await get<MetricReport>('/securities/' + encodeURIComponent(company.value.id) +
      '/metrics?period=' + encodeURIComponent(next), request.signal)
    if (!request.signal.aborted) {
      metric.value = data
      period.value = next
    }
  } catch (failure) {
    if (!request.signal.aborted) error.value = (failure as Error).message
  }
}

onBeforeUnmount(() => {
  searchRequest?.abort()
  detailsRequest?.abort()
  periodRequest?.abort()
})
</script>

<template>
  <AppShell :route="showResearch ? 'research' : showBoard ? 'board' : 'company'">
    <ResearchDesk v-if="showResearch" :snapshot-id="activeSnapshot" />
    <DailyBoard v-else-if="showBoard" />
    <template v-else>
    <header class="page-heading"><h1>公司数据</h1><p>查询企业资料、财务报表与数据来源。</p></header>
    <section class="search-panel">
      <form role="search" @submit.prevent="search">
        <label for="query">证券代码或企业名称</label>
        <div class="search-row">
          <input id="query" v-model="query" maxlength="60" autocomplete="off" placeholder="例如 000786 或 北新建材" required />
          <UiButton type="submit" :disabled="searching"><Search :size="18" aria-hidden="true" />{{ searching ? '搜索中' : '搜索' }}</UiButton>
        </div>
      </form>
      <UiState v-if="searchMessage" tone="info">{{ searchMessage }}</UiState>
      <div v-else-if="!company && !loading && !searching && !results.length" class="examples">
        <span class="muted">查询示例</span>
        <UiButton v-for="example in [{ name: '北新建材', code: '000786' }, { name: '贵州茅台', code: '600519' }]"
          :key="example.code" variant="secondary" @click="query = example.code; search()">{{ example.name }}</UiButton>
      </div>
      <ul v-if="results.length > 1" class="results">
        <li v-for="security in results" :key="security.id">
          <UiButton variant="secondary" class="result" @click="open(security)">{{ security.name ?? '名称缺失' }} · {{ security.id }}</UiButton>
        </li>
      </ul>
    </section>

    <UiState v-if="loading" tone="loading">正在读取本地数据…</UiState>
    <UiState v-if="error" tone="error">{{ error }}</UiState>
    <template v-if="company">
      <section class="panel company">
        <div>
          <span class="code">{{ company.id }}</span>
          <h2>{{ company.name ?? '公司名称缺失' }}</h2>
          <p v-if="company.profile?.values.company_name">{{ company.profile.values.company_name }}</p>
        </div>
        <dl>
          <div><dt>行业</dt><dd>{{ company.industry?.values.classification ?? '缺失' }}</dd></div>
          <div><dt>上市日期</dt><dd>{{ company.profile?.values.listed_on ?? '缺失' }}</dd></div>
          <div><dt>证券状态</dt><dd>{{ company.profile?.values.status ?? '待核实' }}</dd></div>
          <div><dt>数据来源</dt><dd>{{ company.profile?.source ?? '缺失' }}</dd></div>
          <div><dt>入库时间</dt><dd>{{ displayDate(company.profile?.retrieved_utc ?? null) }}</dd></div>
        </dl>
      </section>

      <section class="panel">
        <h2>财务报表与指标</h2>
        <UiState v-if="!metric?.available_periods.length" tone="empty">暂无可读取的财报数据。</UiState>
        <template v-else>
          <label for="period">报告期</label>
          <select id="period" :value="period" @change="changePeriod">
            <option v-for="entry in metric.available_periods" :key="entry" :value="entry">{{ entry }}</option>
          </select>
          <div class="metrics">
            <div v-for="(item, name) in metric.metrics" :key="name" class="metric">
              <span>{{ labels[name] ?? name }}</span>
              <strong v-if="item.status === 'ok'">{{ displayValue(item.value, item.unit) }}</strong>
              <span v-else class="muted">{{ states[item.status] ?? item.status }}</span>
            </div>
          </div>
          <UiDisclosure v-for="row in currentReports" :key="row.dataset">
            <template #title>{{ datasets[row.dataset] }}</template>
            <p class="muted">披露 {{ row.disclosed ?? '缺失' }} · 版本 {{ row.revision }} · {{ row.source }}</p>
            <dl>
              <template v-for="(field, name) in row.values" :key="name">
                <div v-if="field && typeof field === 'object'">
                  <dt>{{ labels[name] ?? name }}</dt>
                  <dd>{{ displayValue(field.value, field.unit) }}</dd>
                </div>
              </template>
            </dl>
          </UiDisclosure>
        </template>
      </section>

      <section v-if="points.length" class="panel">
        <h2>不复权收盘价</h2>
        <PriceChart :points="points" />
      </section>

      <section class="panel">
        <h2>数据完整度与更新</h2>
        <p>已入库 {{ quality?.datasets_present.length ?? 0 }} 类</p>
        <p v-if="quality?.datasets_missing.length" class="muted">
          缺失 {{ quality.datasets_missing.map(key => datasets[key] ?? key).join('、') }}
        </p>
        <p v-for="(coverage, name) in quality?.current_fields" :key="name" class="muted">
          {{ datasets[name] }}字段 {{ coverage.known }} / {{ coverage.total }}
        </p>
        <UiDisclosure v-for="entry in updates" :key="entry.source + entry.dataset + entry.variant">
          <template #title>{{ datasets[entry.dataset] }} {{ labels[entry.variant] ?? '' }} · {{ states[entry.status] ?? entry.status }}</template>
          <dl>
            <div><dt>数据来源</dt><dd>{{ entry.publisher }} · {{ entry.source }}</dd></div>
            <div><dt>上次尝试</dt><dd>{{ displayDate(entry.attempted_utc) }}</dd></div>
            <div><dt>最后成功获取</dt><dd>{{ displayDate(entry.last_success_utc) }}</dd></div>
            <div v-if="entry.last_failure_utc"><dt>最后失败</dt><dd>{{ displayDate(entry.last_failure_utc) }}</dd></div>
            <div v-if="entry.last_failure_reason"><dt>失败原因</dt><dd>{{ entry.last_failure_reason }}</dd></div>
          </dl>
        </UiDisclosure>
      </section>
    </template>
    </template>
  </AppShell>
</template>
