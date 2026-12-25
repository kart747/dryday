import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { cellOf, cellsAround, cellsIn, placesAlong } from './cells.js'

const HERE = { lat: 12.934, lon: 77.584 }
const north = (metres) => ({ lat: HERE.lat + metres / 111_195, lon: HERE.lon })
const drain = (id, place) => ({ id, ...place, trust: 'confirmed' })

describe('squares', () => {
  test('around a place there is at least 1 km in every direction', () => {
    const cells = cellsAround([HERE])
    expect(cells.size).toBe(9)
    for (const place of [north(1000), north(-1000), { ...HERE, lon: HERE.lon + 0.0092 }, { ...HERE, lon: HERE.lon - 0.0092 }]) {
      expect(cells.has(cellOf(place))).toBe(true)
    }
  })

  test('a long straight road has no gap', () => {
    const cells = cellsAround(placesAlong([HERE, north(20_000)]))
    for (let metres = 0; metres <= 20_000; metres += 100) expect(cells.has(cellOf(north(metres)))).toBe(true)
  })

  test('south and west of zero, and a view that is too big', () => {
    expect(cellOf({ lat: -0.001, lon: -0.001 })).toBe('-1_-1')
    expect(cellsIn({ south: 12.93, west: 77.58, north: 12.945, east: 77.585 }, 60).size).toBe(2)
    expect(cellsIn({ south: 12, west: 77, north: 13, east: 78 }, 60)).toBeNull()
  })
})

describe('a city with too many drains for one list', () => {
  let nearby, everything, online, asked
  beforeEach(async () => {
    vi.resetModules() // it remembers that the server is a big one
    localStorage.clear()
    nearby = await import('./nearby.js')
    everything = [drain('near', north(300)), drain('far', north(5000))]
    online = true
    asked = []
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      if (!online) throw new Error('offline')
      const cells = new URL(url, 'http://x').searchParams.get('cells')?.split(',')
      asked.push(cells)
      if (!cells) return new Response('{}', { status: 413 })
      return new Response(JSON.stringify(everything.filter((one) => cells.includes(cellOf(one)))))
    }))
  })
  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })
  const ride = (place) => renderHook(({ at, cells }) => nearby.useDrains(cells, at, false), { initialProps: { at: place, cells: cellsAround([place]) } })
  const settle = () => act(async () => new Promise((done) => setTimeout(done, 20)))
  const move = async (hook, place) => {
    hook.rerender({ at: place, cells: cellsAround([place]) })
    await settle()
  }
  const ids = ({ result }) => result.current.shared.map(({ id }) => id).sort()

  test('the drains ahead arrive before the rider does', async () => {
    const hook = ride(HERE)
    expect(hook.result.current.list).toBe('loading')
    await settle()
    expect([ids(hook), hook.result.current.list]).toEqual([['near'], 'ok'])
    await move(hook, north(3900)) // the far drain is still 1.1 km away
    expect(ids(hook)).toEqual(['far', 'near'])
    expect(asked.filter((cells) => !cells)).toHaveLength(1) // the whole list is only tried once
  })

  test('without a connection, a place that was never loaded does not count as known', async () => {
    const hook = ride(HERE)
    await settle()
    online = false
    await move(hook, north(900)) // the next square, already loaded
    expect(hook.result.current.list).toBe('old')
    await move(hook, north(9000))
    expect([hook.result.current.list, hook.result.current.complete]).toEqual(['failed', false])
    // The same after a restart of the app, from what the phone kept.
    hook.unmount()
    const again = ride(HERE)
    await settle()
    expect([again.result.current.list, ids(again)]).toEqual(['old', ['near']])
  })

  test('the list from the last visit warns while the new one is still loading, and says its age', async () => {
    const before = Date.now()
    const hook = ride(HERE)
    await settle()
    hook.unmount()
    let answer
    fetch.mockImplementation(() => new Promise((resolve) => (answer = resolve)))
    const again = ride(HERE)
    await settle()
    expect([again.result.current.list, ids(again)]).toEqual(['old', ['near']])
    expect(again.result.current.listAt).toBeGreaterThanOrEqual(before)
    answer(new Response(JSON.stringify([])))
    await settle()
    expect([again.result.current.list, ids(again)]).toEqual(['ok', []])
  })

  test('squares from the last visit do not look just loaded', async () => {
    const hook = ride(north(5000))
    await settle()
    hook.unmount()
    const again = ride(HERE)
    expect(again.result.current.list).toBe('loading') // the kept list is about another place
    await settle()
    online = false
    await move(again, north(5000))
    expect(again.result.current.list).toBe('failed')
  })

  test('a list that an older version of the app kept has no age', () => {
    expect(nearby.oldListText(undefined)).toBe('Using the drain list that loaded last. Newer reports can be missing.')
    expect(nearby.oldListText(new Date(2026, 11, 25, 18, 40).getTime())).toMatch(/^Using the drain list from .*25.*40/)
  })

  test('a drain that a reviewer removed is gone after the next load', async () => {
    const before = await nearby.loadDrains(cellsAround([HERE]))
    everything = []
    expect(nearby.merge(before, await nearby.loadDrains(cellsAround([HERE]))).drains).toEqual([])
  })
})
