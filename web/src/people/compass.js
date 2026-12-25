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
        const turned = window.screen?.orientation?.angle ?? 0
        done((360 - event.alpha + turned + 360) % 360)
      }
    }
    const timer = setTimeout(() => done(null), 2000)
    names.forEach((name) => window.addEventListener(name, read))
  })
}
