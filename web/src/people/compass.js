const DEGREE = Math.PI / 180

/**
 * Where the phone points: the top of the screen when it lies flat, the camera when it is held upright.
 * `alpha` alone is only right when it lies flat. Upright, leaning over by 8 degrees turned it by 58.
 */
function pointsTo({ alpha, beta, gamma }, screenAngle) {
  const [a, b, g, s] = [alpha, beta ?? 0, gamma ?? 0, screenAngle].map((angle) => angle * DEGREE)
  /** East and north of a direction on the phone: x to its right, y to its top, z out of the screen. */
  const onGround = (x, y, z) => {
    const side = x * Math.cos(g) + z * Math.sin(g)
    const up = y * Math.cos(b) - (z * Math.cos(g) - x * Math.sin(g)) * Math.sin(b)
    return [side * Math.cos(a) - up * Math.sin(a), side * Math.sin(a) + up * Math.cos(a)]
  }
  const top = onGround(Math.sin(s), Math.cos(s), 0)
  const camera = onGround(0, 0, -1)
  const [east, north] = Math.hypot(...top) > Math.hypot(...camera) ? top : camera
  return (Math.atan2(east, north) / DEGREE + 360) % 360
}

/** The direction the phone points, 0 is north. Resolves to null without a compass. Call it from a tap. */
export async function readCompass() {
  const Orientation = window.DeviceOrientationEvent
  if (!Orientation) return null
  try {
    // iPhones ask the person first.
    if (Orientation.requestPermission && (await Orientation.requestPermission()) !== 'granted') return null
  } catch {
    return null
  }
  return new Promise((resolve) => {
    const names = ['deviceorientationabsolute', 'deviceorientation']
    const done = (value) => {
      names.forEach((name) => window.removeEventListener(name, read))
      clearTimeout(timer)
      resolve(value)
    }
    function read(event) {
      if (Number.isFinite(event.webkitCompassHeading)) return done(event.webkitCompassHeading)
      // Without "absolute", alpha counts from wherever the phone happened to point at first.
      if (event.absolute && Number.isFinite(event.alpha)) {
        done(pointsTo(event, window.screen?.orientation?.angle ?? 0))
      }
    }
    const timer = setTimeout(() => done(null), 2000)
    names.forEach((name) => window.addEventListener(name, read))
  })
}
