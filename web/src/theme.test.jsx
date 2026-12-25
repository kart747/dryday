import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import Home from './Home.jsx'
import ThemeToggle from './ThemeToggle.jsx'
import { startTheme } from './theme.js'

let phone
const theme = () => document.documentElement.dataset.theme
function setPhone(dark) {
  phone.matches = dark
  act(() => phone.changed?.())
}

beforeEach(() => {
  phone = { matches: false, addEventListener: (_, changed) => (phone.changed = changed) }
  vi.stubGlobal('matchMedia', () => phone)
})
afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('follows the phone until the person picks a mode', () => {
  startTheme()
  render(<ThemeToggle />)
  expect(theme()).toBe('light')
  setPhone(true)
  expect(theme()).toBe('dark')
  fireEvent.click(screen.getByRole('button', { name: 'Use light mode' }))
  expect(theme()).toBe('light')
  expect(screen.getByRole('button', { name: 'Use dark mode' })).toBeTruthy()
  setPhone(false)
  setPhone(true)
  expect(theme()).toBe('light')
})

test('the choice is kept for the next visit, and a broken one is ignored', () => {
  localStorage.setItem('dryday.theme', 'dark')
  startTheme()
  expect(theme()).toBe('dark')
  localStorage.setItem('dryday.theme', 'purple')
  startTheme()
  expect(theme()).toBe('light')
})

test('the toggle works when the browser blocks storage', () => {
  startTheme()
  render(<ThemeToggle />)
  vi.stubGlobal('localStorage', { getItem() { throw new Error('blocked') }, setItem() { throw new Error('blocked') }, clear() {} })
  fireEvent.click(screen.getByRole('button', { name: 'Use dark mode' }))
  expect(theme()).toBe('dark')
})

test('the front page counts real drains, and shows no numbers without them', async () => {
  const answer = (list) => vi.stubGlobal('fetch', () => Promise.resolve(new Response(JSON.stringify(list))))
  answer([])
  const { container, unmount } = render(<Home />)
  await act(async () => {})
  expect(container.querySelector('.counts')).toBeNull()
  unmount()
  answer([{ id: 'a', lat: 12.9, lon: 77.5, trust: 'confirmed' }, { id: 'b', lat: 12.9, lon: 77.5, trust: 'reported' }])
  render(<Home />)
  expect((await screen.findByText('drains on the map')).nextSibling.textContent).toBe('2')
  expect(screen.getByText('confirmed').nextSibling.textContent).toBe('1')
})
