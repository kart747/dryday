/**
 * Decides what to say on a ride. No screen, GPS or sound in here, so every rule can be tested.
 *
 * A drain is { id, lat, lon, trust, side, heading }. `side` is left or right for someone who
 * travels in the direction `heading`. Both can be missing, then no side is said.
 * trust: "confirmed" and "own" (marked by this person) are spoken, "reported" is only shown.
 */
import { cellOf, cellsAround, placesAlong } from './cells.js'
import { bearing, closest, distance, measure, turnBetween } from './geo.js'

const SECONDS_AHEAD = 12 // 100 m at 30 km/h
const NEAREST_WARNING_M = 50
const FURTHEST_WARNING_M = 250
const GROUP_M = 40 // drains this close together get one warning
const PASSED_M = 15
const ROAD_HALF_WIDTH_M = 20 // a drain further from the route is on another road
const OFF_ROUTE_M = 45
const OFF_ROUTE_FIXES = 3
const WRONG_WAY_DEGREES = 100 // riding back along the route, so its order of drains is wrong
const LOOK_AHEAD_M = 300 // without a route, only what is roughly in front
const AHEAD_DEGREES = 40
const ARRIVED_M = 30
const SPOKEN = ['confirmed', 'own']

const clamp = (value, low, high) => Math.min(high, Math.max(low, value))
export const warningDistance = (speed) => clamp(speed * SECONDS_AHEAD, NEAREST_WARNING_M, FURTHEST_WARNING_M)

/** Which side the drain is on for this direction of travel, or null if that is not known. */
export function sideFor(drain, heading) {
  if (!drain.side || drain.heading == null || heading == null) return null
  const turn = Math.abs(turnBetween(drain.heading, heading))
  if (turn <= 60) return drain.side
  if (turn >= 120) return drain.side === 'left' ? 'right' : 'left'
  return null // crossing the road the side was noted for
}

export function warningText(drains, metres) {
  const own = drains.every(({ trust }) => trust === 'own')
  const count = drains.length
  const what = own
    ? count > 1 ? `${count} hazards you marked` : 'A hazard you marked'
    : count > 1 ? `${count} open drains` : 'Open drain'
  const where = metres < 15 ? 'right ahead' : `in ${Math.round(metres / 10) * 10} metres`
  const sides = new Set(drains.map(({ onSide }) => onSide))
  if (sides.has(null)) return `${what} ${where}. Slow down.`
  if (sides.size > 1) return `${what} ${where}, on both sides. Slow down.`
  const [side] = sides
  return `${what} ${where}, on your ${side}. Slow down, and keep away from the ${side} edge.`
}

/** The drains along a route, nearest to its start first. */
export function drainsOnRoute(route, drains) {
  const line = measure(route.points)
  const nearby = cellsAround(placesAlong(route.points)) // measuring every drain of a city takes a phone too long
  return drains
    .filter((drain) => nearby.has(cellOf(drain)))
    .map((drain) => {
      const { along, off, heading } = closest(line, drain)
      return { ...drain, along, off, onSide: sideFor(drain, heading) }
    })
    .filter(({ off }) => off <= ROAD_HALF_WIDTH_M)
    .sort((a, b) => a.along - b.along)
}

export function createGuide(route, drains) {
  let line, turns, onRoute, along, offCount
  let known = []
  let moved = null // the last fix that was clearly somewhere else, for direction and speed
  let heading = null
  let speed = 0
  let arrived = false
  const warned = new Set()
  const turned = new Set()

  function setRoute(next) {
    route = next
    line = next && measure(next.points)
    turns = next?.turns ?? []
    onRoute = next ? drainsOnRoute(next, known) : []
    along = null
    offCount = 0
    arrived = false
    turned.clear()
  }

  function setDrains(next) {
    known = next
    onRoute = route ? drainsOnRoute(route, known) : []
  }

  function follow(fix) {
    if (!moved) moved = fix
    const gap = distance(moved, fix)
    const seconds = (fix.time - moved.time) / 1000
    const travelled = gap >= Math.max(6, (fix.accuracy ?? 0) / 2)
    if (travelled) heading = bearing(moved, fix)
    if (travelled || seconds > 5) {
      speed = travelled && seconds > 0 ? gap / seconds : 0
      moved = fix
    }
    if (fix.speed != null) speed = fix.speed
    if (fix.heading != null && speed > 1.5) heading = fix.heading // GPS direction is noise when standing
  }

  /** Drains roughly in front of the rider, wherever the route goes. */
  function inFront(fix) {
    return known
      .map((drain) => ({ ...drain, metres: distance(fix, drain), onSide: sideFor(drain, heading) }))
      .filter((drain) => {
        if (drain.metres <= PASSED_M) return true
        if (heading == null) return drain.metres <= NEAREST_WARNING_M // can't tell what is ahead yet
        const angle = Math.abs(turnBetween(heading, bearing(fix, drain)))
        return (
          drain.metres <= LOOK_AHEAD_M &&
          angle <= AHEAD_DEGREES &&
          drain.metres * Math.sin((angle * Math.PI) / 180) <= ROAD_HALF_WIDTH_M + 10
        )
      })
  }

  /** Drains ahead with the distance to each, nearest first. */
  function ahead(fix, place) {
    const onWay = !place ? [] : onRoute
      .map((drain) => ({ ...drain, metres: drain.along - place.along }))
      .filter(({ metres }) => metres > -PASSED_M)
      .map((drain) => ({ ...drain, metres: Math.max(0, drain.metres) }))
    // Also what the route does not know: the rider may be on the service road beside it, or on the way
    // back along a road it uses twice. A drain past the next turn can be said too, which is the safer mistake.
    const ids = new Set(onWay.map(({ id }) => id))
    return [...onWay, ...inFront(fix).filter(({ id }) => !ids.has(id))].sort((a, b) => a.metres - b.metres)
  }

  /** One GPS fix in. Out: what to show, and what to say now. */
  function update(fix) {
    follow(fix)
    const say = []

    let place = null
    if (line) {
      // Stay near the last place, so a road that is passed twice does not jump ahead.
      const near = along == null ? null : closest(line, fix, along - 50, along + 400)
      const found = near && near.off <= OFF_ROUTE_M ? near : closest(line, fix)
      const backwards = heading != null && Math.abs(turnBetween(found.heading, heading)) > WRONG_WAY_DEGREES
      if (!backwards && found.off <= OFF_ROUTE_M + Math.min(fix.accuracy ?? 0, 30)) {
        place = found
        along = found.along
        offCount = 0
      } else offCount++
    }

    // Come back to a drain later in the same ride, and it is said again.
    const reach = warningDistance(speed)
    for (const drain of known) {
      if (warned.has(drain.id) && distance(fix, drain) > FURTHEST_WARNING_M + 50) warned.delete(drain.id)
    }

    const coming = ahead(fix, place)
    const due = coming.filter(({ id, metres, trust }) => SPOKEN.includes(trust) && metres <= reach && !warned.has(id))
    if (due.length) {
      const group = coming.filter(
        ({ id, metres, trust }) => SPOKEN.includes(trust) && !warned.has(id) && metres <= due[0].metres + GROUP_M,
      )
      group.forEach(({ id }) => warned.add(id))
      say.push({ text: warningText(group, due[0].metres), urgent: true })
    }

    let turn = null
    if (place) {
      turn = turns.find((next) => next.along > place.along - 5) ?? null
      if (turn) {
        const metres = Math.max(0, turn.along - place.along)
        turn = { ...turn, metres }
        if (metres <= Math.max(60, speed * 8) && !turned.has(turn.along)) {
          turned.add(turn.along)
          say.push({ text: metres < 15 ? `${turn.text}.` : `In ${Math.round(metres / 10) * 10} metres, ${turn.text}.`, urgent: false })
        }
      }
      if (!arrived && line.length - place.along <= ARRIVED_M) {
        arrived = true
        say.push({ text: 'You have arrived. Drain warnings stay on until you end the ride.', urgent: false })
      }
    }

    // The screen shows the same group of drains as the voice says.
    const close = coming.filter(({ trust }) => SPOKEN.includes(trust))
    const first = close[0]?.metres <= reach ? close[0] : null
    const group = first && close.filter(({ metres }) => metres <= first.metres + GROUP_M)

    const next = coming[0] ?? null
    return {
      say,
      along: place?.along ?? null,
      next, // also a reported drain, which is shown and not spoken
      warning: first && { drains: group, metres: first.metres },
      turn,
      speed,
      heading: place?.heading ?? heading,
      offRoute: offCount >= OFF_ROUTE_FIXES,
      arrived,
    }
  }

  /** A spot the person just marked. They know it is there, so don't warn about it at once. */
  function markWarned(id) {
    warned.add(id)
  }

  setDrains(drains)
  setRoute(route)
  return { update, setRoute, setDrains, markWarned }
}
