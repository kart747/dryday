import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as practice from './practice.js'
import Root from './Root.jsx'
import { drainsOnRoute } from './ride/guide.js'
import sample from './ride/sample.json'

let spoken
vi.mock('./ride/RideMap.jsx', () => ({ default: ({ drains }) => <output data-testid="map">{drains.map(({ id }) => id).join()}</output> }))
vi.mock('./ride/voice.js', () => ({ createVoice: () => ({ start() {}, stop() {}, say: (message) => spoken.push(message) }) }))

beforeEach(() => {
  spoken = []
  localStorage.clear()
  practice.reset()
  vi.stubEnv('VITE_NO_SERVER', '1')
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]')))
})
afterEach(() => {
  cleanup()
  window.location.hash = ''
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})
const go = async (page) => {
  await act(async () => {
    window.location.hash = page
    window.dispatchEvent(new Event('hashchange'))
  })
}
const click = async (name) => {
  const button = await screen.findByRole('button', { name })
  await act(async () => fireEvent.click(button))
}

test('a judge can report a drain, confirm it, and meet it on the simulated ride, without a server', async () => {
  render(<Root />)
  await go('report')
  expect(await screen.findByText(/every drain here is made up/)).toBeTruthy()
  await click('Send the report') // the place is set and the photo can be left out
  expect(await screen.findByText('Reported. Thank you.')).toBeTruthy()
  expect(screen.queryByText(/WhatsApp/)).toBeNull() // a made-up drain is not for sharing
  const added = practice.list().at(-1)
  expect(added.trust).toBe('reported')

  await go('review')
  const mine = (await screen.findAllByRole('button', { name: 'Confirm: warn riders' })).at(-1)
  await act(async () => fireEvent.click(mine))
  expect(practice.one(added.id).trust).toBe('confirmed')

  await go('ride')
  await click('Play a simulated ride')
  expect(screen.getByTestId('map').textContent).toContain(added.id)
  expect(drainsOnRoute(sample.route, practice.list()).map(({ id }) => id)).toContain(added.id) // so it is spoken
  expect(fetch.mock.calls.filter(([url]) => /\/v1\//.test(url))).toEqual([])
})

test('a ride with real GPS in the copy never uses the made-up drains', async () => {
  window.location.hash = 'ride'
  render(<Root />)
  expect(await screen.findByText('This copy has no shared drain list.')).toBeTruthy()
  expect(screen.getByTestId('map').textContent).toBe('')
  await click('Ride without a route')
  expect(screen.getByTestId('map').textContent).toBe('')
})

test('the drain map of the copy shows the made-up drains and says so', async () => {
  window.location.hash = 'map'
  render(<Root />)
  expect(await screen.findByText(/every drain here is made up/)).toBeTruthy()
  expect(screen.getByTestId('map').textContent).toContain('made-up-1')
  expect(screen.queryByText(/Save these/)).toBeNull()
})

test('saying a drain is gone keeps the warning until the reviewer removes it, and one person counts once', () => {
  practice.seen('made-up-1', 'me', false)
  expect(practice.seen('made-up-1', 'me', false)).toMatchObject({ covered: 1, trust: 'confirmed' })
  expect(practice.reviews().find(({ id }) => id === 'made-up-1').reviewed).toBe(true)
  expect(practice.seen('made-up-1', 'me', true)).toMatchObject({ covered: 0, people: 1 })
  practice.decide('made-up-1', 'removed')
  expect(() => practice.one('made-up-1')).toThrow()
})

test('the photo stays in the tab and is shown to the reviewer', () => {
  const { id } = practice.report({ ...practice.START, person: 'me', photo: new Blob(['x']) })
  expect(practice.reviews().find((item) => item.id === id).photos).toEqual([id])
  expect(practice.photo(`photos/${id}`)).toMatch(/^blob:/)
})

test('the photo check of the copy says that new photos need the server, and shows saved answers', async () => {
  window.location.hash = 'check'
  render(<Root />)
  expect(await screen.findByText(/Checking a new photo needs our server/)).toBeTruthy()
  expect(within(document.body).queryByText(/Take a photo/)).toBeNull()
})
