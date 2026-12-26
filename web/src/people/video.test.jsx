import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import AddVideo from './AddVideo.jsx'
import { fit, moments, pickFrames, sharpness } from './videoFrames.js'

vi.mock('./videoFrames.js', async (original) => ({ ...(await original()), pickFrames: vi.fn() }))

const picture = (n) => new File(['x'.repeat(1000)], `video-${n}.jpg`)
let answer, sent
beforeEach(() => {
  localStorage.clear()
  sent = []
  answer = () => new Response(JSON.stringify({ pictures: 2 }))
  vi.stubGlobal('fetch', vi.fn(async (url, options) => { sent.push({ url, ...options }); return answer() }))
  pickFrames.mockReset().mockResolvedValue([picture(1), picture(2)])
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const film = new File(['a big video'], 'v.mp4', { lastModified: new Date(2026, 11, 25, 23, 30).getTime() })
const choose = () => act(async () => fireEvent.change(screen.getByLabelText(/video$/), { target: { files: [film] } }))
const click = (name) => act(async () => fireEvent.click(screen.getByRole('button', { name })))

test('sends the pictures and never the video, with the local day it was filmed', async () => {
  render(<AddVideo drainId="d-1" />)
  await choose()
  fireEvent.change(screen.getByLabelText(/A size you know/), { target: { value: 'It is 60 cm wide' } })
  await click('Send the pictures')
  const [{ url, body }] = sent
  expect(url).toMatch(/\/v1\/drains\/d-1\/video$/)
  expect(body.getAll('pictures').map(({ name }) => name)).toEqual(['video-1.jpg', 'video-2.jpg'])
  expect([body.get('filmed_on'), body.get('note')]).toEqual(['2026-12-25', 'It is 60 cm wide'])
  expect([...body.values()].some((value) => value.name === 'v.mp4')).toBe(false)
  expect(screen.getByText(/does not know this street/)).toBeTruthy() // no promise that it works now
})

test.each([['short', /too short/], ['long', /too long/], ['unreadable', /H\.264/]])('a video that is %s says what to do', async (reason, text) => {
  pickFrames.mockRejectedValue(Object.assign(new Error(reason), { reason }))
  render(<AddVideo drainId="d-1" />)
  await choose()
  expect(screen.getByRole('alert').textContent).toMatch(text)
  expect(sent).toHaveLength(0)
})

test('a failed upload keeps the pictures, so they can be sent again', async () => {
  answer = () => new Response('{}', { status: 503 })
  render(<AddVideo drainId="d-1" />)
  await choose()
  await click('Send the pictures')
  expect(screen.getByRole('alert').textContent).toMatch(/Not sent/)
  answer = () => new Response(JSON.stringify({ pictures: 2 }))
  await click('Send the pictures')
  expect(screen.getByText('2 pictures sent.')).toBeTruthy()
})

test('leaving the page stops the picking', async () => {
  let cancel
  pickFrames.mockImplementation((_, options) => { cancel = options.cancel; return new Promise(() => {}) })
  const { unmount } = render(<AddVideo drainId="d-1" />)
  await choose()
  unmount()
  expect(cancel.aborted).toBe(true)
})

test('looks at every half second, in order, never past the end', () => {
  const all = moments(10.3)
  expect(all).toHaveLength(20)
  const flat = all.flat()
  expect(flat).toEqual([...flat].sort((a, b) => a - b))
  expect(flat.at(-1)).toBeLessThan(10.3)
})

test('a sharp picture scores higher than a soft one, and an empty one scores 0', () => {
  const make = (value) => {
    const data = new Uint8ClampedArray(20 * 20 * 4)
    for (let i = 0; i < 400; i++) data.fill(value(i % 20), 4 * i, 4 * i + 3)
    return { data, width: 20, height: 20 }
  }
  expect(sharpness(make((x) => (x % 2) * 255))).toBeGreaterThan(sharpness(make((x) => x * 12)))
  expect(sharpness(make(() => 0))).toBe(0)
})

test('a picture that is too big is made less exact until it fits, but not without end', async () => {
  const asked = []
  const canvas = { toBlob: (done, _, quality) => { asked.push(quality); done({ size: quality * 1000 }) } }
  expect((await fit(canvas, 650)).size).toBeLessThanOrEqual(650)
  expect(asked).toHaveLength(3)
  await fit(canvas, 1)
  expect(Math.min(...asked)).toBeGreaterThan(0.3)
})

test('too big says to film a shorter video, not to check the connection', async () => {
  answer = () => new Response('{}', { status: 413 })
  render(<AddVideo drainId="d-1" />)
  await choose()
  await click('Send the pictures')
  expect(screen.getByRole('alert').textContent).toMatch(/shorter video/)
})
