import { kindOf } from '../ride/kinds.js'

const NOTE = 'Reported by people. A street without a mark is not known to be safe.'

/** The places as GeoJSON, which map programs such as QGIS read. The note is on each place, because a program may drop it anywhere else. */
export function mapFile(drains) {
  const features = drains.map((drain) => {
    const confirmed = drain.trust === 'confirmed'
    const { name } = kindOf(drain)
    return {
      type: 'Feature',
      id: drain.id,
      geometry: { type: 'Point', coordinates: [drain.lon, drain.lat] },
      properties: {
        name: `${name[0].toUpperCase()}${name.slice(1)} (${confirmed ? 'confirmed' : 'reported, not confirmed'})`,
        kind: drain.kind ?? 'drain', confirmed, reported_by_phones: drain.people, gone_by_phones: drain.covered, last_reported: drain.last_seen, note: NOTE,
      },
    }
  })
  return JSON.stringify({ type: 'FeatureCollection', features })
}
