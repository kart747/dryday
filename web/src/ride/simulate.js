import { measure, pointAt } from './geo.js'

export const SPEED = 30 / 3.6
const LAST_SECONDS = 5 // a jump lands this far before the end, because a rider who stands still has no direction
const NOTICED_SECONDS = 15 // the time followGps takes to call the signal lost

/** A made-up GPS fix for a rider this far along the route, a few metres off like a real one. */
export function fakeFix(line, along, time, speed = SPEED) {
  const { lat, lon, heading } = pointAt(line, along)
  const wobble = 4 * Math.sin(along / 37)
  return {
    lat: lat + wobble / 111_195,
    lon: lon - wobble / 111_195,
    accuracy: 8,
    speed: along >= line.length ? 0 : speed,
    heading,
    time,
    along,
  }
}

/**
 * Plays a ride in real time, one fix a second. Returns { stop, skipTo, along }.
 * silence: { from, seconds } takes the signal away once, from this many metres on. The rider goes on.
 * onState gets "lost" and "ok", like from followGps. onEnd is called once, at the end of the way.
 */
export function simulate(route, onFix, { speed = SPEED, silence, onState = () => {}, onEnd = () => {} } = {}) {
  const line = measure(route.points)
  let along = 0
  let quiet = 0
  let ended = false
  const step = () => {
    const silent = silence && along >= silence.from && quiet < silence.seconds
    if (silent) {
      if (++quiet === NOTICED_SECONDS) onState('lost')
    } else {
      if (quiet > 0) {
        onState('ok')
        quiet = 0
        silence = null
      }
      onFix(fakeFix(line, along, Date.now(), speed))
      if (along >= line.length && !ended) {
        ended = true
        onEnd()
      }
    }
    along = Math.min(line.length, along + speed)
  }
  step()
  const timer = setInterval(step, 1000)
  return {
    stop: () => clearInterval(timer),
    skipTo: (metres) => {
      along = Math.max(along, Math.min(metres, line.length - LAST_SECONDS * speed))
    },
    along: () => along,
  }
}
