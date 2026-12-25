/** Distances on a street, in metres. Points are { lat, lon }. Flat maths, good for a few km. */

const RAD = Math.PI / 180
const M_PER_DEGREE = 111_195

export function offset(from, to) {
  return {
    east: (to.lon - from.lon) * M_PER_DEGREE * Math.cos(from.lat * RAD),
    north: (to.lat - from.lat) * M_PER_DEGREE,
  }
}

export function distance(from, to) {
  const { east, north } = offset(from, to)
  return Math.hypot(east, north)
}

/** Compass direction from one point to another: 0 is north, 90 is east. */
export function bearing(from, to) {
  const { east, north } = offset(from, to)
  return (Math.atan2(east, north) / RAD + 360) % 360
}

/** How far to turn from one compass direction to another, from -180 (left) to 180 (right). */
export function turnBetween(from, to) {
  return ((to - from + 540) % 360) - 180
}

/** A line with the distance from its start to each point, so places on it can be measured. */
export function measure(points) {
  const starts = [0]
  for (let i = 1; i < points.length; i++) starts.push(starts[i - 1] + distance(points[i - 1], points[i]))
  return { points, starts, length: starts.at(-1) }
}

/** The closest place on the line, looking only between two distances from its start. */
export function closest(line, point, from = 0, to = Infinity) {
  let best = null
  for (let i = 0; i < line.points.length - 1; i++) {
    const length = line.starts[i + 1] - line.starts[i]
    if (!length || line.starts[i + 1] < from || line.starts[i] > to) continue
    const side = offset(line.points[i], line.points[i + 1])
    const seen = offset(line.points[i], point)
    const share = Math.min(1, Math.max(0, (seen.east * side.east + seen.north * side.north) / length ** 2))
    const off = Math.hypot(seen.east - share * side.east, seen.north - share * side.north)
    if (!best || off < best.off) {
      best = { along: line.starts[i] + share * length, off, heading: bearing(line.points[i], line.points[i + 1]) }
    }
  }
  return best
}

/** The point at a distance from the start of the line, and the direction the line runs there. */
export function pointAt(line, along) {
  let i = line.starts.findIndex((start) => start > along) - 1
  if (i < 0) i = along <= 0 ? 0 : line.points.length - 2
  const [a, b] = [line.points[i], line.points[i + 1]]
  const share = Math.min(1, Math.max(0, (along - line.starts[i]) / (line.starts[i + 1] - line.starts[i] || 1)))
  return { lat: a.lat + share * (b.lat - a.lat), lon: a.lon + share * (b.lon - a.lon), heading: bearing(a, b) }
}
