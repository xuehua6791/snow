import { androidOffline, archived } from './androidArchive'

export interface Security {
  id: string
  code: string
  exchange: string
  name: string | null
}

export interface SourceValue {
  value: string | null
  original_field: string
  original_unit: string
  unit: string
}

export interface Observation {
  dataset: string
  source: string
  retrieved_utc: string
  period: string | null
  kind: string
  disclosed: string | null
  revision: number
  quality: string
  values: Record<string, SourceValue | string | null>
}

export interface Company extends Security {
  profile: Observation | null
  industry: Observation | null
}

export interface Metric {
  value: string | null
  unit: string
  status: string
}

export interface MetricReport {
  period: string | null
  metrics: Record<string, Metric>
  available_periods: string[]
}

export interface Update {
  dataset: string
  variant: string
  source: string
  publisher: string
  status: string
  attempted_utc: string
  retrieved_utc: string | null
  last_success_utc: string | null
  last_failure_utc: string | null
  last_failure_reason: string | null
  rows: number
  reason: string | null
}

export interface Quality {
  datasets_present: string[]
  datasets_missing: string[]
  latest_issue_counts: Record<string, number>
  latest_issues: { rule: string; detail: string }[]
  current_fields: Record<string, {known: number; total: number}>
}

export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  if (androidOffline) return archived<T>(path, signal)
  const response = await fetch('/api/v1' + path, { signal })
  const body = await response.json()
  if (!response.ok) throw new Error(body.error?.message ?? '请求失败')
  return body as T
}

export async function send<T>(path: string, data?: unknown, method = 'POST'): Promise<T> {
  if (androidOffline) throw new Error('安卓离线版仅查看已归档的评测。')
  const response = await fetch('/api/v1' + path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  const body = await response.json()
  if (!response.ok) throw new Error(body.error?.message ?? '请求失败')
  return body as T
}
