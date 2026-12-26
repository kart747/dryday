// @vitest-environment node
import { resolve } from 'node:path'
import { build } from 'vite'
import { afterEach, beforeAll, beforeEach, expect, test, vi } from 'vitest'

const SITE = 'https://dryday.example/some/folder/'
let output, handlers, stores, server

beforeAll(async () => {
  const built = await build({ root: resolve(import.meta.dirname, '..'), logLevel: 'silent', build: { write: false } })
  output = Object.fromEntries(built.output.map((file) => [file.fileName, file.source ?? file.code]))
})

/** Runs the worker of a real build, with a small stand-in for the browser's store. */
beforeEach(() => {
  handlers = {}
  stores = new Map()
  server = vi.fn(async () => new Response('from the server'))
  const open = async (name) => {
    if (!stores.has(name)) stores.set(name, new Map())
    const store = stores.get(name)
    return {
      addAll: async (files) => files.forEach(({ url }) => store.set(url, `kept ${url}`)),
      match: async (url) => store.get(url),
    }
  }
  const caches = {
    open,
    match: async ({ url }) => [...stores.values()].map((store) => store.get(url)).find(Boolean),
    keys: async () => [...stores.keys()],
    delete: async (name) => stores.delete(name),
  }
  const self = { location: new URL(`${SITE}sw.js`), addEventListener: (name, run) => (handlers[name] = run) }
  new Function('self', 'caches', 'fetch', output['sw.js'])(self, caches, server)
})
afterEach(() => vi.useRealTimers())

const run = async (name) => {
  let work
  handlers[name]({ waitUntil: (promise) => (work = promise) })
  await work
}
/** What the worker answers, or undefined when it leaves the request to the browser. */
const ask = (path, more = {}) => {
  let answer
  handlers.fetch({ request: { url: SITE + path, method: 'GET', mode: 'cors', ...more }, respondWith: (promise) => (answer = promise) })
  return answer
}
const openPage = () => ask('?from=whatsapp', { mode: 'navigate' })

test('it keeps every script, style and font of the build', async () => {
  await run('install')
  const [kept] = stores.values()
  const assets = Object.keys(output).filter((file) => file.startsWith('assets/'))
  expect(assets.some((file) => file.includes('RideScreen'))).toBe(true)
  for (const file of assets) expect(kept.has(SITE + file), file).toBe(true)
  expect(kept.has(SITE)).toBe(true)
})

test('it never touches an answer, a photo or a saved result', async () => {
  await run('install')
  for (const path of ['v1/drains', 'v1/localize', 'v1/maps', 'healthz', 'saved/results.json', 'saved/a.jpg', 'samples/a.jpg']) {
    expect(ask(path), path).toBeUndefined()
    expect([...stores.values()].some((kept) => kept.has(SITE + path)), path).toBe(false)
  }
  expect(ask('assets/x.js', { method: 'POST' })).toBeUndefined()
  expect(ask('docs', { mode: 'navigate' })).toBeUndefined()
})

test('the page comes from the server when it answers, so an update arrives at once', async () => {
  await run('install')
  expect(await (await openPage()).text()).toBe('from the server')
})

test('the kept page opens without a connection and when the server is broken', async () => {
  await run('install')
  server.mockRejectedValue(new TypeError('offline'))
  expect(await openPage()).toBe(`kept ${SITE}`)
  server.mockResolvedValue(new Response('tunnel is down', { status: 530 }))
  expect(await openPage()).toBe(`kept ${SITE}`)
})

test('a network that never answers holds the page up for 4 seconds, not longer', async () => {
  await run('install')
  vi.useFakeTimers()
  server.mockReturnValue(new Promise(() => {}))
  let page
  openPage().then((answer) => (page = answer))
  await vi.advanceTimersByTimeAsync(3900)
  expect(page).toBeUndefined()
  await vi.advanceTimersByTimeAsync(200)
  expect(page).toBe(`kept ${SITE}`)
})

test('the files of the old version go once the new one takes over, and nothing else', async () => {
  stores.set('dryday-old', new Map()).set('another app', new Map())
  await run('install')
  await run('activate')
  expect([...stores.keys()]).toHaveLength(2)
  expect(stores.has('another app')).toBe(true)
  expect(stores.has('dryday-old')).toBe(false)
})
