/**
 * Decides what to say on a ride. No screen, GPS or sound in here, so every rule can be tested.
 *
 * A drain is { id, lat, lon, trust, side, heading }. `side` is left or right for someone who
 * travels in the direction `heading`. Both can be missing, then no side is said.
 * trust: "confirmed" and "own" (marked by this person) are spoken, "reported" is only shown.
 */
import { cellOf, cellsAround, placesAlong } from './cells.js'
import { bearing, closest, distance, measure, turnBetween } from './geo.js'
import { kindOf } from './kinds.js'
import { line as spoken } from './words.js'

const SECONDS_AHEAD = 12 // 100 m at 30 km/h
const NEAREST_WARNING_M = 50
const FURTHEST_WARNING_M = 250
const GROUP_SECONDS = 7 // about as long as a warning takes to say, so the next one does not cut it off
const GROUP_SECONDS_ADVICE = 10 // with what to do about a live wire it took Chrome 7.7 s in English and 8.8 s in Hindi
const PASSED_M = 15
const BEHIND_DEGREES = 120
const FORGET_MS = 2 * 60_000 // the rider stopped on the way to it
const ROAD_HALF_WIDTH_M = 20 // a drain further from the route is on another road
const OFF_ROUTE_M = 45
const OFF_ROUTE_FIXES = 3
const WRONG_WAY_DEGREES = 100 // riding back along the route, so its order of drains is wrong
const LOOK_AHEAD_M = 300 // without a route, only what is roughly in front
const AHEAD_DEGREES = 40
const ARRIVED_M = 30
const SPOKEN = ['confirmed', 'own']

// group: drains this close together get one warning.
// leftBehind: less can be GPS noise while standing just past it.
// forget: this much further away than when it was said, so it can be said again.
// step, patience: the way that counts as moved, and the seconds it may take. standing: slower than this, in m/s.
const RIDING = { group: 40, leftBehind: 40, forget: 50, step: (accuracy) => Math.max(6, accuracy / 2), patience: 5, standing: 1 }
// On foot GPS noise is as big as the way walked in 10 seconds, so it takes a longer look.
const WALKING = { group: 15, leftBehind: 25, forget: 30, step: (accuracy) => Math.max(10, accuracy), patience: 30, standing: 0.3 }
const WALKING_WARNING_M = 25 // about as rough as GPS between houses, so not closer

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

export function createGuide(route, drains, { walking = false } = {}) {
  const pace = walking ? WALKING : RIDING
  const nearest = walking ? WALKING_WARNING_M : NEAREST_WARNING_M
  let line, turns, onRoute, along, offCount
  let known = []
  let moved = null // the last fix that was clearly somewhere else, for direction and speed
  let heading = null
  let speed = 0
  let arrived = false
  const warned = new Map() // drain id: how far away it was, and when it was said
  const repeated = new Set() // ids of drains that were said and can be said again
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
    const travelled = gap >= pace.step(fix.accuracy ?? 0)
    const standing = fix.speed != null && fix.speed < pace.standing // then a jump of the position is only noise
    if (travelled && !standing) heading = bearing(moved, fix)
    if (travelled || seconds > pace.patience) {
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
        if (heading == null) return drain.metres <= nearest // can't tell what is ahead yet
        const angle = Math.abs(turnBetween(heading, bearing(fix, drain)))
        return (
          drain.metres <= Math.max(LOOK_AHEAD_M, warningDistance(speed) + speed * GROUP_SECONDS_ADVICE) && // far enough to group at 50 km/h and more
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
    // A drain between both directions of such a road has one place on the route, maybe only on the way back.
    const found = new Map(onWay.map((drain) => [drain.id, drain]))
    for (const drain of inFront(fix)) {
      if (!(found.get(drain.id)?.metres <= drain.metres + pace.group)) found.set(drain.id, drain)
    }
    return [...found.values()].sort((a, b) => a.metres - b.metres)
  }

  /** Forgets that a drain was said when the rider could meet it again: passed, far away, or after a stop. */
  function forget(fix, coming, reach) {
    // Without a speed from the phone, a walk is too slow to tell from standing. Then it is said again, which is safer.
    const goesOn = walking ? (fix.speed ?? 1) >= pace.standing : speed > 2
    const soon = new Set(coming.filter(({ metres }) => metres <= reach).map(({ id }) => id))
    for (const drain of known) {
      const said = warned.get(drain.id)
      if (!said) continue
      const metres = distance(fix, drain)
      const behind = heading != null && Math.abs(turnBetween(heading, bearing(fix, drain))) > BEHIND_DEGREES
      const again = behind
        ? metres > pace.leftBehind && !soon.has(drain.id) // on a hairpin road it can be behind and still to come
        : fix.time - said.time > FORGET_MS && goesOn
      if (again || metres > said.metres + pace.forget) {
        warned.delete(drain.id)
        repeated.add(drain.id)
      }
    }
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

    const reach = walking ? nearest : warningDistance(speed)
    /** The drains of a sorted list that go in one warning with its first. */
    const together = (list) => {
      const within = (seconds) => list.filter(({ metres }) => metres <= list[0].metres + Math.max(pace.group, walking ? 0 : speed * seconds))
      const group = within(GROUP_SECONDS)
      return group.some((drain) => kindOf(drain).advice) ? within(GROUP_SECONDS_ADVICE) : group
    }
    const coming = ahead(fix, place)
    forget(fix, coming, reach)
    // Someone who turns back on foot is at the drain before GPS shows the turn. No side is better than the wrong one.
    if (walking) coming.filter(({ id }) => repeated.has(id)).forEach((drain) => (drain.onSide = null))
    const close = coming.filter(({ trust }) => SPOKEN.includes(trust))
    const fresh = close.filter(({ id }) => !warned.has(id))
    if (fresh[0]?.metres <= reach) {
      const [{ metres }] = fresh
      const group = together(fresh)
      const another = close.some((drain) => warned.has(drain.id) && drain.metres <= metres)
      say.push(spoken('warning', true, group, metres, another, walking))
      group.forEach((drain) => warned.set(drain.id, { metres: Math.max(drain.metres, distance(fix, drain)), time: fix.time }))
    }

    let turn = null
    if (place) {
      turn = turns.find((next) => next.along > place.along - 5) ?? null
      if (turn) {
        const metres = Math.max(0, turn.along - place.along)
        turn = { ...turn, metres }
        if (metres <= Math.max(60, speed * 8) && !turned.has(turn.along)) {
          turned.add(turn.along)
          say.push(spoken('turn', false, metres, turn))
        }
      }
      if (!arrived && line.length - place.along <= ARRIVED_M) {
        arrived = true
        say.push(spoken('arrived', false))
      }
    }

    // The screen shows the same group of drains as the voice says.
    const first = close[0]?.metres <= reach ? close[0] : null
    const group = first && together(close)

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

  /** A spot the person just marked, right here. They know it is there, so don't warn about it at once. */
  function markWarned(id, time) {
    warned.set(id, { metres: 0, time })
  }

  setDrains(drains)
  setRoute(route)
  return { update, setRoute, setDrains, markWarned }
}
