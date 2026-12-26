/**
 * Public OpenStreetMap services: place search and routes. They see the start and destination.
 * Fine for a demo. Their rules ask for light use, so a real launch needs its own servers.
 */
import { measure, closest } from './geo.js'

const ROUTES = 'https://router.project-osrm.org/route/v1/driving'
const PLACES = 'https://nominatim.openstreetmap.org/search'
const TIMEOUT_MS = 15_000

async function getJson(url) {
  const response = await fetch(url, { signal: AbortSignal.timeout(TIMEOUT_MS) })
  if (!response.ok) throw new Error(`${response.status}`)
  return response.json()
}

const QUIET = ['depart', 'arrive', 'new name', 'notification', 'exit roundabout', 'exit rotary']
const DIRECTIONS = {
  left: 'turn left',
  right: 'turn right',
  'slight left': 'keep left',
  'slight right': 'keep right',
  'sharp left': 'turn sharp left',
  'sharp right': 'turn sharp right',
  uturn: 'make a U-turn',
}

/** What to say for one route step, or null when the rider just goes on. */
export function turnText({ maneuver, name }) {
  const { type, modifier, exit } = maneuver
  if (QUIET.includes(type)) return null
  if (type === 'roundabout' || type === 'rotary') {
    return exit ? `at the roundabout, take exit ${exit}` : 'go through the roundabout'
  }
  const action = DIRECTIONS[modifier]
  return action ? `${action}${name ? ` onto ${name}` : ''}` : null
}

export function readRoute(found) {
  const points = found.geometry.coordinates.map(([lon, lat]) => ({ lat, lon }))
  const line = measure(points)
  let from = 0
  let before = 0 // the length of the step that leads to this one
  const turns = []
  for (const step of found.legs.flatMap((leg) => leg.steps)) {
    const [lon, lat] = step.maneuver.location
    from = closest(line, { lat, lon }, from - 5, from + before + 400)?.along ?? from
    before = step.distance
    const text = turnText(step)
    const { type, modifier, exit } = step.maneuver
    const round = type === 'roundabout' || type === 'rotary'
    if (text) turns.push({ along: from, text, go: round ? 'roundabout' : modifier, ...(round && exit && { exit }) })
  }
  return { points, turns, metres: found.distance, seconds: found.duration }
}

export async function getRoute(from, to) {
  const pair = [from, to].map(({ lat, lon }) => `${lon},${lat}`).join(';')
  const answer = await getJson(`${ROUTES}/${pair}?overview=full&geometries=geojson&steps=true`)
  if (answer.code !== 'Ok' || !answer.routes?.length) throw new Error('no route')
  return readRoute(answer.routes[0])
}

export async function findPlaces(text, near) {
  const query = new URLSearchParams({ q: text, format: 'jsonv2', limit: '5' })
  if (near) {
    const { lat, lon } = near // prefer results within about 30 km, without leaving out the rest
    query.set('viewbox', [lon - 0.3, lat + 0.3, lon + 0.3, lat - 0.3].join(','))
  }
  const found = await getJson(`${PLACES}?${query}`)
  return found.map(({ lat, lon, display_name }) => ({ lat: Number(lat), lon: Number(lon), name: display_name }))
}
