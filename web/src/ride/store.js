/** Kept on this phone: the home place, the spots this person marked and the phone's random name. */
const HOME = 'dryday.home'
const SPOTS = 'dryday.spots'
const DRAINS = 'dryday.drains'
const PERSON = 'dryday.person'
const LANGUAGE = 'dryday.language'

function load(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback
  } catch {
    return fallback // private mode, or not ours
  }
}

/** False when the phone did not keep it, so nobody is told "saved" when it is not. */
function save(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
    return true
  } catch {
    return false
  }
}

export const getHome = () => load(HOME, null)
export const setHome = (place) => save(HOME, place)
export const getLanguage = () => load(LANGUAGE, 'en') // what the voice speaks, a key of LANGUAGES
export const setLanguage = (language) => save(LANGUAGE, language)
export function getSpots() {
  const spots = load(SPOTS, [])
  return Array.isArray(spots) ? spots.filter(({ lat, lon }) => Number.isFinite(lat) && Number.isFinite(lon)) : []
}
export const setSpots = (spots) => save(SPOTS, spots)

export function addSpot({ lat, lon, accuracy }) {
  const spot = { id: `own-${Date.now()}`, lat, lon, accuracy, trust: 'own', at: new Date().toISOString() }
  return setSpots([...getSpots(), spot]) ? spot : null
}

/** The last drains that loaded, for rides without a connection. { drains, cells, at }, see nearby.js, or null. */
export const keepDrains = ({ drains, cells, at }) => save(DRAINS, { drains, cells: cells && [...cells], at })
export function lastDrains() {
  const kept = load(DRAINS, null)
  return Array.isArray(kept?.drains) ? { drains: kept.drains, cells: kept.cells ? new Set(kept.cells) : null, at: kept.at } : null
}

export const removeSpot = (id) => setSpots(getSpots().filter((spot) => spot.id !== id))

let person = null
/** A random name for this phone, so one phone counts once. It says nothing about who it is. */
export function getPerson() {
  person ??= load(PERSON, null)
  if (!person) {
    person = [...crypto.getRandomValues(new Uint8Array(16))].map((byte) => byte.toString(16).padStart(2, '0')).join('')
    save(PERSON, person)
  }
  return person
}
