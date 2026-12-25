import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import Root from './Root.jsx'

vi.mock('./ride/RideMap.jsx', () => ({ default: () => null }))

beforeEach(() => vi.stubGlobal('fetch', vi.fn(async () => new Response('[]'))))
afterEach(() => {
  cleanup()
  window.location.hash = ''
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

test.each(['report', 'map', 'check', 'review'])('the copy for judges says that #%s needs the server', async (page) => {
  vi.stubEnv('VITE_NO_SERVER', '1')
  window.location.hash = page
  render(<Root />)
  expect(await screen.findByText(/This needs our server/)).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Play a simulated ride' }).getAttribute('href')).toBe('#ride')
  expect(fetch.mock.calls).toEqual([['saved/results.json']])
})

test.each(['', 'check'])('the copy for judges offers saved answers on "%s" only when it has some', async (page) => {
  vi.stubEnv('VITE_NO_SERVER', '1')
  window.location.hash = page
  render(<Root />)
  await screen.findByRole('link', { name: /simulated ride/i })
  await act(async () => {})
  expect(document.querySelector('a[href="#saved"]')).toBeNull()
  cleanup()

  fetch.mockImplementation(async () => new Response('[{}]'))
  render(<Root />)
  expect(await screen.findByRole('link', { name: /saved answers/i })).toBeTruthy()
})

test('the empty saved page of the copy leads to the simulated ride, not to a screen without a server', async () => {
  vi.stubEnv('VITE_NO_SERVER', '1')
  window.location.hash = 'saved'
  render(<Root />)
  expect(await screen.findByText('No saved results yet.')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Play a simulated ride' }).getAttribute('href')).toBe('#ride')
  expect(screen.queryByRole('link', { name: /check a street/i })).toBeNull()
})

test('the ride screen of the copy says there is no drain list, and offers the simulation first', async () => {
  vi.stubEnv('VITE_NO_SERVER', '1')
  window.location.hash = 'ride'
  render(<Root />)
  expect(await screen.findByText('This copy has no shared drain list.')).toBeTruthy()
  const names = screen.getAllByRole('button').map((button) => button.textContent)
  expect(names.indexOf('Play a simulated ride')).toBeLessThan(names.indexOf('Search'))
  expect(fetch).not.toHaveBeenCalled()
})

test('the normal app has none of this', async () => {
  window.location.hash = 'map'
  render(<Root />)
  expect(await screen.findByText('Nobody has reported a drain yet.')).toBeTruthy()
})
