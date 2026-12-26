import { expect, test } from 'vitest'
import { readRoute, turnText } from './services.js'

test.each([
  [{ type: 'turn', modifier: 'left' }, 'MG Road', 'turn left onto MG Road'],
  [{ type: 'end of road', modifier: 'right' }, '', 'turn right'],
  [{ type: 'rotary', modifier: 'left', exit: 2 }, 'X', 'at the roundabout, take exit 2'],
  [{ type: 'new name', modifier: 'straight' }, 'X', null],
  [{ type: 'turn', modifier: 'straight' }, 'X', null],
  [{ type: 'depart', modifier: 'left' }, 'X', null],
])('%j', (maneuver, name, text) => expect(turnText({ maneuver, name })).toBe(text))

test('a route gets its turns at the right distance', () => {
  const step = (location, distance, type, modifier) => ({ name: 'B', distance, maneuver: { type, modifier, location } })
  const route = readRoute({
    distance: 222, duration: 30,
    geometry: { coordinates: [[77.58, 12.93], [77.58, 12.931], [77.581, 12.931]] },
    legs: [{ steps: [step([77.58, 12.93], 111, 'depart'), step([77.58, 12.931], 108, 'turn', 'right')] }],
  })
  expect(route.points[0]).toEqual({ lat: 12.93, lon: 77.58 })
  expect(route.turns).toEqual([{ along: expect.closeTo(111, 0), text: 'turn right onto B', go: 'right' }])
})
