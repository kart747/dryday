/**
 * Made-up situations to try from the ride screen. Each one plays through the same guide, voice and
 * screen as a real ride. Only the positions, the dangers and the lost signal are made up.
 *
 * path: where the rider goes. route: what the app was told, or null for a ride without one.
 */
import { measure, pointAt } from './geo.js'
import sample from './sample.json'
import wrongTurn from './wrongTurn.json'

const M_PER_DEGREE = 111_195
const RAD = Math.PI / 180
const BESIDE_M = 4
export const WALKING_SPEED = 1.4

/** A piece of a way, with its turns. */
export function part({ points, turns = [] }, from, to) {
  const line = measure(points)
  const between = points.filter((_, i) => line.starts[i] > from && line.starts[i] < to)
  const place = (along) => {
    const { lat, lon } = pointAt(line, along)
    return { lat, lon }
  }
  return {
    points: [place(from), ...between, place(to)],
    turns: turns.filter(({ along }) => along > from && along < to).map((turn) => ({ ...turn, along: turn.along - from })),
    metres: to - from,
  }
}

/** A made-up danger beside a way, this far from its start. */
export function danger(way, along, kind, side = null, more) {
  const { lat, lon, heading } = pointAt(measure(way.points), along)
  const across = (heading + (side === 'left' ? -90 : 90)) * RAD
  const off = side ? BESIDE_M : 0
  return {
    id: `made-up-${kind}-${along}`,
    kind,
    trust: 'confirmed',
    side,
    heading: side && heading,
    lat: lat + (off * Math.cos(across)) / M_PER_DEGREE,
    lon: lon + (off * Math.sin(across)) / (M_PER_DEGREE * Math.cos(lat * RAD)),
    ...more,
  }
}

const street = sample.route
const short = part(street, 0, 850)
const walk = part(street, 540, 720)
const out = part(street, 420, 750)
const thereAndBack = { points: [...out.points, ...out.points.slice(0, -1).reverse()] }
const missed = part(wrongTurn, 550, 1700)
const planned = part(street, 550, 1360)

export const SCENARIOS = [
  {
    id: 'kinds',
    title: 'All five dangers',
    about: 'Open drain, pothole, trench, flooding underpass and live wire, one after the other.',
    route: street,
    path: street,
    drains: [
      danger(street, 150, 'drain', 'left'),
      danger(street, 350, 'pothole', 'right'),
      danger(street, 700, 'trench', 'left'),
      danger(street, 950, 'underpass'),
      danger(street, 1250, 'wire', 'right'),
    ],
    canSkip: true,
  },
  {
    id: 'walk',
    title: 'On foot',
    about: 'It speaks later than on a bike, from about 25 metres.',
    route: null,
    path: walk,
    drains: [danger(walk, 60, 'drain', 'left'), danger(walk, 130, 'wire', 'right')],
    walking: true,
    speed: WALKING_SPEED,
    canSkip: true,
  },
  {
    id: 'gps',
    title: 'GPS is lost, then comes back',
    about: 'The voice says that warnings are paused, so silence never looks like "no drains".',
    route: short,
    path: short,
    drains: [danger(short, 150, 'drain', 'left'), danger(short, 700, 'pothole', 'right')],
    silence: { from: 230, seconds: 25 },
  },
  {
    id: 'wrong-turn',
    title: 'A missed turn',
    about: 'The rider goes straight on. The app gives a new route and warns about a drain on it.',
    route: planned,
    path: missed,
    drains: [danger(missed, 1000, 'drain', 'left')],
    detour: part(wrongTurn, 850, 1700),
  },
  {
    id: 'back',
    title: 'Turning back',
    about: 'The same drain is spoken again on the way back, now on the other side.',
    route: null,
    path: thereAndBack,
    drains: [danger(out, 180, 'drain', 'left')],
  },
  {
    id: 'no-list',
    title: 'The drain list does not load',
    about: 'The voice says so. A spot marked on this phone is still spoken.',
    route: part(street, 0, 450),
    path: part(street, 0, 450),
    drains: [danger(street, 250, 'drain', null, { trust: 'own' })],
    list: 'failed',
  },
]
