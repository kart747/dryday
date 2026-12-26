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

test('a turn after a long straight road is placed at the corner, not before it', () => {
  // 1 km north, then 100 m east. The step with the turn is short, the one before it is long.
  const corner = [77.58, 12.93 + 1000 / 111_195]
  const end = [77.58 + 100 / (111_195 * Math.cos((12.93 * Math.PI) / 180)), corner[1]]
  const middle = [77.58, 12.93 + 500 / 111_195]
  const { turns } = readRoute({
    geometry: { coordinates: [[77.58, 12.93], middle, corner, end] },
    distance: 1100,
    duration: 130,
    legs: [{ steps: [
      { distance: 1000, name: 'A', maneuver: { type: 'depart', location: [77.58, 12.93] } },
      { distance: 100, name: 'B', maneuver: { type: 'turn', modifier: 'right', location: corner } },
      { distance: 0, name: 'B', maneuver: { type: 'arrive', location: end } },
    ] }],
  })
  expect(turns).toHaveLength(1)
  expect(Math.round(turns[0].along)).toBe(1000)
})
