import { kindOf } from '../ride/kinds.js'

const COLUMNS = ['What', 'Confirmed', 'Phones that reported it', 'Phones that say it is gone', 'Last reported', 'Latitude', 'Longitude', 'Map', 'Id']
// Quoted, and never starting like a formula, which a spreadsheet would run.
const cell = (value) => `"${String(value ?? '').replace(/^[=+@\t\r]/, "'$&").replaceAll('"', '""')}"`

const localDay = (date) => [date.getFullYear(), date.getMonth() + 1, date.getDate()].map((part) => String(part).padStart(2, '0')).join('-')

/** Confirmed first, then what most phones reported, then what was seen longest ago. */
export function repairList(drains) {
  const order = [...drains].sort((a, b) =>
    (b.trust === 'confirmed') - (a.trust === 'confirmed') || b.people - a.people || String(a.last_seen).localeCompare(String(b.last_seen)))
  const rows = order.map((drain) => [
    kindOf(drain).name, drain.trust === 'confirmed' ? 'yes' : 'no', drain.people, drain.covered, drain.last_seen && localDay(new Date(drain.last_seen)), drain.lat, drain.lon,
    `https://www.openstreetmap.org/?mlat=${drain.lat}&mlon=${drain.lon}#map=19/${drain.lat}/${drain.lon}`, drain.id,
  ])
  return [COLUMNS, ...rows].map((row) => row.map(cell).join(',')).join('\r\n')
}

/** Opens in any spreadsheet. The mark at the start tells Excel that it is UTF-8. */
export function saveList(drains) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['\ufeff', repairList(drains)], { type: 'text/csv' }))
  link.download = `dryday-repair-list-${localDay(new Date())}.csv`
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
}
