const CACHE = 'valuecompass-shell-v1'

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(['/manifest.webmanifest', '/icon-192.png'])))
})

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(names => Promise.all(
    names.filter(name => name.startsWith('valuecompass-shell-') && name !== CACHE).map(name => caches.delete(name))
  )).then(() => self.clients.claim()))
})

self.addEventListener('fetch', event => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin) return
  if (request.mode === 'navigate' && url.pathname === '/') {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE)
      try {
        const response = await fetch(request)
        if (response.ok && !response.redirected && response.headers.get('content-type')?.includes('text/html')) {
          await cache.put('/', response.clone())
        }
        return response
      } catch {
        return await cache.match('/') ?? new Response('价值罗盘暂不可用，请恢复网络后重新打开。', {
          status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' },
        })
      }
    })())
  } else if (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/icon-') ||
      url.pathname === '/manifest.webmanifest') {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE)
      const stored = await cache.match(request)
      if (stored) return stored
      const response = await fetch(request)
      if (response.ok && !response.redirected) await cache.put(request, response.clone())
      return response
    })())
  }
})
