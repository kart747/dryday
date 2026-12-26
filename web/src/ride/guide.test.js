import { describe, expect, test, vi } from 'vitest'
import { closest, distance, measure, pointAt, turnBetween } from './geo.js'
import { createGuide, drainsOnRoute, sideFor, warningDistance } from './guide.js'
import { SPEED, fakeFix, simulate } from './simulate.js'
import sample from './sample.json'
import { warningText } from './words.js'

const HOME = { lat: 12.93, lon: 77.58 }
/** A point some metres east and north of HOME. */
const at = (east, north) => ({
  lat: HOME.lat + north / 111_195,
  lon: HOME.lon + east / (111_195 * Math.cos((HOME.lat * Math.PI) / 180)),
})
const drain = (id, east, north, more = {}) => ({ id, ...at(east, north), trust: 'confirmed', side: 'left', heading: 0, ...more })
const north = { points: [at(0, 0), at(0, 1000)], turns: [] }

/** Rides from one place to another and returns everything that was said, with where. */
function ride(guide, from, to, { speed = SPEED, accuracy = 8, start = 0, bare = false } = {}) {
  const [a, b] = [at(...from), at(...to)]
  const line = measure([a, b])
  const said = []
  let state
  let time = start
  for (let along = 0; along <= line.length; along += speed, time += 1000) {
    const { lat, lon, heading } = pointAt(line, along)
    state = guide.update({ lat, lon, accuracy, time, speed: bare ? null : speed, heading: bare ? null : heading })
    state.say.forEach((words) => said.push({ ...words, along }))
  }
  return { said, state, time }
}
const urgent = ({ said }) => said.filter((words) => words.urgent)

describe('distances', () => {
  test('are right to within a metre', () => {
    expect(distance(at(0, 0), at(30, 40))).toBeCloseTo(50, 1)
    const line = measure([at(0, 0), at(0, 100), at(100, 100)])
    expect(line.length).toBeCloseTo(200, 0)
    expect(closest(line, at(50, 90))).toMatchObject({ along: expect.closeTo(150, 0), off: expect.closeTo(10, 0) })
    expect(pointAt(line, 150).heading).toBeCloseTo(90, 0)
  })
  test('turns go the short way round', () => {
    expect(turnBetween(350, 10)).toBe(20)
    expect(turnBetween(10, 350)).toBe(-20)
  })
})

describe('the side of the road', () => {
  test('flips for someone who comes the other way', () => {
    expect(sideFor({ side: 'left', heading: 0 }, 5)).toBe('left')
    expect(sideFor({ side: 'left', heading: 0 }, 180)).toBe('right')
  })
  test('is not guessed', () => {
    expect(sideFor({ side: 'left', heading: 0 }, 90)).toBeNull()
    expect(sideFor({ side: null, heading: 0 }, 0)).toBeNull()
    expect(sideFor({ side: 'left', heading: 0 }, null)).toBeNull()
  })
})

describe('the words', () => {
  const left = { trust: 'confirmed', onSide: 'left' }
  test.each([
    [[left], 98, 'Open drain in 100 metres, on your left. Slow down, and keep away from the left edge.'],
    [[left, { ...left, onSide: 'right' }], 60, '2 open drains in 60 metres, on both sides. Slow down.'],
    [[{ ...left, onSide: null }], 60, 'Open drain in 60 metres. Slow down.'],
    [[left, { ...left, onSide: null }], 60, '2 open drains in 60 metres. Slow down.'],
    [[left], 4, 'Open drain right ahead, on your left. Slow down, and keep away from the left edge.'],
    [[{ trust: 'own', onSide: null }], 52, 'A hazard you marked in 50 metres. Slow down.'],
  ])('%j at %i m', (drains, metres, text) => expect(warningText(drains, metres)).toBe(text))
  test('a second one is not mistaken for the first', () => {
    expect(warningText([left], 90, true)).toMatch(/^Another open drain in 90 metres/)
    expect(warningText([left, left], 90, true)).toMatch(/^2 more open drains in 90 metres/)
    expect(warningText([{ trust: 'own', onSide: null }], 90, true)).toMatch(/^Another hazard you marked/)
  })
})

test('warns about 100 m ahead at 30 km/h, and earlier when faster', () => {
  expect(warningDistance(30 / 3.6)).toBeCloseTo(100)
  expect(warningDistance(60 / 3.6)).toBeCloseTo(200)
  expect(warningDistance(0)).toBe(50)
  expect(warningDistance(100)).toBe(250)
})

describe.each([['with a route', north], ['without a route', null]])('%s', (_, route) => {
  test('a drain is said once, in time, with its side', () => {
    const warnings = urgent(ride(createGuide(route, [drain('a', -4, 500)]), [0, 0], [0, 900]))
    expect(warnings).toHaveLength(1)
    expect(500 - warnings[0].along).toBeGreaterThan(85)
    expect(500 - warnings[0].along).toBeLessThanOrEqual(101)
    expect(warnings[0].text).toContain('on your left')
  })
  test('works when the phone gives no speed or direction', () => {
    const warnings = urgent(ride(createGuide(route, [drain('a', -4, 500)]), [0, 0], [0, 900], { bare: true }))
    expect(warnings).toHaveLength(1)
    expect(warnings[0].text).toContain('on your left')
  })
  test('a drain on the next road is not said', () => {
    expect(urgent(ride(createGuide(route, [drain('a', 60, 500)]), [0, 0], [0, 900]))).toEqual([])
  })
  test('a reported drain is shown and not said', () => {
    const guide = createGuide(route, [drain('a', -4, 500, { trust: 'reported' })])
    const { said, state } = ride(guide, [0, 0], [0, 450])
    expect(said.filter((words) => words.urgent)).toEqual([])
    expect(state.next.id).toBe('a')
    expect(state.warning).toBeNull()
  })
  test('drains close together get one warning', () => {
    const drains = [drain('a', -4, 500), drain('b', 4, 520, { side: 'right' })]
    const warnings = urgent(ride(createGuide(route, drains), [0, 0], [0, 900]))
    expect(warnings.map(({ text }) => text)).toEqual([expect.stringMatching(/^2 open drains .* both sides/)])
    const { state } = ride(createGuide(route, drains), [0, 0], [0, 450])
    expect(state.warning.drains.map(({ id }) => id)).toEqual(['a', 'b'])
  })
  test.each([50, 100, 200, 280])('after a U-turn %i m past a drain, it is said again on the way back', (past) => {
    const guide = createGuide(route, [drain('a', -4, 500)])
    const out = ride(guide, [0, 0], [0, 500 + past])
    const back = ride(guide, [0, 500 + past], [0, 0], { start: out.time })
    expect(urgent(out)).toHaveLength(1)
    expect(urgent(back).map(({ text }) => text)).toEqual([expect.stringContaining('on your right')])
  })
  test.each([100, 200, 280])('GPS that jumps %i m ahead for 3 seconds does not use up the warning', (jump) => {
    const guide = createGuide(route, [drain('a', -4, 500)])
    const before = ride(guide, [0, 0], [0, 200])
    const wrong = ride(guide, [0, 200 + jump], [0, 220 + jump], { start: before.time })
    const after = ride(guide, [0, 225], [0, 900], { start: wrong.time })
    expect(urgent(after)).toHaveLength(1)
    expect(500 - 225 - urgent(after)[0].along).toBeGreaterThan(80)
  })
  test('two drains 60 m apart: at 30 km/h the second is called another one, faster they are said together', () => {
    const drains = [drain('a', -4, 600), drain('b', -4, 660)]
    const texts = (speed) => urgent(ride(createGuide(route, drains), [0, 0], [0, 900], { speed })).map(({ text }) => text)
    expect(texts(SPEED)).toEqual([expect.stringMatching(/^Open drain/), expect.stringMatching(/^Another open drain/)])
    expect(texts(2 * SPEED)).toEqual([expect.stringMatching(/^2 open drains/)])
  })
  test.each([460, 520, 560])('standing at %i m while GPS drifts does not repeat it', (place) => {
    const guide = createGuide(route, [drain('a', -4, 500)])
    let { time } = ride(guide, [0, 0], [0, place])
    for (let second = 0; second < 300; second++, time += 1000) {
      const drift = [12 * Math.sin(second / 20), 12 * Math.sin(second / 13)]
      const { say } = guide.update({ ...at(drift[0], place + drift[1]), accuracy: 8, time, speed: 0, heading: null })
      expect(say.filter((words) => words.urgent)).toEqual([])
    }
  })
  test('after a stop on the way to a drain, it is said again', () => {
    const guide = createGuide(route, [drain('a', -4, 500)])
    const { time } = ride(guide, [0, 0], [0, 440])
    expect(urgent(ride(guide, [0, 440], [0, 900], { start: time + 10 * 60_000 }))).toHaveLength(1)
  })
  test('the warning stays on screen until the drain is passed', () => {
    const guide = createGuide(route, [drain('a', -4, 500)])
    expect(ride(guide, [0, 0], [0, 495]).state.warning.drains).toMatchObject([{ id: 'a' }])
    expect(ride(guide, [0, 495], [0, 560], { start: 1e6 }).state.warning).toBeNull()
  })
})

test('riding back against the route still warns, and asks for a new route', () => {
  const guide = createGuide(north, [drain('a', -4, 200)])
  const out = ride(guide, [0, 250], [0, 700])
  expect(urgent(out)).toEqual([])
  const back = ride(guide, [0, 700], [0, 0], { start: out.time })
  expect(urgent(back).map(({ text }) => text)).toEqual([expect.stringContaining('on your right')])
  expect(back.state.offRoute).toBe(true)
})

test('coming back later in the ride says the drain again, on the other side', () => {
  const guide = createGuide(null, [drain('a', -4, 500)])
  const out = ride(guide, [0, 0], [0, 900])
  const back = ride(guide, [0, 900], [0, 0], { start: out.time })
  expect(urgent(back)).toHaveLength(1)
  expect(urgent(back)[0].text).toContain('on your right')
})

test('a spot just marked is not said at once', () => {
  const guide = createGuide(null, [])
  const spot = { id: 'mine', ...at(0, 100), trust: 'own' }
  ride(guide, [0, 0], [0, 100])
  guide.setDrains([spot])
  guide.markWarned('mine', 1e6)
  expect(urgent(ride(guide, [0, 100], [0, 200], { start: 1e6 }))).toEqual([])
})

test.each([0, 15, 25, 30, 35, 40, 44, 60])('on a service road %i m beside the route, its drain is said once', (off) => {
  const guide = createGuide(north, [drain('a', off, 500)])
  expect(urgent(ride(guide, [off, 0], [off, 900]))).toHaveLength(1)
})

test('a route that uses one road out and back warns both times', () => {
  const guide = createGuide({ points: [at(0, 0), at(0, 1500), at(1, 0)], turns: [] }, [drain('a', -4, 500)])
  const out = ride(guide, [0, 0], [0, 1500])
  const back = ride(guide, [1, 1500], [1, 0], { start: out.time })
  expect([out, back].map((way) => urgent(way).map(({ text }) => text))).toEqual([
    [expect.stringContaining('on your left')],
    [expect.stringContaining('on your right')],
  ])
})

test('a drain between both directions of an out and back route is said before it is reached', () => {
  const guide = createGuide({ points: [at(0, 0), at(0, 600), at(8, 600), at(8, 0)], turns: [] }, [drain('a', 6, 500)])
  const out = ride(guide, [0, 0], [0, 600])
  const back = ride(guide, [8, 600], [8, 0], { start: out.time })
  expect(500 - urgent(out)[0].along).toBeGreaterThan(80)
  expect([out, back].map((way) => urgent(way).length)).toEqual([1, 1])
})

test('a hairpin road does not repeat a drain that is behind for a moment and still to come', () => {
  const guide = createGuide({ points: [at(0, 0), at(0, 400), at(30, 400), at(30, 0)], turns: [] }, [drain('a', 34, 355)])
  const up = ride(guide, [0, 0], [0, 400])
  const across = ride(guide, [0, 400], [30, 400], { start: up.time })
  const down = ride(guide, [30, 400], [30, 0], { start: across.time })
  expect([up, across, down].flatMap(urgent)).toHaveLength(1)
})

test('a very long ride: 2,000 drains on 100 km, every one said in time', () => {
  const drains = Array.from({ length: 2000 }, (_, i) => drain(`d${i}`, -4, 200 + i * 49))
  const guide = createGuide({ points: [at(0, 0), at(0, 100_000)], turns: [] }, drains)
  const { said } = ride(guide, [0, 0], [0, 100_000], { speed: 2 * SPEED })
  const count = said.filter((words) => words.urgent).reduce((sum, { text }) => sum + Number(/^\d+/.exec(text)?.[0] ?? 1), 0)
  expect(count).toBe(2000)
}, 30_000)

test('off the route it says so, and still warns', () => {
  const guide = createGuide(north, [drain('a', 300, 500, { heading: 0 })])
  const { said, state } = ride(guide, [300, 100], [300, 600])
  expect(state.offRoute).toBe(true)
  expect(said.filter((words) => words.urgent)).toHaveLength(1)
})

test('a road passed twice does not jump to the second time', () => {
  // Up, across and back down 15 m to the side.
  const loop = { points: [at(0, 0), at(0, 500), at(15, 500), at(15, 0)], turns: [{ along: 500, text: 'turn right' }] }
  const { state } = ride(createGuide(loop, []), [0, 0], [6, 200])
  expect(state.turn.metres).toBeGreaterThan(280)
})

test('the sample ride says the right things in order', () => {
  const { route, drains } = sample
  const line = measure(route.points)
  const guide = createGuide(route, drains)
  const said = []
  for (let along = 0; along < line.length + SPEED; along += SPEED) {
    guide.update(fakeFix(line, Math.min(along, line.length), along * 120)).say.forEach((words) => said.push({ ...words, along }))
  }
  const warnings = said.filter((words) => words.urgent)
  expect(warnings).toHaveLength(3)
  expect(warnings[0]).toMatchObject({ text: expect.stringContaining('on your left') })
  expect(warnings[1]).toMatchObject({ text: expect.stringMatching(/2 open drains.*both sides/) })
  expect(warnings[2]).toMatchObject({ text: expect.stringContaining('on your left') })
  ;[300, 600, 1350].forEach((place, i) => expect(place - warnings[i].along).toBeGreaterThan(80))
  expect(said.some(({ text }) => /turn right onto Aurobindo Marg/.test(text))).toBe(true)
  expect(said.at(-1).text).toMatch(/arrived/)
  expect(drainsOnRoute(route, drains)).toHaveLength(5)
})

test('skipping past the last drain stops at the end of the ride', () => {
  vi.useFakeTimers()
  const fixes = []
  const player = simulate(sample.route, (fix) => fixes.push(fix))
  player.skipTo(Infinity)
  vi.advanceTimersByTime(7000)
  player.stop()
  vi.useRealTimers()
  expect(Number.isFinite(fixes.at(-1).lat)).toBe(true)
  expect(distance(fixes.at(-1), sample.route.points.at(-1))).toBeLessThan(10)
})

test('the voice says what it is, and "hazards" when the kinds differ', () => {
  const at = (kind) => ({ kind, trust: 'confirmed', onSide: null })
  expect(warningText([at('pothole')], 80)).toBe('Deep pothole in 80 metres. Slow down.')
  expect(warningText([at('pothole'), at('pothole')], 80)).toMatch(/^2 deep potholes in/)
  expect(warningText([at('drain'), at('pothole')], 80)).toMatch(/^2 hazards in/)
  expect(warningText([at('pothole')], 80, true)).toMatch(/^Another deep pothole/)
  expect(warningText([at(undefined)], 80)).toMatch(/^Open drain in/)
})

test('on foot it speaks from 25 metres, not from 50, and says to walk carefully', () => {
  const step = 1 / 111_195 // one metre north
  const hole = { id: 'a', lat: 100 * step, lon: 0, trust: 'confirmed', side: null, heading: null }
  const said = (walking) => {
    const guide = createGuide(null, [hole], { walking })
    for (let metre = 0; metre < 100; metre++) {
      const { say } = guide.update({ lat: metre * step, lon: 0, accuracy: 8, speed: 1.3, heading: null, time: metre * 770 })
      if (say.length) return { left: 100 - metre, text: say[0].text }
    }
  }
  expect(said(true).left).toBeLessThanOrEqual(25)
  expect(said(true).left).toBeGreaterThan(20)
  expect(said(true).text).toMatch(/Walk carefully/)
  expect(said(false).left).toBeGreaterThan(40)
})

describe('on foot', () => {
  const hole = drain('a', -2, 100)
  /** Walks north or south at `speed`. `given` is false for a phone that does not tell its speed. */
  const walk = (guide, from, to, { start = 0, speed = 1.3, given = true } = {}) => {
    const said = []
    const way = Math.sign(to - from)
    let time = start
    for (let north = from; way * (to - north) > 0; north += way * speed, time += 1000) {
      guide.update({ ...at(0, north), accuracy: 8, speed: given ? speed : null, heading: null, time }).say.forEach(({ text }) => said.push({ text, left: Math.abs(100 - north) }))
    }
    return { said, time }
  }
  describe.each([0.7, 1.3])('at %d m/s', (speed) => {
    test.each([true, false])('it is said again after a long stop just before it (speed given: %s)', (given) => {
      const guide = createGuide(null, [hole], { walking: true })
      const { said, time } = walk(guide, 0, 80, { speed, given })
      expect(said).toHaveLength(1)
      expect(walk(guide, 80, 160, { speed, given, start: time + 180_000 }).said).toHaveLength(1)
    })
    test.each([30, 60])('it is said again after turning back %i m past it, without a side that may be wrong', (past) => {
      const guide = createGuide(null, [hole], { walking: true })
      const out = walk(guide, 0, 100 + past, { speed })
      expect(out.said.map(({ text }) => text)).toEqual([expect.stringContaining('on your left')])
      const { said } = walk(guide, 100 + past, 0, { speed, start: out.time })
      expect(said).toHaveLength(1)
      expect(said[0].left).toBeGreaterThan(8)
      expect(said[0].text).not.toMatch(/left|right edge|your right/)
    })
  })
  test('jumping GPS without a speed from the phone does not make it speak from far away, or more than twice', () => {
    const guide = createGuide(null, [hole], { walking: true })
    const noise = [0, 5, -4, 3, -6, 6, -2, 4, -5, 1]
    const said = []
    for (let second = 0; second < 120; second++) {
      const north = second * 1.3
      const fix = { ...at(noise[(second * 3) % 10], north + noise[second % 10]), accuracy: 8, speed: null, heading: null, time: second * 1000 }
      guide.update(fix).say.forEach(() => said.push(100 - north))
    }
    expect(said.length).toBeLessThanOrEqual(2)
    expect(said[0]).toBeLessThan(35)
    expect(said[0]).toBeGreaterThan(8)
  })
})

test.each([['wire', 60], ['wire', 70], ['underpass', 60]])('a %s warning is not cut off by a drain %i m further', (kind, gap) => {
  const metre = 1 / 111_195
  const at = (north, more) => ({ lat: north * metre, lon: 0, trust: 'confirmed', side: null, heading: null, ...more })
  const guide = createGuide(null, [at(300, { id: 'first', kind }), at(300 + gap, { id: 'next', kind: 'drain' })])
  const said = []
  for (let second = 0; second < 50; second++) {
    const { say } = guide.update({ ...at(second * 8.33), accuracy: 5, speed: 8.33, heading: 0, time: second * 1000 })
    say.forEach(({ text }) => said.push({ second, text }))
  }
  // Said in Hindi by Chrome, the longest one takes 8.8 s.
  expect(said[0].text).toMatch(/^2 hazards/)
  said.slice(1).forEach(({ second }, i) => expect(second - said[i].second).toBeGreaterThanOrEqual(9))
})

test.each([10, 14, 17, 20])('at %i m/s without a route, the advice about a wire is not cut off by a danger 7 s after it', (speed) => {
  const metre = 1 / 111_195
  const at = (north, more) => ({ lat: north * metre, lon: 0, trust: 'confirmed', side: null, heading: null, ...more })
  const guide = createGuide(null, [at(600, { id: 'first', kind: 'wire' }), at(600 + 7 * speed, { id: 'next', kind: 'drain' })])
  const said = []
  for (let second = 0; second * speed < 600 + 8 * speed; second++) {
    const { say } = guide.update({ ...at(second * speed), accuracy: 5, speed, heading: 0, time: second * 1000 })
    say.forEach(({ text }) => said.push(text))
  }
  expect(said).toHaveLength(1)
  expect(said[0]).toMatch(/^2 hazards/)
})

describe('the end of the simulated ride', () => {
  /** Plays the sample ride with the clock moved by hand. `skipAt`: seconds after which to jump to the end. */
  function play(skipAt) {
    vi.useFakeTimers()
    const guide = createGuide(sample.route, sample.drains)
    let state
    const player = simulate(sample.route, (fix) => (state = guide.update(fix)))
    const seconds = Math.ceil(measure(sample.route.points).length / SPEED) + 5
    for (let i = 0; i < seconds && !state.arrived; i++) {
      if (i === skipAt) player.skipTo(Infinity)
      vi.advanceTimersByTime(1000)
    }
    player.stop()
    vi.useRealTimers()
    return state
  }
  test('is reached without skipping', () => {
    expect(play()).toMatchObject({ arrived: true, offRoute: false })
  })
  test('is reached after a jump from any place, and never shown as off the route', () => {
    const seconds = Math.floor(measure(sample.route.points).length / SPEED)
    for (let at = 0; at < seconds; at += 10) expect(play(at), `jump after ${at} s`).toMatchObject({ arrived: true, offRoute: false })
  })
})
