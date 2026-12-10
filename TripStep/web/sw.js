// Offline: keep the app itself on the phone, so the hotel card and emergency phrases open without signal
// (metro stations, a dead SIM). Network first: online you always get the latest files; offline, the last copy.
// Read-aloud audio (/api/tts) is kept too, so phrases prepared while online can still be played.
// Every other /api call goes straight to the network: map, routes and answers need internet.
const SHELL = 'tripstep-shell-v2'
const AUDIO = 'tripstep-audio-v1'
const FILES = ['/welcome.html', '/', '/index.html', '/real.css', '/chat.css', '/real.js', '/chat.js', '/i18n.js', '/listen.js',
  '/voice.js', '/emergency.js', '/vendor/vue.esm-browser.prod.js', '/assets/favicon.svg', '/assets/satoshi.woff2', '/assets/manrope.woff2',
  '/locales/tripstep.json', '/locales/en.json', '/locales/zh.json', '/photo-credits.json']
const MAX_AUDIO = 120

self.addEventListener('install', event => {
  event.waitUntil(caches.open(SHELL).then(c => Promise.all(FILES.map(f => c.add(f).catch(() => {})))).then(() => self.skipWaiting()))
})

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith('tripstep-') && k !== SHELL && k !== AUDIO).map(k => caches.delete(k))))
    .then(() => self.clients.claim()))
})

async function networkFirst(request, cacheName, fallbackUrl) {
  const cache = await caches.open(cacheName)
  try {
    const response = await fetch(request)
    if (response.status === 200) {
      await cache.put(request, response.clone())
      if (cacheName === AUDIO) trim(cache)
    }
    return response
  } catch (error) {
    const hit = await cache.match(request) || (fallbackUrl && await cache.match(fallbackUrl))
    if (hit) return hit
    throw error
  }
}

async function trim(cache) {
  const keys = await cache.keys()
  for (const old of keys.slice(0, Math.max(0, keys.length - MAX_AUDIO))) await cache.delete(old)
}

self.addEventListener('fetch', event => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin) return
  if (url.pathname === '/api/tts') {
    event.respondWith(networkFirst(new Request(url.href), AUDIO))  // no Range header: the cache keeps the whole file
    return
  }
  if (url.pathname.startsWith('/api/')) return
  event.respondWith(networkFirst(request, SHELL, request.mode === 'navigate' ? '/welcome.html' : null))
})
