import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { MESSAGES, REFUSED_MESSAGE } from './api.js'
import Root from './Root.jsx'

const px = [[610, 1180], [760, 1176], [802, 1310]]
const map = { id: 'lane01', version: 1, captured_on: '2026-12-25' }
const drain = { id: 'drain-03', outline_px: px, danger_zone_px: px, direction: 'About 3 m ahead' }
const saved = [
  {
    photo: 'tarp.jpg', width: 3000, height: 4000, caption: 'Tarp over the drain',
    result: { status: 'located', result_id: 'r_1', map, message: MESSAGES.drain, hazards: [drain] },
  },
  {
    photo: 'other.jpg', width: 3000, height: 4000, caption: 'A street that is not mapped',
    result: { status: 'refused', reason: 'too_few_inliers', message: REFUSED_MESSAGE },
  },
]
const reply = (body, status = 200) => new Response(JSON.stringify(body), { status })

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => reply(saved)))
  window.location.hash = '#saved'
})
afterEach(() => {
  cleanup()
  window.location.hash = ''
  vi.unstubAllGlobals()
})

test('shows every saved photo with its answer, refusals too', async () => {
  render(<Root />)
  expect(await screen.findByRole('heading', { name: 'Tarp over the drain' })).toBeTruthy()
  expect(screen.getByText(MESSAGES.drain)).toBeTruthy()
  expect(screen.getByText(REFUSED_MESSAGE)).toBeTruthy()
  expect(screen.getAllByRole('img').map((i) => i.getAttribute('src'))).toEqual(['saved/tarp.jpg', 'saved/other.jpg'])
})

test('says the results are saved, and needs no server', async () => {
  render(<Root />)
  await screen.findByRole('heading', { name: 'Tarp over the drain' })
  expect(screen.getByText(/not a live check/i)).toBeTruthy()
  expect(fetch.mock.calls.map(([url]) => url)).toEqual(['saved/results.json'])
  expect(screen.queryByRole('button', { name: 'Marker looks wrong' })).toBeNull()
})

test('says so when nothing is saved yet', async () => {
  fetch.mockResolvedValue(reply([]))
  render(<Root />)
  expect(await screen.findByText(/no saved results yet/i)).toBeTruthy()
})

test('says so when the results did not load', async () => {
  fetch.mockResolvedValue(reply('missing', 404))
  render(<Root />)
  expect(await screen.findByText(/did not load/i)).toBeTruthy()
  expect(screen.queryByText(/no saved results yet/i)).toBeNull()
})

test('home links to the saved results and back', async () => {
  window.location.hash = ''
  render(<Root />)
  expect(screen.getByRole('link', { name: /saved results/i }).getAttribute('href')).toBe('#saved')
  await act(async () => {
    window.location.hash = '#saved'
    window.dispatchEvent(new Event('hashchange'))
  })
  expect(await screen.findByText(/not a live check/i)).toBeTruthy()
  expect(screen.getByRole('link', { name: /check a street/i }).getAttribute('href')).toBe('#check')
})

test('shows the credit with its links next to a photo that needs one', async () => {
  const credit = {
    text: 'Photo: ETH3D, changed by us.',
    links: [{ text: 'CC BY-NC-SA 4.0', url: 'https://creativecommons.org/licenses/by-nc-sa/4.0/' }],
  }
  fetch.mockResolvedValue(reply([{ ...saved[0], credit }, saved[1]]))
  render(<Root />)
  const section = (await screen.findByRole('heading', { name: 'Tarp over the drain' })).closest('section')
  expect(within(section).getByText(/ETH3D, changed by us/)).toBeTruthy()
  const link = within(section).getByRole('link', { name: 'CC BY-NC-SA 4.0' })
  expect(link.getAttribute('href')).toBe('https://creativecommons.org/licenses/by-nc-sa/4.0/')
  expect(document.querySelectorAll('.credit')).toHaveLength(1)
})

test('takes the water away under the same marker, where there is a dry picture', async () => {
  fetch.mockResolvedValue(reply([{ ...saved[0], dry: 'dry.jpg' }, saved[1]]))
  const { container } = render(<Root />)
  const button = await screen.findByRole('button', { name: 'Take the water away' }) // only one of the two has it
  fireEvent.load(container.querySelector('img'))
  const marker = container.querySelector('.outline').getAttribute('points')
  fireEvent.click(button)
  expect(container.querySelector('img').getAttribute('src')).toBe('saved/dry.jpg')
  expect(container.querySelector('.outline').getAttribute('points')).toBe(marker)
  fireEvent.click(screen.getByRole('button', { name: 'Put the water back' }))
  expect(container.querySelector('img').getAttribute('src')).toBe('saved/tarp.jpg')
})
