/**
 * Stands in for the server in the copy for judges: reporting, the map, reviewing and the simulated ride
 * work on made-up drains. It lives in this tab only, and a ride with real GPS never uses it.
 */
import sample from './ride/sample.json'

/** On the road of the simulated ride, away from its other drains. */
export const START = { lat: 12.93, lon: 77.58385 }

const madeUp = () => sample.drains.map((drain) => ({ kind: 'drain', people: drain.trust === 'confirmed' ? 0 : 1, covered: 0, last_seen: null, ...drain }))
let drains = madeUp()
let photos = {} // drain id -> its latest photo
let voices = {} // drain id -> who said it is there, and who said it is gone

export function reset() {
  drains = madeUp()
  photos = {}
  voices = {}
}

const missing = () => Object.assign(new Error('no such drain'), { status: 404 })

function change(id, next) {
  const drain = drains.find((one) => one.id === id)
  if (!drain) throw missing()
  const changed = { ...drain, ...next(drain) }
  drains = drains.map((one) => (one.id === id ? changed : one))
  return changed
}

/** One person counts once, for their latest answer. */
function hear(id, person, open) {
  return change(id, (drain) => {
    const before = voices[id]?.[person]
    voices[id] = { ...voices[id], [person]: open }
    return {
      people: drain.people + (open && before !== true ? 1 : 0) - (!open && before === true ? 1 : 0),
      covered: drain.covered + (!open && before !== false ? 1 : 0) - (open && before === false ? 1 : 0),
      last_seen: open ? new Date().toISOString() : drain.last_seen,
    }
  })
}

export const list = () => drains

export function one(id) {
  const drain = drains.find((each) => each.id === id)
  if (!drain) throw missing()
  return drain
}

export function report({ lat, lon, side = null, heading = null, kind = 'drain', same_as, person, photo }) {
  const id = same_as ?? `made-up-${crypto.getRandomValues(new Uint32Array(1))[0]}`
  if (!same_as) drains = [...drains, { id, kind, lat, lon, side, heading: heading == null ? null : Number(heading), trust: 'reported', people: 0, covered: 0, last_seen: null }]
  const drain = hear(id, person, true)
  if (photo) photos[id] = photo
  return drain
}

export const seen = hear

/** New reports, and drains that someone says are gone. */
export const reviews = () => drains
  .filter(({ trust, covered }) => trust === 'reported' || covered > 0)
  .map((drain) => ({ ...drain, reviewed: drain.trust === 'confirmed', photos: photos[drain.id] ? [drain.id] : [], videos: [] }))

export function decide(id, decision) {
  one(id)
  if (decision === 'removed') {
    drains = drains.filter((drain) => drain.id !== id)
    delete photos[id]
    delete voices[id]
  } else {
    voices[id] = Object.fromEntries(Object.entries(voices[id] ?? {}).filter(([, open]) => open))
    change(id, () => ({ trust: 'confirmed', covered: 0 }))
  }
  return { ok: true }
}

export const photo = (path) => URL.createObjectURL(photos[path.replace(/^photos\//, '')])
