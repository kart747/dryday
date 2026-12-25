const CHECK_MS = 5000
const LOST_MS = 12_000
const OPTIONS = { enableHighAccuracy: true, maximumAge: 0, timeout: 10_000 }
export const POOR_M = 60 // worse than this can't tell one street from the next

const read = ({ coords, timestamp }) => ({
  lat: coords.latitude,
  lon: coords.longitude,
  accuracy: coords.accuracy,
  speed: coords.speed,
  heading: Number.isNaN(coords.heading) ? null : coords.heading,
  time: timestamp,
})

/**
 * Follows the phone. onState gets "waiting", "ok", "lost" or "denied".
 * Phones can go quiet when standing still, so ask again before calling it lost.
 */
export function followGps(onFix, onState) {
  const gps = navigator.geolocation
  if (!gps) {
    onState('denied')
    return { stop() {} }
  }
  let last = Date.now()
  let state = 'waiting'
  let open = true
  const set = (next) => {
    if (open && next !== state) onState((state = next))
  }
  const found = (position) => {
    if (!open) return
    const fix = read(position)
    if (!(fix.accuracy <= POOR_M)) return // counts as no fix, so it ends in "lost"
    last = Date.now()
    set('ok')
    onFix(fix)
  }
  const failed = ({ code }) => code === 1 && set('denied')
  const watch = gps.watchPosition(found, failed, OPTIONS)
  const timer = setInterval(() => {
    const quiet = Date.now() - last
    if (quiet > LOST_MS && state !== 'denied') set('lost')
    if (quiet > CHECK_MS) gps.getCurrentPosition(found, failed, OPTIONS)
  }, CHECK_MS)
  return {
    stop() {
      open = false
      clearInterval(timer)
      gps.clearWatch(watch)
    },
  }
}

export function whereAmI() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) return reject(new Error('no GPS'))
    navigator.geolocation.getCurrentPosition((position) => resolve(read(position)), reject, {
      ...OPTIONS,
      maximumAge: 30_000,
    })
  })
}
