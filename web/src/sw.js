/**
 * Keeps the app itself on the phone, so it opens without a connection. Only the files of the build:
 * never an answer of the server, a photo or a map, so an old result can't look new.
 * The build fills in FILES and VERSION, see vite.config.js.
 */
const KEPT = `dryday-${VERSION}`
const PAGE = new URL('./', self.location).href
const OWN = new Set(FILES.map((file) => new URL(file, PAGE).href))
const PAGE_WAIT_MS = 4000 // a storm often leaves a network that accepts everything and answers nothing

self.addEventListener('install', (event) => {
  const files = [...OWN].map((file) => new Request(file, { cache: 'no-cache' }))
  event.waitUntil(caches.open(KEPT).then((kept) => kept.addAll(files)))
})

// Runs when no page of the old version is open any more, so none loses its files.
self.addEventListener('activate', (event) => {
  const old = (name) => name.startsWith('dryday-') && name !== KEPT
  event.waitUntil(caches.keys().then((names) => Promise.all(names.filter(old).map((name) => caches.delete(name)))))
})

/** The newest page from the server, or the kept one if the server is slow, broken or not there. */
async function openPage(request) {
  const kept = await (await caches.open(KEPT)).match(PAGE)
  if (!kept) return fetch(request)
  const fresh = fetch(request).then((answer) => (answer.status >= 500 ? kept : answer))
  const late = new Promise((done) => setTimeout(done, PAGE_WAIT_MS, kept))
  return Promise.race([fresh, late]).catch(() => kept)
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  const url = request.url.split(/[?#]/)[0]
  if (request.method !== 'GET') return
  if (request.mode === 'navigate') {
    if (url === PAGE || url === `${PAGE}index.html`) event.respondWith(openPage(request))
  } else if (OWN.has(url) || url.startsWith(`${PAGE}assets/`)) {
    // Names in assets/ change with their content, so a kept one is never out of date.
    event.respondWith(caches.match(request, { ignoreVary: true }).then((kept) => kept ?? fetch(request)))
  }
})
