import { measure, pointAt } from './geo.js'

export const SPEED = 30 / 3.6
const LAST_SECONDS = 5 // a jump lands this far before the end, because a rider who stands still has no direction

/** A made-up GPS fix for a rider this far along the route, a few metres off like a real one. */
export function fakeFix(line, along, time) {
  const { lat, lon, heading } = pointAt(line, along)
  const wobble = 4 * Math.sin(along / 37)
  return {
    lat: lat + wobble / 111_195,
    lon: lon - wobble / 111_195,
    accuracy: 8,
    speed: along >= line.length ? 0 : SPEED,
    heading,
    time,
  }
}

/** Plays a ride in real time, one fix a second. Returns { stop, skipTo }. */
export function simulate(route, onFix) {
  const line = measure(route.points)
  let along = 0
  const step = () => {
    onFix(fakeFix(line, along, Date.now()))
    along = Math.min(line.length, along + SPEED)
  }
  step()
  const timer = setInterval(step, 1000)
  return {
    stop: () => clearInterval(timer),
    skipTo: (metres) => {
      along = Math.max(along, Math.min(metres, line.length - LAST_SECONDS * SPEED))
    },
  }
}
