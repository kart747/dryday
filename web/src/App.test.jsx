import { StrictMode } from 'react'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App.jsx'
import Home from './Home.jsx'
import { checkPhoto } from './photoCheck.js'

// happy-dom has no real canvas, so the photo check is faked here and tested on its own.
vi.mock('./photoCheck.js', () => ({ checkPhoto: vi.fn() }))

const REFUSED = "Can't locate this street. Don't walk through the water."
const DRAIN = "Open drain here. Don't step here."
const lane = { id: 'lane01', version: 1, captured_on: '2026-12-25', lat: 12.97, lon: 77.59 }
const market = { id: 'market02', version: 1, captured_on: '2026-12-26', lat: null, lon: null }
const corners = [[610, 1180], [760, 1176], [802, 1310]]
const located = {
  status: 'located',
  result_id: 'r_8f2a',
  map: lane,
  message: DRAIN,
  hazards: [{ id: 'drain-03', outline_px: corners, danger_zone_px: corners, direction: 'About 3 m ahead' }],
}
const NO_DRAIN = 'No mapped drain in this view. This does not mean it is safe.'
const photo = (name = 'IMG_1.jpg') => new File([name], name, { type: 'image/jpeg' })

let server // what each route answers. A function may also return a promise.
const json = (body, status = 200) => new Response(JSON.stringify(body), { status })

function gps(callback) {
  vi.stubGlobal('navigator', { geolocation: { getCurrentPosition: callback } })
}

beforeEach(() => {
  checkPhoto.mockReset().mockResolvedValue('ok')
  server = {
    maps: () => json([lane, market]),
    near: () => json(lane),
    localize: () => json(located),
    feedback: () => json({ ok: true }),
    samples: () => json({}, 404),
    samplePhoto: () => new Response('photo'),
  }
  vi.stubGlobal('fetch', vi.fn(async (url, request) => {
    if (url.endsWith('samples.json')) return server.samples()
    if (url.startsWith('samples/')) return server.samplePhoto()
    if (url.includes('/maps/near')) return server.near()
    if (url.endsWith('/maps')) return server.maps()
    if (url.endsWith('/feedback')) return server.feedback(request)
    return server.localize(request)
  }))
  gps((_, fail) => fail({ code: 1 }))
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const button = (name) => screen.findByRole('button', { name })
const click = async (name) => fireEvent.click(await button(name))
const uploads = () => fetch.mock.calls.filter(([url]) => url.endsWith('/localize'))

async function openStreets() {
  render(<App />)
}

async function openGuide() {
  await openStreets()
  await click(/lane01/)
}

async function takePhoto(file = photo()) {
  fireEvent.change(await screen.findByLabelText(/take the photo/i), { target: { files: [file] } })
}

test('home tells the user to stay on dry ground', () => {
  render(<Home />)
  expect(screen.getByRole('heading', { name: 'DryDay' })).toBeTruthy()
  expect(screen.getByText(/stay on dry ground/i)).toBeTruthy()
})

test('home has a way in for riders, reporters and neighbours', () => {
  render(<Home />)
  const links = new Set(screen.getAllByRole('link').map((link) => link.getAttribute('href')))
  expect([...links]).toEqual(['#ride', '#report', '#map', '#check', '#demo', '#saved'])
})

test('suggests the street from GPS and still lets the person pick another', async () => {
  gps((found) => found({ coords: { latitude: 12.97, longitude: 77.59, accuracy: 20 } }))
  await openStreets()
  expect(await button(/lane01.*you seem to be here/i)).toBeTruthy()
  expect(await button(/market02/)).toBeTruthy()
  expect(screen.getAllByRole('button', { name: /lane01/ })).toHaveLength(1)
})

test('a late GPS answer never moves the streets under a finger', async () => {
  let found
  gps((callback) => (found = callback))
  server.maps = () => json([market, lane])
  await openStreets()
  await button(/market02/)
  const order = () => screen.getAllByRole('button').map((b) => b.textContent.match(/lane01|market02/)?.[0])
  const before = order()
  found({ coords: { latitude: 12.97, longitude: 77.59, accuracy: 20 } })
  expect(await button(/lane01.*you seem to be here/i)).toBeTruthy()
  expect(order()).toEqual(before)
})

test.each([
  ['GPS is refused', () => {}],
  ['the browser has no GPS', () => vi.stubGlobal('navigator', {})],
  ['no mapped street is near', () => {
    gps((found) => found({ coords: { latitude: 13.08, longitude: 80.27, accuracy: 20 } }))
  }],
  ['GPS is only roughly right', () => {
    gps((found) => found({ coords: { latitude: 12.97, longitude: 77.59, accuracy: 2000 } }))
  }],
  ['the suggestion fails', () => {
    gps((found) => found({ coords: { latitude: 12.97, longitude: 77.59, accuracy: 20 } }))
    server.near = () => json({}, 500)
  }],
])('lists the streets without a suggestion when %s', async (_, arrange) => {
  arrange()
  await openStreets()
  expect(await button(/lane01/)).toBeTruthy()
  await new Promise((done) => setTimeout(done))
  expect(screen.queryByText(/you seem to be here/i)).toBeNull()
})

test('a street that is not listed stops at the refusal', async () => {
  await openStreets()
  await click('My street is not listed')
  expect(screen.getByRole('alert').textContent).toContain(REFUSED)
  expect(screen.queryByLabelText(/take the photo/i)).toBeNull()
})

test.each([
  ['cannot be loaded', () => json({}, 500)],
  ['is empty', () => json([])],
])('refuses when the street list %s, and can try again', async (_, answer) => {
  server.maps = answer
  await openStreets()
  expect((await screen.findByRole('alert')).textContent).toContain(REFUSED)
  server.maps = () => json([lane])
  await click('Try again')
  expect(await button(/lane01/)).toBeTruthy()
})

test('the guide says where to stand and where to point', async () => {
  await openGuide()
  expect(await screen.findByText(/stay on dry ground/i)).toBeTruthy()
  expect(screen.getByText(/point along the lane/i)).toBeTruthy()
  expect(screen.getByRole('heading', { name: /lane01/ })).toBeTruthy()
  expect(screen.getByText(/include buildings and signs/i)).toBeTruthy()
  // The phone's own camera app takes full-size photos, and some keep the focal length in the file.
  expect(screen.getByLabelText(/take the photo/i).getAttribute('capture')).toBe('environment')
})

test('uploads the original file for the chosen street and shows the message', async () => {
  let sent
  server.localize = ({ body }) => {
    sent = body
    return json(located)
  }
  await openGuide()
  await takePhoto(photo('IMG_7.jpg'))
  expect((await screen.findByRole('alert')).textContent).toContain(DRAIN)
  expect(sent.get('map_id')).toBe('lane01')
  expect(await sent.get('photo').text()).toBe('IMG_7.jpg')
})

test('says it is working while the server looks', async () => {
  server.localize = () => new Promise(() => {})
  await openGuide()
  await takePhoto()
  expect(await screen.findByText(/finding your position/i)).toBeTruthy()
})

test.each([
  ['blurred', /blurred/i],
  ['dark', /too dark/i],
  ['unreadable', /can't read this photo/i],
  ['heic', /HEIC.*JPEG/],
])('a %s photo is not uploaded, and can be taken again', async (verdict, text) => {
  checkPhoto.mockResolvedValueOnce(verdict)
  await openGuide()
  await takePhoto()
  const warning = await screen.findByRole('alert')
  expect(warning.textContent).toMatch(text)
  expect(warning.textContent).toMatch(/stay where you are/i)
  expect(warning.textContent).toMatch(/don't walk through the water/i)
  expect(uploads()).toHaveLength(0)
  await takePhoto()
  expect(await screen.findByText(DRAIN)).toBeTruthy()
})

test.each([
  ['the server fails', () => json({}, 500)],
  ['the network is down', () => Promise.reject(new TypeError('Failed to fetch'))],
])('shows the refusal when %s', async (_, answer) => {
  server.localize = answer
  await openGuide()
  await takePhoto()
  expect((await screen.findByRole('alert')).textContent).toContain(REFUSED)
})

test('another view goes back to the guide for the same street', async () => {
  await openGuide()
  await takePhoto()
  await click('Check another view')
  expect(screen.queryByText(DRAIN)).toBeNull()
  await takePhoto(photo('IMG_2.jpg'))
  expect(await screen.findByText(DRAIN)).toBeTruthy()
  expect(uploads().map(([, request]) => request.body.get('map_id'))).toEqual(['lane01', 'lane01'])
})

test("the phone's Back button goes back one screen at a time", async () => {
  await openGuide()
  await takePhoto()
  expect(await screen.findByText(DRAIN)).toBeTruthy()
  window.history.back()
  expect(await screen.findByLabelText(/take the photo/i)).toBeTruthy()
  expect(screen.queryByText(DRAIN)).toBeNull()
  window.history.back()
  expect(await button(/lane01/)).toBeTruthy()
})

test('Forward to a screen that has no street any more shows the streets', async () => {
  render(<App />)
  await button(/lane01/)
  act(() => window.dispatchEvent(new PopStateEvent('popstate', { state: { step: 'guide' } })))
  expect(await button(/lane01/)).toBeTruthy()
})

test('Back while it is working stops that photo', async () => {
  let finish
  server.localize = () => new Promise((resolve) => (finish = resolve))
  await openGuide()
  await takePhoto()
  await waitFor(() => expect(finish).toBeTruthy())
  window.history.back()
  expect(await screen.findByLabelText(/take the photo/i)).toBeTruthy()
  finish(json(located))
  await new Promise((done) => setTimeout(done, 20))
  expect(screen.queryByText(DRAIN)).toBeNull()
})

test('the answer to a cancelled photo is never shown for the next one', async () => {
  const answers = []
  server.localize = () => new Promise((resolve) => answers.push(resolve))
  await openGuide()
  await takePhoto(photo('old.jpg'))
  await screen.findByText(/finding your position/i)
  await waitFor(() => expect(answers).toHaveLength(1))
  await click('Cancel')
  await takePhoto(photo('new.jpg'))
  await waitFor(() => expect(answers).toHaveLength(2))
  answers[0](json({ ...located, hazards: [], message: NO_DRAIN }))
  await new Promise((done) => setTimeout(done, 20))
  expect(screen.queryByText(NO_DRAIN)).toBeNull()
  answers[1](json(located))
  expect(await screen.findByText(DRAIN)).toBeTruthy()
})

test('a photo cancelled during the check is not uploaded', async () => {
  let finish
  checkPhoto.mockReturnValueOnce(new Promise((resolve) => (finish = resolve)))
  await openGuide()
  await takePhoto()
  await click('Cancel')
  finish('ok')
  await new Promise((done) => setTimeout(done, 20))
  expect(uploads()).toHaveLength(0)
  expect(screen.getByLabelText(/take the photo/i)).toBeTruthy()
})

test('the result shows the photo that was sent, and lets go of it afterwards', async () => {
  const live = new Map()
  vi.spyOn(URL, 'createObjectURL').mockImplementation((file) => {
    const url = `blob:${file.name}-${live.size}`
    live.set(url, file)
    return url
  })
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation((url) => live.delete(url))
  render(<StrictMode><App /></StrictMode>)
  await click(/lane01/)
  await takePhoto(photo('IMG_9.jpg'))
  const image = await screen.findByRole('img')
  expect(live.get(image.getAttribute('src'))?.name).toBe('IMG_9.jpg')
  await click('Check another view')
  expect(live.size).toBe(0)
  vi.restoreAllMocks()
})

test('one tap reports a wrong marker, and the warning stays', async () => {
  let sent
  server.feedback = ({ body }) => {
    sent = JSON.parse(body)
    return json({ ok: true })
  }
  await openGuide()
  await takePhoto()
  await click('Marker looks wrong')
  expect(await screen.findByText("Reported. Still don't step there.")).toBeTruthy()
  expect(sent.result_id).toBe('r_8f2a')
  expect(screen.getByRole('alert').textContent).toContain(DRAIN)
  expect(screen.queryByRole('button', { name: 'Marker looks wrong' })).toBeNull()
})

test('a report that could not be sent can be tried again', async () => {
  server.feedback = () => json({}, 500)
  await openGuide()
  await takePhoto()
  await click('Marker looks wrong')
  expect(await screen.findByText(/could not send/i)).toBeTruthy()
  server.feedback = () => json({ ok: true })
  await click('Marker looks wrong')
  expect(await screen.findByText(/reported/i)).toBeTruthy()
})

test.each([
  ['no drain is drawn', { ...located, hazards: [], message: NO_DRAIN }],
  ['the photo was refused', { ...located, status: 'refused' }],
  ['the answer has no id', { ...located, result_id: undefined }],
])('there is no marker to report when %s', async (_, result) => {
  server.localize = () => json(result)
  await openGuide()
  await takePhoto()
  await screen.findByRole('alert')
  expect(screen.queryByRole('button', { name: 'Marker looks wrong' })).toBeNull()
})

// Without this the focus is lost with the old screen, and a screen reader starts nowhere.
const focused = () => document.activeElement.textContent

test.each([
  ['a drain', located, DRAIN],
  ['a refusal', { status: 'refused', message: REFUSED }, REFUSED],
])('the focus moves to the message of %s, at the top of the page', async (_, result, message) => {
  server.localize = () => json(result)
  render(<StrictMode><App /></StrictMode>)
  await click(/lane01/)
  await takePhoto()
  await screen.findByText(message)
  window.scrollTo(0, 500)
  await click('Check another view')
  expect(window.scrollY).toBe(0)
  window.scrollTo(0, 500)
  await takePhoto()
  await screen.findByText(message)
  expect(focused()).toBe(message)
  expect(window.scrollY).toBe(0)
})

test('the focus moves to the top of every other screen', async () => {
  server.maps = () => json([])
  await openStreets()
  await screen.findByRole('alert')
  expect(focused()).toBe(REFUSED)
  server.maps = () => json([lane])
  await click('Try again')
  expect(focused()).toBe('Loading the mapped streets')
  await button(/lane01/)
  expect(focused()).toBe('Which street are you on?')
  await click('My street is not listed')
  expect(focused()).toBe(REFUSED)
  await click('Back to the streets')
  await click(/lane01/)
  expect(focused()).toBe('Take one photo of lane01')
  server.localize = () => new Promise(() => {})
  await takePhoto()
  await screen.findByText(/finding your position/i)
  expect(focused()).toBe('Finding your position')
})

test('the focus moves to what was wrong with the photo', async () => {
  checkPhoto.mockResolvedValueOnce('dark')
  await openGuide()
  await takePhoto()
  await screen.findByRole('alert')
  expect(focused()).toMatch(/^This photo is too dark/)
})

const sample = { photo: 'a.jpg', map_id: 'lane01', title: 'Painted water. Made-up drains.', credit: { text: 'Photo: Someone.', links: [{ text: 'Source', url: 'https://example.org' }] } }

test('a sample goes to the real check, and is always called a simulation', async () => {
  server.samples = () => json([sample])
  render(<App />)
  await click('Try a sample flood photo')
  expect(screen.getByText('A simulation.')).toBeTruthy()
  await click(/Painted water/)
  expect(await screen.findByText(DRAIN)).toBeTruthy()
  const [, { body }] = uploads()[0]
  expect([body.get('map_id'), body.get('photo').name]).toEqual(['lane01', 'a.jpg'])
  expect(screen.getByText('Simulation.').parentElement.textContent).toContain(sample.title)
  expect(screen.getByRole('link', { name: 'Source' }).getAttribute('href')).toBe('https://example.org')
  await click('Try another sample')
  expect(await button(/Painted water/)).toBeTruthy()
  // A real photo afterwards must not be called a simulation.
  fireEvent.click(screen.getByRole('link', { name: 'Back' }))
  await click(/lane01/)
  await takePhoto()
  await screen.findByText(DRAIN)
  expect(screen.queryByText('Simulation.')).toBeNull()
})

test('a sample that does not load says so and shows no answer', async () => {
  server.samples = () => json([sample])
  server.samplePhoto = () => json({}, 404)
  render(<App />)
  await click('Try a sample flood photo')
  await click(/Painted water/)
  expect(await screen.findByText('The sample did not load.')).toBeTruthy()
  expect(uploads()).toHaveLength(0)
})

test('there is no sample button without samples for a street on this server', async () => {
  server.samples = () => json([{ ...sample, map_id: 'elsewhere' }])
  render(<App />)
  await button(/lane01/)
  await act(async () => {})
  expect(screen.queryByRole('button', { name: /sample/i })).toBeNull()
})

test('opening the app leaves the focus alone', () => {
  render(<Home />)
  expect(document.activeElement).toBe(document.body)
})

test('the focus stays with the report, and two taps send it once', async () => {
  const answers = []
  server.feedback = () => new Promise((resolve) => answers.push(resolve))
  await openGuide()
  await takePhoto()
  const report = await button('Marker looks wrong')
  report.focus()
  fireEvent.click(report)
  fireEvent.click(report)
  expect(answers).toHaveLength(1)
  expect(report.disabled).toBe(false) // a disabled button drops the focus
  answers[0](json({}, 500))
  await screen.findByText(/could not send/i)
  expect(document.activeElement).toBe(report)
  fireEvent.click(report)
  await waitFor(() => expect(answers).toHaveLength(2))
  answers[1](json({ ok: true }))
  await screen.findByText(/reported/i)
  expect(focused()).toBe("Reported. Still don't step there.")
})
