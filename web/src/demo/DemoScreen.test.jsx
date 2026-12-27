import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import saved from '../../public/saved/results.json'
import DemoScreen from './DemoScreen.jsx'

// happy-dom can't draw. The street and the map are checked in a real browser.
vi.mock('../ride/RideMap.jsx', () => ({ default: () => null }))
let said, stopped
vi.mock('../ride/voice.js', () => ({ createVoice: () => ({ start() {}, stop: () => stopped++, say: ({ text }) => said.push(text) }) }))

beforeEach(() => {
  vi.useFakeTimers()
  said = []
  stopped = 0
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(saved))))
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})
const tap = (name) => act(async () => fireEvent.click(screen.getByRole('button', { name })))
const wait = async (seconds) => {
  for (let i = 0; i < seconds; i++) await act(() => vi.advanceTimersByTimeAsync(1000))
}
const part = () => screen.getAllByRole('button').find((button) => button.getAttribute('aria-current'))?.textContent
async function start() {
  const page = render(<DemoScreen />)
  await act(async () => {})
  return page
}

test('one tap plays every part in order, with the real warnings, and always says it is a simulation', async () => {
  await start()
  expect(said).toEqual([])
  await tap('Play the demo')
  const parts = []
  for (let i = 0; i < 200 && part() !== 'Limits'; i++) {
    if (parts.at(-1) !== part()) parts.push(part())
    expect(screen.getByText('Simulation.').parentElement.textContent).toMatch(/made-up dangers/)
    await wait(1)
  }
  expect(parts).toEqual(['Dry day', 'Rain', 'Ride', 'Under the water', 'On foot', 'Photo check', 'Repair list'])
  expect(part()).toBe('Limits')
  // Each once: a ride that starts again would say them twice.
  expect(said).toEqual([
    expect.stringMatching(/^Drain warnings are on/),
    expect.stringMatching(/^Open drain in \d+ metres, on your left/),
    expect.stringMatching(/^Electric danger in \d+ metres, on your right/),
    expect.stringMatching(/^You have arrived/),
    expect.stringMatching(/^Drain warnings are on/),
    expect.stringMatching(/^Open drain in [23]0 metres, on your left\. Walk carefully/),
  ])
  expect(fetch.mock.calls.map(([url]) => url)).toEqual(['saved/results.json']) // no server, no route service
})

test('the photo check shows the saved answers: a drain, then a refusal', async () => {
  await start()
  await tap('Photo check')
  expect(screen.getByText(/Open drain here/)).toBeTruthy()
  await wait(13)
  expect(screen.getByText(/Can't locate this street/)).toBeTruthy()
})

test('without saved answers it says so and goes on', async () => {
  fetch.mockImplementation(async () => new Response('[]'))
  await start()
  await tap('Photo check')
  expect(screen.getByText(/saved answers did not load/)).toBeTruthy()
  await wait(21)
  expect(part()).toBe('Repair list')
})

test('a part can be played again, and leaving stops the voice', async () => {
  const page = await start()
  await tap('Ride')
  await wait(20)
  await tap('Ride')
  await wait(20)
  expect(said.filter((text) => /^Open drain/.test(text))).toHaveLength(2)
  const before = stopped
  page.unmount()
  expect(stopped).toBeGreaterThan(before)
  const count = said.length
  await wait(30)
  expect(said).toHaveLength(count)
})
