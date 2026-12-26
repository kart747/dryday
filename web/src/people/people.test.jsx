import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { checkPhoto } from '../photoCheck.js'
import DrainMap from './DrainMap.jsx'
import ReportScreen from './ReportScreen.jsx'
import ReviewScreen from './ReviewScreen.jsx'

let drag // what a person does with the map, which happy-dom can't draw
vi.mock('../ride/RideMap.jsx', () => ({
  default: ({ onCentre }) => {
    drag = onCentre
    return null
  },
}))
vi.mock('../photoCheck.js', () => ({ checkPhoto: vi.fn() }))

const HERE = { lat: 12.93, lon: 77.58 }
const drain = { id: 'd-1', ...HERE, side: null, heading: null, trust: 'reported', people: 1, covered: 0, last_seen: '2026-12-25T10:00:00+00:00' }
let server, calls
const json = (body, status = 200) => new Response(JSON.stringify(body), { status })

beforeEach(() => {
  localStorage.clear()
  checkPhoto.mockReset().mockResolvedValue('ok')
  calls = []
  server = { list: () => json([]), post: () => json(drain), review: () => json([]) }
  vi.stubGlobal('fetch', vi.fn(async (url, options = {}) => {
    calls.push({ url, ...options })
    if (url.includes('/v1/review')) return server.review(url, options)
    return options.method === 'POST' ? server.post(url, options) : server.list()
  }))
  vi.stubGlobal('navigator', {
    geolocation: { getCurrentPosition: (found) => found({ coords: { latitude: HERE.lat, longitude: HERE.lon, accuracy: 12 }, timestamp: 1 }) },
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const click = async (name) => fireEvent.click(await screen.findByRole('button', { name }))
const addPhoto = async () => {
  await act(async () => fireEvent.change(screen.getByLabelText(/^Take/), { target: { files: [new File(['x'], 'a.jpg')] } }))
}
const posts = () => calls.filter(({ method }) => method === 'POST')

test('a report sends the photo, the place under the cross and a random phone name', async () => {
  render(<ReportScreen />)
  await click('Send the report')
  expect(posts()).toHaveLength(0) // nothing without a photo
  await addPhoto()
  act(() => drag({ lat: 12.9301, lon: 77.5802 }))
  await click('Send the report')
  expect(await screen.findByText('Reported. Thank you.')).toBeTruthy()
  const { body } = posts()[0]
  expect([body.get('lat'), body.get('lon')]).toEqual(['12.9301', '77.5802'])
  expect(body.get('photo').name).toBe('a.jpg')
  expect(body.get('person')).toMatch(/^[0-9a-f]{32}$/)
  expect(body.has('side')).toBe(false)
  expect(screen.getByText(/once a reviewer confirms it/)).toBeTruthy()
  expect(screen.getByRole('link', { name: /WhatsApp/ }).href).toContain(encodeURIComponent('#map/d-1'))
})

test('a photo can come from the camera or from the phone', async () => {
  render(<ReportScreen />)
  expect(screen.getByLabelText('Take a photo').getAttribute('capture')).toBe('environment')
  const files = screen.getByLabelText('Choose photo')
  expect(files.hasAttribute('capture')).toBe(false)
  await act(async () => fireEvent.change(files, { target: { files: [new File(['x'], 'old.jpg')] } }))
  await click('Send the report')
  await screen.findByText('Reported. Thank you.')
  expect(posts()[0].body.get('photo').name).toBe('old.jpg')
})

test('GPS that is far too rough does not place the report', async () => {
  navigator.geolocation.getCurrentPosition = (found) => found({ coords: { latitude: 12.9, longitude: 77.5, accuracy: 1800 }, timestamp: 1 })
  render(<ReportScreen />)
  await addPhoto()
  expect(await screen.findByText(/GPS is too rough here, about 1800 m/)).toBeTruthy()
  await click('Send the report')
  expect(posts()).toHaveLength(0)
})

test('a late GPS answer does not move a place that was set by hand', async () => {
  let answer
  navigator.geolocation.getCurrentPosition = (found) => (answer = found)
  render(<ReportScreen />)
  await addPhoto()
  act(() => drag({ lat: 12.95, lon: 77.6 }))
  await act(async () => answer({ coords: { latitude: 12.9, longitude: 77.5, accuracy: 8 }, timestamp: 1 }))
  await click('Send the report')
  await screen.findByText('Reported. Thank you.')
  expect(posts()[0].body.get('lat')).toBe('12.95')
})

test('an accidental Back does not lose the report', async () => {
  const first = render(<ReportScreen />)
  await addPhoto()
  act(() => drag({ lat: 12.95, lon: 77.6 }))
  first.unmount()
  const second = render(<ReportScreen />)
  expect(screen.getByAltText('Your photo of the drain')).toBeTruthy()
  await click('Send the report')
  await screen.findByText('Reported. Thank you.')
  expect(posts()[0].body.get('lat')).toBe('12.95')
  second.unmount()
  render(<ReportScreen />)
  expect(screen.queryByAltText('Your photo of the drain')).toBeNull()
})

test('without GPS, a place must be set by hand first', async () => {
  navigator.geolocation.getCurrentPosition = (_, failed) => failed({ code: 1 })
  render(<ReportScreen />)
  await addPhoto()
  expect(await screen.findByText('Set the place on the map.')).toBeTruthy()
  await click('Send the report')
  expect(posts()).toHaveLength(0)
  act(() => drag(HERE))
  await click('Send the report')
  expect(await screen.findByText('Reported. Thank you.')).toBeTruthy()
})

test('a drain that is already there is not reported twice without asking', async () => {
  server.list = () => json([drain])
  render(<ReportScreen />)
  await addPhoto()
  expect(await screen.findByText('Say if it is the same drain.')).toBeTruthy()
  await click('Send the report')
  expect(posts()).toHaveLength(0)
  await click('Yes, the same')
  await click('Send the report')
  await waitFor(() => expect(posts()).toHaveLength(1))
  expect(posts()[0].body.get('same_as')).toBe('d-1')
})

test('a report that did not arrive is not called sent, and can be sent again', async () => {
  server.post = () => json({}, 500)
  render(<ReportScreen />)
  await addPhoto()
  await click('Send the report')
  expect(await screen.findByText('Not sent.')).toBeTruthy()
  server.post = () => json(drain)
  await click('Send the report')
  expect(await screen.findByText('Reported. Thank you.')).toBeTruthy()
})

test('too many reports from one network: it says what to do, and keeps the report', async () => {
  server.post = () => json({}, 429)
  render(<ReportScreen />)
  await addPhoto()
  await click('Send the report')
  expect((await screen.findByText('Not sent yet.')).parentElement.textContent).toMatch(/nothing on it is lost.*an hour/)
  expect(screen.getByAltText('Your photo of the drain')).toBeTruthy()
  server.post = () => json(drain)
  await click('Send the report')
  expect(await screen.findByText('Reported. Thank you.')).toBeTruthy()
})

test('too many answers from one network are not called sent on the map', async () => {
  server.list = () => json([drain])
  server.post = () => json({}, 429)
  render(<DrainMap drainId="d-1" />)
  await click('Still there')
  expect(await screen.findByText(/Not sent. Too many answers/)).toBeTruthy()
  expect(screen.queryByText(/Noted as still open/)).toBeNull()
})

test('a spot marked on a ride can be reported without a photo, and then leaves the phone', async () => {
  localStorage.setItem('dryday.spots', JSON.stringify([{ id: 'own-1', ...HERE, accuracy: 9, trust: 'own' }]))
  render(<ReportScreen spotId="own-1" />)
  await click('Send the report')
  expect(await screen.findByText('Reported. Thank you.')).toBeTruthy()
  expect(localStorage.getItem('dryday.spots')).toBe('[]')
})

test('the side is left out without a compass', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  render(<ReportScreen />)
  await click('On my left')
  await act(() => vi.advanceTimersByTimeAsync(2100))
  expect(screen.getByText(/no compass/)).toBeTruthy()
  vi.useRealTimers()
})

test('"Covered now" says the warning stays until it is checked', async () => {
  server.list = () => json([drain])
  server.post = () => json({ ...drain, covered: 1 })
  render(<DrainMap drainId="d-1" />)
  await click('Covered now')
  expect(await screen.findByText(/warning stays until a reviewer/)).toBeTruthy()
  expect(screen.getByText(/Expect it to be there/)).toBeTruthy()
  expect(JSON.parse(posts()[0].body).open).toBe(false)
})

test('a list that did not load is not shown as "no drains"', async () => {
  server.list = () => json({}, 500)
  render(<DrainMap />)
  expect(await screen.findByText(/There may be drains here/)).toBeTruthy()
  expect(screen.queryByText(/Nobody has reported/)).toBeNull()
})

test('a shared drain that is gone says so', async () => {
  render(<DrainMap drainId="d-9" />)
  expect(await screen.findByText(/no longer on the map/)).toBeTruthy()
})

test('the reviewer needs the key, then decides', async () => {
  const item = { ...drain, reviewed: false, photos: [] }
  server.review = (url, { headers, method }) => {
    if (headers['X-Review-Key'] !== 'right') return json({}, 403)
    return method === 'POST' ? json({ ok: true }) : json([item])
  }
  render(<ReviewScreen />)
  const key = (value) => fireEvent.change(screen.getByLabelText('Review key'), { target: { value } })
  key('wrong')
  await click('Open the reports')
  expect(await screen.findByText(/key is wrong/)).toBeTruthy()
  key('right')
  await click('Open the reports')
  await click('Confirm: warn riders')
  expect(await screen.findByText('Nothing to review.')).toBeTruthy()
  expect(JSON.parse(posts().at(-1).body)).toEqual({ decision: 'confirmed' })
})

test('a deep pothole is sent as one, and a drain close by is not offered as the same one', async () => {
  server.list = () => json([drain])
  render(<ReportScreen />)
  expect(await screen.findByText(/An open drain was already reported/)).toBeTruthy()
  await click('Deep pothole')
  expect(screen.queryByText(/already reported/)).toBeNull()
  await addPhoto()
  await click('Send the report')
  await screen.findByText('Reported. Thank you.')
  expect(posts()[0].body.get('kind')).toBe('pothole')
})

test('the map says what it is, and a pothole can be filled', async () => {
  server.list = () => json([{ ...drain, kind: 'pothole', trust: 'confirmed' }])
  render(<DrainMap drainId="d-1" />)
  expect((await screen.findAllByText('Confirmed deep pothole')).length).toBeGreaterThan(0)
  expect(screen.getByRole('button', { name: 'Filled now' })).toBeTruthy()
})

test('a live wire says to stay away and who to call first, and an underpass has no side', async () => {
  render(<ReportScreen />)
  await click('Live wire or open electric box')
  expect(screen.getByText(/Call your electricity company before/)).toBeTruthy()
  expect(screen.getByText('Which side of the road?')).toBeTruthy()
  expect(screen.queryByText('Add a photo first.')).toBeNull() // nobody should go near it for a photo
  await click('Underpass that floods')
  expect(screen.getByText('Add a photo first.')).toBeTruthy()
  expect(screen.queryByText('Which side of the road?')).toBeNull()
  expect(screen.queryByText(/electricity company/)).toBeNull()
})

test('a live wire report without a photo is not lost by an accidental Back', async () => {
  const { unmount } = render(<ReportScreen />)
  await click('Live wire or open electric box')
  unmount()
  render(<ReportScreen />)
  expect(screen.getByRole('button', { name: 'Live wire or open electric box' }).getAttribute('aria-pressed')).toBe('true')
})

test('a kept report without a photo takes the place again, but keeps one set by hand', async () => {
  const sentFrom = async () => {
    await waitFor(() => expect(screen.queryByText('Set the place on the map.')).toBeNull()) // GPS answers a bit later
    await click('Send the report')
    await screen.findByText('Reported. Thank you.')
    const { body } = posts().at(-1)
    cleanup()
    return [body.get('lat'), body.get('lon')]
  }
  const first = render(<ReportScreen />)
  await click('Live wire or open electric box')
  first.unmount()
  navigator.geolocation.getCurrentPosition = (found) => found({ coords: { latitude: 12.95, longitude: 77.6, accuracy: 12 }, timestamp: 2 })
  const second = render(<ReportScreen />)
  await act(async () => {})
  second.unmount()
  render(<ReportScreen />)
  expect(await sentFrom()).toEqual(['12.95', '77.6'])

  const third = render(<ReportScreen />)
  await click('Live wire or open electric box')
  act(() => drag({ lat: 12.9301, lon: 77.5802 }))
  third.unmount()
  render(<ReportScreen />)
  expect(await sentFrom()).toEqual(['12.9301', '77.5802'])
})
