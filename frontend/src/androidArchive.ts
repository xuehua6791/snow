export const androidOffline = location.hostname === 'valuecompass.invalid'

type Archive = {
  schema: number
  metadata: { exported_utc: string; quote_trade_day: string | null; companies: number }
  directory: { id: string; code: string; exchange: string; name: string | null; rating_id?: string }[]
  endpoints: Record<string, unknown>
}

let pending: Promise<Archive> | undefined

async function load(): Promise<Archive> {
  if (!pending) {
    pending = (async () => {
      const response = await fetch('/snapshot.json')
      if (!response.ok) throw new Error('安装包的数据快照不可读。')
      const data = await response.json() as Archive
      if (data.schema !== 1 || !Array.isArray(data.directory) || !data.endpoints) {
        throw new Error('安装包的数据版本暂不兼容。')
      }
      return data
    })().catch((failure: unknown) => {
      pending = undefined
      throw failure
    })
  }
  return pending
}

export async function archived<T>(path: string, signal?: AbortSignal): Promise<T> {
  const archive = await load()
  if (signal?.aborted) throw new DOMException('请求已取消。', 'AbortError')
  const url = new URL(path, 'https://valuecompass.invalid')
  let result: unknown
  if (url.pathname === '/offline/catalog') {
    result = { ...archive.metadata, ratings: archive.directory.filter(item => item.rating_id) }
  } else if (url.pathname === '/securities') {
    const query = (url.searchParams.get('query') ?? '').toUpperCase().trim()
    result = query ? archive.directory.filter(item =>
      item.id.toUpperCase().startsWith(query) || item.code.startsWith(query)
        || (item.name ?? '').toUpperCase().includes(query)).slice(0, 15) : []
  } else if (Object.prototype.hasOwnProperty.call(archive.endpoints, path)) {
    result = archive.endpoints[path]
  } else {
    throw new Error('安装包中没有这项数据。')
  }
  return result as T
}
