import { afterEach, expect, test, vi } from 'vitest'
import { readCompass } from './compass.js'

const DEGREE = Math.PI / 180
const times = (a, b) => a.map((row) => b[0].map((_, column) => row.reduce((sum, value, i) => sum + value * b[i][column], 0)))
const turnX = (d) => [[1, 0, 0], [0, Math.cos(d * DEGREE), -Math.sin(d * DEGREE)], [0, Math.sin(d * DEGREE), Math.cos(d * DEGREE)]]
const turnZ = (d) => [[Math.cos(d * DEGREE), -Math.sin(d * DEGREE), 0], [Math.sin(d * DEGREE), Math.cos(d * DEGREE), 0], [0, 0, 1]]

/**
 * What a phone reports when it looks along the road at `heading`. `tilt` is 0 lying flat and 90 upright,
 * `lean` is how far it leans to one side. The angles are taken from the rotation as in the W3C text.
 */
function held(heading, tilt, lean) {
  const r = times(times(turnZ(-heading), turnX(tilt)), turnZ(lean))
  const flip = r[2][2] < 0 ? -1 : 1 // gamma stays between -90 and 90
  return {
    absolute: true,
    alpha: (Math.atan2(-flip * r[0][1], flip * r[1][1]) / DEGREE + 360) % 360,
    beta: Math.atan2(r[2][1], flip * Math.hypot(r[2][0], r[2][2])) / DEGREE,
    gamma: Math.atan2(-flip * r[2][0], flip * r[2][2]) / DEGREE,
  }
}

async function read(angles, screenAngle = 0) {
  vi.stubGlobal('DeviceOrientationEvent', class {})
  vi.stubGlobal('screen', { orientation: { angle: screenAngle } })
  const answer = readCompass()
  await Promise.resolve()
  window.dispatchEvent(Object.assign(new Event('deviceorientationabsolute'), angles))
  return answer
}
afterEach(() => vi.unstubAllGlobals())
const off = (a, b) => Math.abs(((a - b + 540) % 360) - 180)

test.each([
  ['flat', 0, 0],
  ['half up', 45, 0],
  ['upright, as for a photo', 85, 8],
  ['upright, leaning the other way', 85, -8],
  ['a bit past upright', 95, 8],
])('the direction is right with the phone %s', async (_, tilt, lean) => {
  for (const heading of [0, 80, 200, 310]) expect(off(await read(held(heading, tilt, lean)), heading)).toBeLessThan(10)
})

test('also when it is held sideways', async () => {
  for (const tilt of [10, 85]) expect(off(await read(held(120, tilt, 90), 90), 120)).toBeLessThan(10)
})
