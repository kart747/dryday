/**
 * Draws the made-up street from the rider's eyes, with plain perspective and no 3D library.
 * x: metres right of the middle, y: metres above the road, z: metres along the street.
 */
const NEAR = 0.6
const SEEN_M = 130
const EYE = 1.6
const ROAD = 4.2
const WALL = 7
const FLOOD_M = 0.35
const mix = (a, b, share) => a.map((value, i) => value + (b[i] - value) * share)
const css = ([r, g, b], alpha = 1) => `rgb(${r | 0} ${g | 0} ${b | 0} / ${alpha})`
/** The same "random" number for the same place each time, so the houses stay where they are. */
const chance = (n) => {
  const x = Math.sin(n * 127.1) * 43758.5453
  return x - Math.floor(x)
}
const SHOPS = ['TAILOR', 'MILK', 'BAKERY', 'PHONE', 'PAPER', 'TEA', 'CYCLE', 'FRUIT']
const PAINT = [[196, 164, 120], [164, 178, 168], [201, 140, 112], [178, 170, 190], [210, 196, 160], [140, 160, 180]]

/**
 * camera: { x, z, lean }. wet: 0 dry to 1 raining. flood: 0 to 1, how high the water is.
 * mark: draws the outline of the drain. riding: draws the handlebar.
 */
export function drawStreet(ctx, width, height, { camera, wet, flood, dangers, mark = 0, riding = false, time, calm = false }) {
  const focal = 0.8 * Math.max(width * 0.8, height)
  const horizon = height * 0.4
  const sky = mix([168, 205, 232], [70, 79, 90], wet)
  const light = 1 - 0.45 * wet

  const see = ([x, y, z]) => [width / 2 + (focal * (x - camera.x)) / z, horizon + (focal * (EYE - y)) / z]
  /** A flat shape. What is behind the eye is cut off first. */
  function shape(corners, fill, stroke) {
    const from = corners.map(([x, y, z]) => [x, y, z - camera.z])
    const kept = []
    from.forEach((a, i) => {
      const b = from[(i + 1) % from.length]
      if (a[2] >= NEAR) kept.push(a)
      if (a[2] >= NEAR !== b[2] >= NEAR) {
        const share = (NEAR - a[2]) / (b[2] - a[2])
        kept.push(a.map((value, axis) => value + (b[axis] - value) * share))
      }
    })
    if (kept.length < 3) return
    ctx.beginPath()
    kept.map(see).forEach(([x, y]) => ctx.lineTo(x, y))
    ctx.closePath()
    if (fill) {
      ctx.fillStyle = fill
      ctx.fill()
    }
    if (stroke) {
      ctx.strokeStyle = stroke
      ctx.lineWidth = 4
      ctx.lineJoin = 'round'
      ctx.stroke()
    }
  }
  const haze = (z) => Math.min(0.92, Math.max(0, (z - camera.z) / SEEN_M) ** (wet > 0.5 ? 0.8 : 1.4))
  const tone = (colour, z, shade = 1) => css(mix(colour.map((value) => value * light * shade), sky, haze(z)))
  const flat = (x1, x2, z1, z2, y, fill, stroke) => shape([[x1, y, z1], [x2, y, z1], [x2, y, z2], [x1, y, z2]], fill, stroke)
  const side = (x, y1, y2, z1, z2, fill) => shape([[x, y1, z1], [x, y1, z2], [x, y2, z2], [x, y2, z1]], fill)
  const front = (x1, x2, y1, y2, z, fill) => shape([[x1, y1, z], [x2, y1, z], [x2, y2, z], [x1, y2, z]], fill)

  ctx.save()
  ctx.clearRect(0, 0, width, height)
  ctx.translate(width / 2, height)
  ctx.rotate(camera.lean ?? 0)
  ctx.translate(-width / 2, -height)
  const air = ctx.createLinearGradient(0, 0, 0, horizon)
  air.addColorStop(0, css(mix([96, 158, 210], [44, 51, 61], wet)))
  air.addColorStop(1, css(sky))
  ctx.fillStyle = air
  ctx.fillRect(-width, -height, width * 3, height * 3)

  const first = Math.floor(camera.z / 10)
  const end = camera.z + SEEN_M

  // The ground, in strips so that it fades into the distance.
  for (let i = first + SEEN_M / 10; i >= first - 1; i--) {
    const z = i * 10
    flat(-WALL, WALL, z, z + 10.1, 0.12, tone([150, 143, 132], z))
    flat(-ROAD, ROAD, z, z + 10.1, 0, tone([92, 93, 97], z, i % 2 ? 1 : 0.97))
    if (z < end - 40) for (const at of [0, 5]) flat(-0.07, 0.07, z + at, z + at + 2.4, 0.005, tone([225, 222, 210], z))
    const patch = chance(i + 40)
    flat(-3 + patch * 4, -1.6 + patch * 4.4, z + 2, z + 3.6, 0.003, tone([74, 75, 79], z))
  }

  const near = dangers.filter(({ z }) => z > camera.z - 3 && z < end).sort((a, b) => b.z - a.z)
  const hole = near.filter(({ kind }) => kind === 'drain').map(({ side: where, z }) => {
    const out = where === 'left' ? -1 : 1
    return { z, x1: out * 3 - 0.75, x2: out * 3 + 0.75 }
  })
  for (const { z, x1, x2 } of hole) {
    flat(x1 - 0.18, x2 + 0.18, z - 1, z + 1, 0.01, tone([176, 172, 164], z))
    flat(x1, x2, z - 0.82, z + 0.82, 0.012, '#08090a')
    shape([[x1, 0.012, z + 0.82], [x2, 0.012, z + 0.82], [x2, -0.5, z + 0.82], [x1, -0.5, z + 0.82]], '#3a342c')
    // Half of the broken lid is left.
    shape([[x1, 0.02, z + 0.82], [x1 + 0.7, 0.02, z + 0.82], [x1 + 0.35, 0.02, z + 0.25], [x1, 0.02, z + 0.1]], tone([140, 136, 128], z))
  }

  /** Walls, doors and windows of one house, or its mirror image in the water. */
  function house(i, right, mirror) {
    const seed = i * 2 + (right ? 1 : 0)
    const out = right ? 1 : -1
    const z1 = i * 10
    const z2 = z1 + 9.6 - chance(seed + 5) * 1.6
    const high = 5.5 + chance(seed) * 6
    const wall = PAINT[Math.floor(chance(seed + 9) * PAINT.length)]
    const y = (value) => (mirror ? 2 * flood * FLOOD_M - value : value)
    const x = out * WALL
    front(x, x + out * 6, y(0), y(high), z1, tone(wall, z1, 0.72))
    side(x, y(0), y(high), z1, z2, tone(wall, z1))
    side(x, y(high - 0.35), y(high), z1, z2, tone(wall, z1, 0.6))
    const lit = wet > 0.5 && chance(seed + 3) > 0.45
    for (let floor = 3.6; floor + 1.5 < high; floor += 2.6) {
      for (const at of [1.4, 4.2, 6.6]) {
        side(x - out * 0.02, y(floor), y(floor + 1.3), z1 + at, z1 + at + 1.2, lit && chance(seed + at + floor) > 0.4 ? css(mix([255, 208, 120], sky, haze(z1))) : tone([52, 60, 70], z1))
      }
    }
    side(x - out * 0.02, y(0.1), y(2.3), z1 + 1, z1 + 2.3, tone([92, 62, 44], z1))
    side(x - out * 0.02, y(0.1), y(2.3), z1 + 3.4, z1 + 7.6, lit ? css(mix([242, 196, 116], sky, haze(z1))) : tone([70, 76, 82], z1))
    const cloth = chance(seed + 7) > 0.5 ? [168, 52, 46] : [44, 88, 128]
    shape([[x, y(3.1), z1 + 3], [x, y(3.1), z1 + 8], [x - out * 1.2, y(2.5), z1 + 8], [x - out * 1.2, y(2.5), z1 + 3]], tone(cloth, z1))
    if (mirror || z1 - camera.z > 60 || z1 - camera.z < 1) return
    // The sign hangs over the pavement, facing the rider.
    front(x - out * 1.5, x - out * 0.1, 3.3, 3.95, z1 + 0.6, tone([238, 232, 214], z1))
    const [sx, sy] = see([x - out * 0.8, 3.5, z1 + 0.6 - camera.z])
    ctx.fillStyle = tone([40, 40, 44], z1)
    ctx.font = `700 ${(focal * 0.27) / (z1 + 0.6 - camera.z)}px system-ui, sans-serif`
    ctx.textAlign = 'center'
    ctx.fillText(SHOPS[Math.floor(chance(seed + 13) * SHOPS.length)], sx, sy)
  }
  const houses = (mirror) => {
    for (let i = first + SEEN_M / 10; i >= first - 1; i--) {
      house(i, false, mirror)
      house(i, true, mirror)
    }
  }
  if (flood < 0.02) houses(false)

  if (flood >= 0.02) {
    // Muddy water: an even brown, the mirrored houses in it, and moving lines.
    const level = flood * FLOOD_M
    const seeThrough = Math.min(1, flood * 4)
    flat(-WALL, WALL, camera.z - 1, end, level, css(mix([112, 88, 60], sky, 0.18), 0.97 * seeThrough))
    ctx.save()
    ctx.beginPath()
    const corners = [[-WALL, level, NEAR], [WALL, level, NEAR], [WALL, level, SEEN_M], [-WALL, level, SEEN_M]]
    corners.map(see).forEach(([x, y]) => ctx.lineTo(x, y))
    ctx.clip()
    ctx.globalAlpha = 0.2 * seeThrough
    houses(true)
    ctx.restore()
    houses(false)
    ctx.lineCap = 'round'
    const start = Math.floor(camera.z / 0.7)
    for (let i = start + 110; i > start; i--) {
      const z = i * 0.7
      const far = z - camera.z
      if (far < NEAR) continue
      for (let k = 0; k < 4; k++) {
        const drift = calm ? 0 : Math.sin(time * 0.9 + i * 1.7 + k * 2) * 0.35
        const x = -WALL + chance(i * 5 + k) * 2 * WALL + drift
        const [x1, y1] = see([x, level, far])
        const [x2] = see([Math.min(WALL, x + 0.4 + chance(i + k * 31) * 1.3), level, far])
        ctx.strokeStyle = k % 2 ? css([206, 184, 150], 0.24 * seeThrough) : css([58, 44, 30], 0.3 * seeThrough)
        ctx.lineWidth = Math.max(0.6, (focal * 0.018) / far)
        ctx.beginPath()
        ctx.moveTo(x1, y1)
        ctx.lineTo(x2, y1)
        ctx.stroke()
      }
    }
    if (wet > 0.3 && !calm) {
      for (let i = 0; i < 70; i++) {
        const age = (time * 1.6 + chance(i)) % 1
        const turn = Math.floor(time * 1.6 + chance(i))
        const far = 2 + chance(i * 3 + turn) * 22
        const [x, y] = see([-WALL + chance(i * 7 + turn) * 2 * WALL, level, far])
        const size = (focal * 0.22 * age) / far
        ctx.strokeStyle = css([228, 216, 196], 0.5 * (1 - age) * wet)
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.ellipse(x, y, size, size * Math.min(0.5, EYE / far), 0, 0, 7)
        ctx.stroke()
      }
    }
  }

  // Things that stand above the water, furthest first.
  for (const { kind, side: where, z } of near) {
    if (kind !== 'wire') continue
    const out = where === 'left' ? -1 : 1
    const x = out * 4.7
    const far = z - camera.z
    if (far < NEAR) continue
    front(x - 0.09, x + 0.09, 0, 6.5, z, tone([88, 90, 94], z))
    front(x - 0.4, x + 0.4, 0.7, 1.9, z - 0.1, tone([120, 128, 120], z))
    front(x - 0.28, x + 0.28, 0.82, 1.78, z - 0.12, '#15171a')
    const [bx, by] = see([x - 0.2, 1.2, far])
    const [wx, wy] = see([x - out * 1.1, flood * FLOOD_M, far])
    const unit = focal / far
    ctx.strokeStyle = '#111'
    ctx.lineWidth = Math.max(1, unit * 0.04)
    ctx.beginPath()
    ctx.moveTo(bx, by)
    ctx.quadraticCurveTo(bx - out * unit * 0.6, by - unit * 0.2, wx, wy)
    ctx.stroke()
    if (!calm && Math.sin(time * 9) + Math.sin(time * 23) > 0.3) {
      ctx.strokeStyle = '#fff3b0'
      ctx.lineWidth = Math.max(1, unit * 0.025)
      for (let i = 0; i < 6; i++) {
        const angle = chance(i + Math.floor(time * 12)) * Math.PI
        ctx.beginPath()
        ctx.moveTo(wx, wy)
        ctx.lineTo(wx + Math.cos(angle) * unit * 0.35, wy - Math.sin(angle) * unit * 0.35)
        ctx.stroke()
      }
    }
  }

  if (mark > 0) {
    ctx.globalAlpha = mark
    for (const { z, x1, x2 } of hole) flat(x1 - 0.35, x2 + 0.35, z - 1.2, z + 1.2, 0.03, 'rgb(179 18 29 / 0.28)', '#fff')
    ctx.globalAlpha = 1
  }

  if (wet > 0.05 && !calm) {
    ctx.strokeStyle = css([214, 224, 236], 0.34 * wet)
    ctx.lineWidth = 1.2
    ctx.beginPath()
    const drops = Math.round((width * height) / 3200)
    for (let i = 0; i < drops; i++) {
      const speed = 1.5 + chance(i) * 0.9
      const x = chance(i * 3) * width * 1.1
      const y = ((time * speed + chance(i * 11)) % 1) * height * 1.15 - 20
      const long = 14 + 20 * chance(i * 5)
      ctx.moveTo(x, y)
      ctx.lineTo(x - long * 0.14, y + long)
    }
    ctx.stroke()
  }
  ctx.restore()

  if (riding) handlebar(ctx, width, height, camera.lean ?? 0)
}

function handlebar(ctx, width, height, lean) {
  const unit = Math.min(width * 0.9, height * 1.3) / 100
  ctx.save()
  ctx.translate(width / 2, height)
  ctx.rotate(lean * 2.2)
  ctx.lineCap = 'round'
  const stroke = (colour, thick, draw) => {
    ctx.strokeStyle = colour
    ctx.lineWidth = thick * unit
    ctx.beginPath()
    draw()
    ctx.stroke()
  }
  for (const out of [-1, 1]) {
    stroke('#1a1c20', 1.1, () => { ctx.moveTo(out * 25 * unit, -9 * unit); ctx.lineTo(out * 31 * unit, -23 * unit) })
    ctx.fillStyle = '#1a1c20'
    ctx.beginPath()
    ctx.ellipse(out * 33 * unit, -26 * unit, 7 * unit, 4.4 * unit, out * 0.12, 0, 7)
    ctx.fill()
    ctx.fillStyle = '#76828e'
    ctx.beginPath()
    ctx.ellipse(out * 33 * unit, -26 * unit, 5.8 * unit, 3.4 * unit, out * 0.12, 0, 7)
    ctx.fill()
    stroke('#30343a', 2.6, () => { ctx.moveTo(0, -5 * unit); ctx.quadraticCurveTo(out * 18 * unit, -7 * unit, out * 29 * unit, -9 * unit) })
    stroke('#0c0d0f', 4.4, () => { ctx.moveTo(out * 29 * unit, -9 * unit); ctx.lineTo(out * 43 * unit, -6 * unit) })
  }
  ctx.fillStyle = '#1a1c20'
  ctx.beginPath()
  ctx.roundRect(-12 * unit, -11 * unit, 24 * unit, 20 * unit, 5 * unit)
  ctx.fill()
  // The phone in its holder. What it shows is next to the street.
  ctx.fillStyle = '#050607'
  ctx.beginPath()
  ctx.roundRect(-4.4 * unit, -20 * unit, 8.8 * unit, 16 * unit, 1.3 * unit)
  ctx.fill()
  ctx.fillStyle = '#ffc81f'
  ctx.fillRect(-3.7 * unit, -19 * unit, 7.4 * unit, 1.6 * unit)
  ctx.fillStyle = '#e8e9eb'
  ctx.fillRect(-3.7 * unit, -17.4 * unit, 7.4 * unit, 12.4 * unit)
  ctx.restore()
}
