/** Kept on this phone only: the home place and the spots this person marked. */
const HOME = 'dryday.home'
const SPOTS = 'dryday.spots'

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
export const getSpots = () => load(SPOTS, [])
export const setSpots = (spots) => save(SPOTS, spots)

export function addSpot({ lat, lon, accuracy }) {
  const spot = { id: `own-${Date.now()}`, lat, lon, accuracy, trust: 'own', at: new Date().toISOString() }
  return setSpots([...getSpots(), spot]) ? spot : null
}

/** Drains shared by everyone. None are published yet. */
export async function getSharedDrains() {
  const response = await fetch('drains.json')
  if (!response.ok) throw new Error(`${response.status}`)
  return response.json()
}
