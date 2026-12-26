/** Squares of 0.01 degrees, about 1.1 km, to ask for drains in a part of a big city. Same as in api/drains.py. */
import { distance } from './geo.js'

const PER_DEGREE = 100
const STEP_M = 500 // so no square on the way is skipped

const row = (degrees) => Math.floor(degrees * PER_DEGREE)
export const cellOf = ({ lat, lon }) => `${row(lat)}_${row(lon)}`

/** The squares of these places and the 8 around each, so at least 1 km in every direction. */
export function cellsAround(places) {
  const cells = new Set()
  for (const { lat, lon } of places) {
    for (let north = -1; north <= 1; north++) {
      for (let east = -1; east <= 1; east++) cells.add(`${row(lat) + north}_${row(lon) + east}`)
    }
  }
  return cells
}

/** The squares on a map view, or null if there are more than `most`. */
export function cellsIn({ south, west, north, east }, most) {
  if ((row(north) - row(south) + 1) * (row(east) - row(west) + 1) > most) return null
  const cells = new Set()
  for (let lat = row(south); lat <= row(north); lat++) {
    for (let lon = row(west); lon <= row(east); lon++) cells.add(`${lat}_${lon}`)
  }
  return cells
}

/** Places along a line, also in the middle of its long straight parts. */
export function placesAlong(points) {
  const places = points.slice(0, 1)
  for (let i = 1; i < points.length; i++) {
    const [from, to] = [points[i - 1], points[i]]
    const steps = Math.max(1, Math.ceil(distance(from, to) / STEP_M))
    for (let step = 1; step <= steps; step++) {
      places.push({ lat: from.lat + ((to.lat - from.lat) * step) / steps, lon: from.lon + ((to.lon - from.lon) * step) / steps })
    }
  }
  return places
}
