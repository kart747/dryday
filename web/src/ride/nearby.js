/** Loads the shared drains: all of them from a small server, and only the needed squares from a big one. */
import { useEffect, useMemo, useRef, useState } from 'react'
import { getDrains } from '../api.js'
import { cellOf } from './cells.js'
import { keepDrains, lastDrains } from './store.js'

const PER_REQUEST = 200
const REFRESH_MS = 5 * 60_000
const RETRY_MS = 20_000

let tooMany = false // this server has more drains than fit in one list

/** { drains, cells }. `cells` is null when these are all drains there are. */
export async function loadDrains(cells) {
  if (!tooMany) {
    try {
      return { drains: await getDrains(), cells: null }
    } catch (error) {
      if (error.status !== 413) throw error
      tooMany = true
    }
  }
  const wanted = [...cells]
  const lists = []
  for (let i = 0; i < wanted.length; i += PER_REQUEST) lists.push(await getDrains(wanted.slice(i, i + PER_REQUEST)))
  return { drains: lists.flat(), cells: new Set(wanted) }
}

/** What was loaded before, with the new answer in place of the old one for its squares. */
export function merge(before, { drains, cells }) {
  if (!cells || !before?.cells) return { drains, cells }
  const ids = new Set(drains.map(({ id }) => id))
  const others = before.drains.filter((drain) => !cells.has(cellOf(drain)) && !ids.has(drain.id))
  return { drains: [...others, ...drains], cells: new Set([...before.cells, ...cells]) }
}

/** Shown with list "old". `at` is when it loaded, missing in lists that an older version of the app kept. */
export function oldListText(at) {
  const when = at && new Date(at).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  return `Using the drain list ${when ? `from ${when}` : 'that loaded last'}. Newer reports can be missing.`
}

const holds = (area, cells) => Boolean(area) && (!area.cells || [...cells].every((cell) => area.cells.has(cell)))

/**
 * The drains in these squares, loaded again now and then. `at` is where the person is.
 * `complete` is false while some of the squares are missing.
 * list: "loading", "ok", "old" (the last list that loaded), "failed", or "none" in the copy without a server.
 * `listAt` is when it loaded.
 */
export function useDrains(cells, at, off) {
  const [area, setArea] = useState(null)
  const [isOld, setIsOld] = useState(false)
  const [failed, setFailed] = useState(false)
  const latest = useRef({ area: null, at: 0, fromServer: false })
  const mounted = useRef(false)
  const wanted = useMemo(() => [...cells].sort().join(), [cells])

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  useEffect(() => {
    if (off) return
    const need = wanted.split(',')
    let current = true
    let timer
    function show(next, old, lost) {
      const fromServer = latest.current.fromServer || !old
      latest.current = { area: next, at: old ? 0 : next.at, fromServer }
      setArea(next)
      setIsOld(old)
      setFailed(lost)
    }
    async function load() {
      let wait = REFRESH_MS
      // The kept list warns while the new one loads, which can take the whole DRAINS_TIMEOUT_MS to fail.
      if (!latest.current.area) show(lastDrains(), true, false)
      try {
        const loaded = await loadDrains(need)
        if (!mounted.current) return
        // The list from an earlier visit is replaced, or its other squares would look just loaded.
        const next = { ...merge(latest.current.fromServer ? latest.current.area : null, loaded), at: Date.now() }
        show(next, false, false) // also when the rider is in the next square by now
        keepDrains(next)
      } catch {
        if (!mounted.current) return
        // A list that loaded minutes ago is still in use, so nothing is lost by a failed refresh.
        show(latest.current.area, true, true)
        wait = RETRY_MS
      }
      if (current) timer = setTimeout(load, wait)
    }
    const age = Date.now() - latest.current.at
    if (holds(latest.current.area, need) && age < REFRESH_MS) timer = setTimeout(load, REFRESH_MS - age)
    else load()
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [wanted, off])

  const here = holds(area, [cellOf(at)])
  const list = off ? 'none' : here ? (isOld ? 'old' : 'ok') : failed ? 'failed' : 'loading'
  return { list, listAt: area?.at, shared: area?.drains ?? NONE, complete: holds(area, cells) }
}
const NONE = []
