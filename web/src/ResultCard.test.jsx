import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { MESSAGES, REFUSED_MESSAGE } from './api.js'
import ResultCard from './ResultCard.jsx'

const map = { id: 'lane01', version: 1, captured_on: '2026-12-25' }
const drain = {
  id: 'drain-03',
  outline_px: [[610, 1180], [760, 1176], [802, 1310]],
  danger_zone_px: [[560, 1090], [815, 1085], [870, 1370]],
  direction: 'About 3 m ahead, on your left, near the blue shutter',
}
const located = { status: 'located', map, message: MESSAGES.drain, hazards: [drain], nearby_hazards: [] }
const near = (part) => ({ id: 'drain-04', distance_m: 1.8, direction: 'behind you, on your left', ...part })

afterEach(cleanup)

function show(result, props) {
  const { container } = render(<ResultCard src="photo.jpg" result={result} {...props} />)
  return container
}

function loadPhoto(width = 3000, height = 4000) {
  const image = screen.getByRole('img')
  Object.defineProperties(image, { naturalWidth: { value: width }, naturalHeight: { value: height } })
  fireEvent.load(image)
}

test('draws the drain and its danger zone in the pixels of the photo', () => {
  const card = show(located)
  expect(card.querySelector('svg')).toBeNull() // the size is not known yet
  loadPhoto()
  expect(card.querySelector('svg').getAttribute('viewBox')).toBe('0 0 3000 4000')
  const points = (name) => card.querySelector(name).getAttribute('points')
  expect(points('.zone')).toBe('560,1090 815,1085 870,1370')
  expect(points('.outline')).toBe('610,1180 760,1176 802,1310')
})

test('a smaller copy of the photo keeps the pixels of the original', () => {
  const card = show(located, { size: [3000, 4000] })
  loadPhoto(750, 1000)
  expect(card.querySelector('svg').getAttribute('viewBox')).toBe('0 0 3000 4000')
})

test('shows the message, the direction and the map date', () => {
  show(located)
  expect(screen.getByText(MESSAGES.drain)).toBeTruthy()
  expect(screen.getByText(drain.direction)).toBeTruthy()
  expect(screen.getByText(/mapped on 2026-12-25/i)).toBeTruthy()
})

test('says so when the photo cannot be shown, and keeps the direction', () => {
  show(located)
  fireEvent.error(screen.getByRole('img'))
  expect(screen.getByText(/can't show the photo/i)).toBeTruthy()
  expect(screen.getByText(drain.direction)).toBeTruthy()
})

test('no drain in view draws nothing', () => {
  const card = show({ ...located, hazards: [], message: MESSAGES.noDrain })
  loadPhoto()
  expect(screen.getByText(MESSAGES.noDrain)).toBeTruthy()
  expect(card.querySelector('polygon')).toBeNull()
})

test.each([
  [1.8, 'About 1.5 m away, behind you, on your left'], // rounded down, like the server's sentences
  [3, 'About 3 m away, behind you, on your left'],
  [0.7, 'Less than 1 m away, behind you, on your left'],
])('a drain %s m away outside the photo is described in words', (distance_m, text) => {
  show({ ...located, hazards: [], nearby_hazards: [near({ distance_m })], message: MESSAGES.nearby })
  expect(screen.getByText(text)).toBeTruthy()
})

test('a drain a few centimetres away, rounded to 0, keeps its side', () => {
  const close = near({ distance_m: 0, direction: 'on your left' })
  show({ ...located, hazards: [], nearby_hazards: [close], message: MESSAGES.nearby })
  expect(screen.getByText('Less than 1 m away, on your left')).toBeTruthy()
})

test('a drain under the person has no distance', () => {
  const here = near({ distance_m: 0, direction: 'where you are standing' })
  show({ ...located, hazards: [], nearby_hazards: [here], message: MESSAGES.nearby })
  expect(screen.getByText('Right where you are standing')).toBeTruthy()
})

test('shows a drain in the photo and another one outside it', () => {
  show({ ...located, nearby_hazards: [near()] })
  expect(screen.getByText(drain.direction)).toBeTruthy()
  expect(screen.getByRole('heading', { name: /another open drain near you, outside this photo/i })).toBeTruthy()
  expect(screen.getByText(/about 1.5 m away/i)).toBeTruthy()
})

test('a drain that is partly in the photo is not called another drain', () => {
  show({ ...located, nearby_hazards: [near({ id: 'drain-03' })] })
  expect(screen.queryByText(/another open drain/i)).toBeNull()
})

test('a refusal never shows a marker or a direction', () => {
  const card = show({ ...located, status: 'refused', message: REFUSED_MESSAGE, nearby_hazards: [near()] })
  loadPhoto()
  expect(screen.getByText(REFUSED_MESSAGE)).toBeTruthy()
  expect(card.querySelector('polygon')).toBeNull()
  expect(screen.queryByText(drain.direction)).toBeNull()
  expect(screen.queryByText(/away/)).toBeNull()
})

test('a refusal without a map has no date', () => {
  show({ status: 'refused', message: REFUSED_MESSAGE })
  expect(screen.queryByText(/mapped on/i)).toBeNull()
})

test('only an urgent answer takes the focus, a saved one does not', () => {
  show(located)
  expect(document.activeElement).toBe(document.body)
  cleanup()
  show(located, { urgent: true })
  expect(document.activeElement.textContent).toBe(MESSAGES.drain)
})
