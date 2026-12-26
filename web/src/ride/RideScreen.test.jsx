import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import RideScreen from './RideScreen.jsx'

// happy-dom can't draw a map. The map is checked in a real browser.
vi.mock('./RideMap.jsx', () => ({ default: ({ drains }) => <div data-testid="map">{drains.length}</div> }))

const START = { lat: 12.93, lon: 77.58 }
const metresNorth = (metres) => START.lat + metres / 111_195
let said, watch, gps, now

function fix(metres, more = {}) {
  now += 1000
  vi.setSystemTime(now)
  act(() => watch({ coords: { latitude: metresNorth(metres), longitude: START.lon, accuracy: 8, speed: 8.33, heading: 0, ...more }, timestamp: now }))
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  now = Date.now()
  localStorage.clear()
  said = []
  vi.stubGlobal('speechSynthesis', { speak: ({ text }) => said.push(text), cancel() {}, getVoices: () => [{}] })
  vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(text) { this.text = text } })
  gps = { failure: null }
  vi.stubGlobal('navigator', {
    geolocation: {
      watchPosition: (found, failed) => {
        watch = found
        gps.fail = failed
        return 1
      },
      getCurrentPosition: vi.fn(),
      clearWatch: vi.fn(),
    },
  })
  gps.shared = [{ id: 'd1', lat: metresNorth(500), lon: START.lon, trust: 'confirmed', side: 'left', heading: 0 }]
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    if (url.endsWith('/v1/drains') && gps.shared) return new Response(JSON.stringify(gps.shared))
    return new Response('{}', { status: 500 })
  }))
})
afterEach(() => {
  cleanup()
  delete document.hidden
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const click = async (name) => fireEvent.click(await screen.findByRole('button', { name }))
async function startRide() {
  render(<RideScreen />)
  await screen.findByText('1')
  await click('Ride without a route')
}

test('a ride warns by voice and on screen, with no tap needed', async () => {
  await startRide()
  expect(said).toEqual(['Drain warnings are on. Not every drain is known.'])
  fix(0)
  expect(screen.getByText(/this does not mean it is safe/i)).toBeTruthy()
  for (let metres = 300; metres <= 420; metres += 10) fix(metres)
  expect(said).toHaveLength(2)
  expect(said[1]).toMatch(/^Open drain in 90 metres, on your left/)
  expect(screen.getByText(/keep away from the left edge/)).toBeTruthy()
})

test('drains that arrive after the start are still warned about', async () => {
  let arrive
  const list = new Response(JSON.stringify(gps.shared))
  fetch.mockImplementation(() => new Promise((resolve) => (arrive = () => resolve(list))))
  render(<RideScreen />)
  await click('Ride without a route')
  expect(screen.getByText(/Loading the drain list/)).toBeTruthy()
  fix(300)
  expect(screen.queryByText(/No known drain ahead/)).toBeNull()
  await act(async () => arrive())
  fix(420)
  expect(said.at(-1)).toMatch(/^Open drain in 80 metres/)
})

test('a slow drain list is said out loud, and so is its arrival', async () => {
  let arrive
  const list = new Response(JSON.stringify(gps.shared))
  fetch.mockImplementation(() => new Promise((resolve) => (arrive = () => resolve(list))))
  render(<RideScreen />)
  await click('Ride without a route')
  expect(said).toHaveLength(1)
  await act(() => vi.advanceTimersByTimeAsync(8100))
  expect(said.at(-1)).toMatch(/still loading/)
  await act(async () => arrive())
  expect(said.at(-1)).toBe('The drain list has loaded.')
})

test('a server restart in the middle of a ride loses no warning', async () => {
  const shared = gps.shared
  await startRide()
  fix(100)
  gps.shared = null
  await act(() => vi.advanceTimersByTimeAsync(5 * 60_000 + 100)) // the next refresh fails
  now = Date.now()
  expect(screen.getByText(/Using the drain list from/)).toBeTruthy()
  fix(420)
  expect(said.at(-1)).toMatch(/^Open drain in 80 metres/)
  gps.shared = [...shared, { ...shared[0], id: 'd2', lat: metresNorth(900) }]
  await act(() => vi.advanceTimersByTimeAsync(20_100))
  now = Date.now()
  fix(820)
  expect(said.at(-1)).toMatch(/^Open drain in 80 metres/)
})

test('a missing drain list is said out loud, and it is tried again', async () => {
  const shared = gps.shared
  gps.shared = null
  render(<RideScreen />)
  await screen.findByText(/shared drain list did not load/)
  await click('Ride without a route')
  expect(said.at(-1)).toMatch(/drain list did not load/)
  fix(100)
  expect(screen.queryByText(/No known drain ahead/)).toBeNull()
  gps.shared = shared
  await act(() => vi.advanceTimersByTimeAsync(21_000))
  expect(said).toContain('The drain list has loaded.')
})

test('without a connection, the last list that loaded is used', async () => {
  await startRide()
  cleanup()
  gps.shared = null
  render(<RideScreen />)
  await screen.findByText(/Using the drain list from/)
  await click('Ride without a route')
  fix(420)
  expect(said.at(-2) + said.at(-1)).toMatch(/Open drain in 80 metres/)
})

test('one spot is not saved twice', async () => {
  await startRide()
  fix(100)
  await click('Hazard here')
  fix(105)
  await click('Hazard here')
  expect(screen.getByText('You already marked this spot.')).toBeTruthy()
  expect(JSON.parse(localStorage.getItem('dryday.spots'))).toHaveLength(1)
})

test('Back during a ride ends it, and says so', async () => {
  await startRide()
  fix(100)
  act(() => window.dispatchEvent(new PopStateEvent('popstate', { state: { step: 'setup' } })))
  expect(said.at(-1)).toBe('Ride ended. Drain warnings are off.')
  expect(screen.getByRole('status').textContent).toMatch(/Ride ended/)
})

test('losing GPS is said, and the screen stops showing old answers', async () => {
  await startRide()
  fix(420)
  expect(screen.getByText(/keep away/)).toBeTruthy()
  now += 20_000
  act(() => vi.advanceTimersByTime(20_000))
  expect(screen.getByRole('alert').textContent).toMatch(/GPS signal lost.*paused/)
  expect(screen.queryByText(/keep away/)).toBeNull()
  expect(said.at(-1)).toMatch(/GPS signal lost/)
  now = Date.now()
  fix(430)
  expect(said.join()).toMatch(/GPS is back/)
})

function hide(hidden) {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
  act(() => document.dispatchEvent(new Event('visibilitychange')))
}

test('a locked phone or another app stops the warnings, and that is said at once', async () => {
  await startRide()
  fix(100)
  hide(true)
  expect(said.at(-1)).toMatch(/^Drain warnings have stopped/)
  act(() => vi.advanceTimersByTime(60_000))
  expect(said).toHaveLength(2) // not also "GPS signal lost"
  now = Date.now()
  hide(false)
  expect(said).toHaveLength(2) // not back on before there is a position
  expect(screen.getByText(/Looking for GPS/)).toBeTruthy()
  expect(screen.getByText(/Warnings were off/)).toBeTruthy()
  fix(420)
  expect(said[2]).toBe('GPS is back. Drain warnings are on.')
  expect(said[3]).toMatch(/^Open drain in 80 metres/)
})

test('without GPS after the phone was locked, that is said too', async () => {
  await startRide()
  fix(100)
  hide(true)
  act(() => vi.advanceTimersByTime(60_000))
  hide(false)
  act(() => vi.advanceTimersByTime(20_000))
  expect(said.at(-1)).toMatch(/GPS signal lost/)
})

test('a phone that still gives positions while hidden keeps warning, and does not say they are back', async () => {
  await startRide()
  fix(100)
  hide(true)
  fix(420)
  expect(said.at(-1)).toMatch(/^Open drain in 80 metres/)
  expect(said.join()).not.toMatch(/GPS is back/)
})

test('without location permission, hiding the screen changes nothing', async () => {
  await startRide()
  act(() => gps.fail({ code: 1 }))
  hide(true)
  hide(false)
  expect(said.at(-1)).toMatch(/No access to your location/)
  expect(screen.getByRole('alert').textContent).toMatch(/no drain warnings/)
})

test('a position too rough to tell streets apart is not used', async () => {
  await startRide()
  fix(420, { accuracy: 400 })
  expect(screen.getByRole('alert').textContent).toMatch(/Looking for GPS/)
  expect(said).toHaveLength(1)
})

test('no location permission says there are no warnings', async () => {
  await startRide()
  act(() => gps.fail({ code: 1 }))
  expect(screen.getByRole('alert').textContent).toMatch(/no drain warnings/)
  expect(said.at(-1)).toMatch(/No access to your location.*no drain warnings/)
  fix(100) // allowed again
  expect(said.at(-1)).toMatch(/GPS is back/)
})

test('"Hazard here" is kept on the phone and warns on the next ride', async () => {
  gps.shared = [{ ...gps.shared[0], lat: 13.5 }]
  await startRide()
  await click('Hazard here')
  expect(screen.getByText(/Not saved/)).toBeTruthy()
  fix(500)
  await click('Hazard here')
  expect(screen.getByText('Saved on this phone.')).toBeTruthy()
  expect(said.at(-1)).toBe('Hazard saved.')
  await click('End ride')
  expect(await screen.findByText('Spots you marked')).toBeTruthy()
  await click('Ride without a route')
  for (let metres = 380; metres <= 420; metres += 10) fix(metres)
  expect(said.at(-1)).toMatch(/^A hazard you marked in 90 metres/)
})

test('a spot is not called saved when the phone did not keep it', async () => {
  await startRide()
  fix(100)
  vi.stubGlobal('localStorage', {
    getItem: () => null,
    setItem() {
      throw new Error('full')
    },
  })
  await click('Hazard here')
  expect(screen.getByText(/Not saved/)).toBeTruthy()
})

test('says so when the shared list does not load', async () => {
  gps.shared = null
  render(<RideScreen />)
  expect(await screen.findByText(/shared drain list did not load/)).toBeTruthy()
})

test('says so when the device has no voice', async () => {
  speechSynthesis.getVoices = () => []
  await startRide()
  act(() => vi.advanceTimersByTime(2100))
  expect(screen.getByText(/no voice/)).toBeTruthy()
})

test('Kannada is chosen with an example, marked as not checked, kept, and used for the warnings', async () => {
  speechSynthesis.getVoices = () => [{ lang: 'en-IN' }, { lang: 'kn-IN' }]
  render(<RideScreen />)
  expect(screen.getByRole('button', { name: 'English' }).getAttribute('aria-pressed')).toBe('true')
  expect(screen.queryByText(/Not checked yet/)).toBeNull()
  await click(/Kannada/)
  expect(said.at(-1)).toMatch(/ತೆರೆದ ಚರಂಡಿ, 80 ಮೀಟರ್/)
  expect(screen.getByText(/Not checked yet/)).toBeTruthy()
  expect(screen.queryByText(/has no Kannada voice/)).toBeNull()
  cleanup()
  await startRide() // opened again
  for (let metres = 300; metres <= 420; metres += 10) fix(metres)
  expect(said.at(-1)).toMatch(/^ತೆರೆದ ಚರಂಡಿ, 90 ಮೀಟರ್ ಮುಂದೆ, ನಿಮ್ಮ ಎಡಭಾಗದಲ್ಲಿ/)
  expect(screen.getByText(/keep away from the left edge/)).toBeTruthy()
})

test('a phone without a Hindi voice says so before and during the ride, and warns in English', async () => {
  speechSynthesis.getVoices = () => [{ lang: 'en-IN' }]
  render(<RideScreen />)
  await screen.findByText('1')
  await click(/Hindi/)
  expect(screen.getByText(/has no Hindi voice, so you will hear English/)).toBeTruthy()
  await click('Ride without a route')
  expect(said.at(-1)).toMatch(/no working Hindi voice/)
  expect(screen.getByText(/No working Hindi voice/)).toBeTruthy()
  fix(420)
  expect(said.at(-1)).toMatch(/^Open drain in 80 metres/)
})

test('a language this version does not know becomes English', async () => {
  localStorage.setItem('dryday.language', '"xx"')
  await startRide()
  expect(said).toEqual(['Drain warnings are on. Not every drain is known.'])
})

test('a slow search changes nothing once a place is chosen, or a newer search was made', async () => {
  localStorage.setItem('dryday.home', JSON.stringify({ lat: 12.94, lon: 77.58 }))
  const answers = []
  fetch.mockImplementation((url) => (url.includes('nominatim') ? new Promise((resolve) => answers.push(resolve)) : Promise.resolve(new Response('[]'))))
  const found = (name) => new Response(JSON.stringify(name ? [{ lat: '12.95', lon: '77.6', display_name: name }] : []))
  const search = (text) => {
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: text } })
    fireEvent.submit(screen.getByRole('search'))
  }
  render(<RideScreen />)
  search('old')
  search('new')
  await act(async () => answers[1](found('New place')))
  await act(async () => answers[0](found('Old place')))
  expect(screen.queryByText('Old place')).toBeNull()
  expect(screen.getByText('New place')).toBeTruthy()

  search('nowhere')
  await click('Home')
  await act(async () => answers[2](found(null)))
  expect(screen.getByText('Finding the way')).toBeTruthy()
  expect(screen.queryByText(/Nothing found/)).toBeNull()
})
