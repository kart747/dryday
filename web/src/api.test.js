import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { MESSAGES, REFUSED_MESSAGE, getMaps, getNearest, localize, sendLooksWrong } from './api.js'

const photo = new File(['original bytes'], 'IMG_1.jpg', { type: 'image/jpeg' })
const map = { id: 'lane01', version: 1, captured_on: '2026-12-25' }
const corners = [[610, 1180], [760, 1176], [802, 1310]]
const drain = { id: 'drain-03', outline_px: corners, danger_zone_px: corners, direction: 'About 3 m ahead' }
const nearby = { id: 'drain-04', distance_m: 1.8, direction: 'behind you' }
const located = { status: 'located', map, message: MESSAGES.drain, hazards: [drain] }
const reply = (body, init) => new Response(typeof body === 'string' ? body : JSON.stringify(body), init)

beforeEach(() => vi.stubGlobal('fetch', vi.fn()))
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('uploads the original file, untouched, with the street', async () => {
  fetch.mockResolvedValue(reply(located))
  expect(await localize(photo, 'lane01')).toEqual(located)
  const [url, request] = fetch.mock.calls[0]
  expect(url).toMatch(/\/v1\/localize$/)
  expect(request.method).toBe('POST')
  expect(request.body.get('map_id')).toBe('lane01')
  expect(await request.body.get('photo').text()).toBe('original bytes')
  expect(request.body.get('photo').name).toBe('IMG_1.jpg')
  // The browser must write this header itself, because it holds the form boundary.
  expect(request.headers).toBeUndefined()
})

test('has the exact wording from CONTRACT.md', () => {
  expect(MESSAGES).toEqual({
    drain: "Open drain here. Don't step here.",
    nearby: "Open drain near you, outside this photo. Don't walk through the water.",
    noDrain: 'No mapped drain in this view. This does not mean it is safe.',
  })
})

test.each([
  ['no drain', { hazards: [], message: MESSAGES.noDrain }],
  ['a drain outside the photo', { hazards: [], nearby_hazards: [nearby], message: MESSAGES.nearby }],
  ['a drain in the photo and one outside', { nearby_hazards: [nearby] }],
])('accepts an answer with %s', async (_, part) => {
  fetch.mockResolvedValue(reply({ ...located, ...part }))
  expect(await localize(photo, 'lane01')).toEqual({ ...located, ...part })
})

test('keeps the refusal the server sent', async () => {
  const refused = { status: 'refused', reason: 'too_few_inliers', message: REFUSED_MESSAGE }
  fetch.mockResolvedValue(reply(refused))
  expect(await localize(photo, 'lane01')).toEqual(refused)
})

test.each([
  ['a server error', () => reply('oops', { status: 500 })],
  ['a photo that is too big', () => reply({ detail: 'The photo is too big' }, { status: 413 })],
  ['another success code', () => reply(located, { status: 201 })],
  ['a web page instead of JSON', () => reply('<html>tunnel</html>')],
  ['an empty answer', () => reply('null')],
  ['an unknown status', () => reply({ status: 'ok', message: 'hello' })],
  ['a located answer without a message', () => reply({ ...located, message: undefined })],
  ['a located answer without drains listed', () => reply({ ...located, hazards: undefined })],
  ['a message that is not one of the fixed ones', () => reply({ ...located, message: 'Safe to walk' })],
  ['a drain with the message for no drain', () => reply({ ...located, message: MESSAGES.noDrain })],
  ['a drain nearby with the message for no drain', () =>
    reply({ ...located, hazards: [], nearby_hazards: [nearby], message: MESSAGES.noDrain })],
  ['the drain message without a drain', () => reply({ ...located, hazards: [] })],
  ['a drain without an outline', () => reply({ ...located, hazards: [{ ...drain, outline_px: [] }] })],
  ['a drain without a danger zone', () =>
    reply({ ...located, hazards: [{ ...drain, danger_zone_px: undefined }] })],
  ['a corner that is not a number', () =>
    reply({ ...located, hazards: [{ ...drain, outline_px: [[null, 2], [3, 4], [5, 6]] }] })],
  ['a drain without a direction', () => reply({ ...located, hazards: [{ ...drain, direction: undefined }] })],
  ['a nearby drain without a distance', () =>
    reply({ ...located, nearby_hazards: [{ ...nearby, distance_m: null }] })],
  ['an answer about another street', () => reply({ ...located, map: { ...map, id: 'market02' } })],
])('refuses on %s', async (_, answer) => {
  fetch.mockResolvedValue(answer())
  expect(await localize(photo, 'lane01')).toMatchObject({
    status: 'refused',
    message: "Can't locate this street. Don't walk through the water.",
  })
})

test('refuses when the network fails', async () => {
  fetch.mockRejectedValue(new TypeError('Failed to fetch'))
  expect(await localize(photo, 'lane01')).toMatchObject({ status: 'refused', message: REFUSED_MESSAGE })
})

test('refuses when the server never answers', async () => {
  vi.useFakeTimers()
  fetch.mockImplementation((_, { signal }) => new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason))
  }))
  const answer = localize(photo, 'lane01')
  await vi.advanceTimersByTimeAsync(60_000)
  expect(await answer).toMatchObject({ status: 'refused', message: REFUSED_MESSAGE })
})

test('lists the streets', async () => {
  fetch.mockResolvedValue(reply([{ id: 'lane01' }]))
  expect(await getMaps()).toEqual([{ id: 'lane01' }])
  expect(fetch.mock.calls[0][0]).toMatch(/\/v1\/maps$/)
})

test('fails loudly when the street list is not a list', async () => {
  fetch.mockResolvedValueOnce(reply('bad', { status: 502 })).mockResolvedValueOnce(reply({ detail: 'x' }))
  await expect(getMaps()).rejects.toThrow()
  await expect(getMaps()).rejects.toThrow()
})

test('suggests the nearest street', async () => {
  const lane = { id: 'lane01', lat: 12.97, lon: 77.59 }
  fetch.mockResolvedValue(reply(lane))
  expect(await getNearest(12.971, 77.59)).toEqual(lane)
  expect(fetch.mock.calls[0][0]).toMatch(/\/v1\/maps\/near\?lat=12.971&lon=77.59$/)
})

test('suggests nothing when the nearest mapped street is far away', async () => {
  fetch.mockResolvedValue(reply({ id: 'lane01', lat: 12.97, lon: 77.59 }))
  expect(await getNearest(13.08, 80.27)).toBeNull()
})

test('suggests nothing when no street has a location', async () => {
  fetch.mockResolvedValue(reply('null'))
  expect(await getNearest(12.97, 77.59)).toBeNull()
})

test('stops the upload when the person cancels', async () => {
  fetch.mockImplementation((_, { signal }) => new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason))
  }))
  const cancel = new AbortController()
  const answer = localize(photo, 'lane01', cancel.signal)
  cancel.abort()
  expect(await answer).toMatchObject({ status: 'refused' })
})

test('reports a marker that looks wrong', async () => {
  fetch.mockResolvedValue(reply({ ok: true }))
  await sendLooksWrong('r_8f2a')
  const [url, request] = fetch.mock.calls[0]
  expect(url).toMatch(/\/v1\/feedback$/)
  expect(request.method).toBe('POST')
  expect(request.headers).toEqual({ 'Content-Type': 'application/json' })
  expect(JSON.parse(request.body)).toEqual({ result_id: 'r_8f2a', kind: 'looks_wrong' })
})

test('a report the server turns down is an error', async () => {
  fetch.mockResolvedValue(reply({ detail: [] }, { status: 422 }))
  await expect(sendLooksWrong('r_8f2a')).rejects.toThrow()
})
