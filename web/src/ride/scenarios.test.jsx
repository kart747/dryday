import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import RideScreen from './RideScreen.jsx'
import { SCENARIOS } from './scenarios.js'

vi.mock('./RideMap.jsx', () => ({ default: ({ drains }) => <div data-testid="map">{drains.length}</div> }))
let said, second
vi.mock('./voice.js', () => ({ createVoice: () => ({ start() {}, stop() {}, say: ({ text }) => said.push({ text, second }) }) }))

beforeEach(() => {
  vi.useFakeTimers()
  localStorage.clear()
  said = []
  second = 0
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]')))
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const button = (name) => screen.getByRole('button', { name })
async function open(id) {
  const { title } = SCENARIOS.find((one) => one.id === id)
  render(<RideScreen />)
  await act(async () => {})
  await act(async () => fireEvent.click(button(new RegExp(`^${title}`))))
  expect(screen.getByText(`Simulated: ${title}. Nothing here is real.`)).toBeTruthy()
}
async function wait(seconds) {
  for (let i = 0; i < seconds; i++) {
    second++
    await act(() => vi.advanceTimersByTimeAsync(1000))
  }
}
const texts = () => said.map(({ text }) => text)
const isOver = () => screen.queryByText(/^(You have arrived|The simulation is over)$/)

/** What each one must say, in order. The first line is always that warnings are on. */
const SPOKEN = {
  kinds: [/^Open drain .* left/, /^Deep pothole .* right/, /^Open trench .* left/, /turn right/, /^Underpass that floods .*Turn back if there is water/, /^Electric danger .* right.*Stay away from water/, /turn right/, /arrived/],
  walk: [/^Open drain in 20 metres, on your left\. Walk carefully/, /^Electric danger in 20 metres, on your right/],
  gps: [/^Open drain/, /^GPS signal lost/, /^GPS is back/, /^Deep pothole/, /turn right/, /arrived/],
  'wrong-turn': [/turn right onto Aurobindo/, /^New route/, /turn left/, /turn right/, /turn right/, /turn right/, /turn left onto Aurobindo/, /^Open drain .* left/, /arrived/],
  back: [/^Open drain .* on your left/, /^Open drain .* on your right/],
  'no-list': [/list did not load/, /^A hazard you marked/, /arrived/],
}

test.each(SCENARIOS.map(({ id }) => [id]))('%s: says the right things in order, and comes to an end', async (id) => {
  await open(id)
  for (let i = 0; i < 240 && !isOver(); i++) await wait(1)
  expect(isOver()).toBeTruthy()
  const lines = said.slice(1)
  expect(lines.map(({ text }) => text)).toEqual(SPOKEN[id].map((words) => expect.stringMatching(words)))
  // A warning cuts off what is being said, so nothing may start just before one.
  lines.forEach(({ text }, i) => {
    if (/^(Open|Deep|Under|Electric|A hazard)/.test(text)) expect(lines[i].second - said[i].second, text).toBeGreaterThanOrEqual(6)
  })
  expect(fetch.mock.calls.filter(([url]) => /project-osrm|nominatim/.test(url))).toEqual([]) // no route or search service is asked
})

test('the screen says that GPS is lost while the signal is away', async () => {
  await open('gps')
  await wait(45)
  expect(screen.getByRole('alert').textContent).toMatch(/GPS signal lost/)
  await wait(12)
  expect(screen.queryByText(/GPS signal lost/)).toBeNull()
})

test('on foot, "Next danger" jumps to just before the next one, and then to the end', async () => {
  await open('walk')
  const jump = () => act(async () => fireEvent.click(button('Next danger')))
  await jump()
  await wait(20)
  await jump()
  await wait(20)
  expect(texts().slice(1)).toEqual([expect.stringMatching(/^Open drain in 20/), expect.stringMatching(/^Electric danger in 20/)])
  await jump()
  await wait(7)
  expect(isOver()).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Next danger' })).toBeNull()
})

test('nothing from a simulation is saved on the phone', async () => {
  await open('back')
  await act(async () => fireEvent.click(button('Hazard here')))
  expect(screen.getByText(/nothing was saved/)).toBeTruthy()
  expect(localStorage.getItem('dryday.spots')).toBeNull()
})
