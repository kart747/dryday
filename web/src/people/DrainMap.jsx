import { useCallback, useEffect, useRef, useState } from 'react'
import { getDrain, sendSeen } from '../api.js'
import { noServer } from '../copy.js'
import { startHere } from '../focus.js'
import Header from '../Header.jsx'
import Practice from '../Practice.jsx'
import { START } from '../practice.js'
import RideMap from '../ride/RideMap.jsx'
import { cellsAround, cellsIn } from '../ride/cells.js'
import { distance } from '../ride/geo.js'
import { whereAmI } from '../ride/gps.js'
import { kindOf } from '../ride/kinds.js'
import { loadDrains, merge } from '../ride/nearby.js'
import { getPerson } from '../ride/store.js'
import { saveList, saveMapFile } from './repairList.js'
import { whatsAppLink } from './share.js'
import '../ride/ride.css'

const BENGALURU = { lat: 12.9716, lon: 77.5946 }
const LISTED = 10
const MOST_CELLS = 60
const phones = (count) => `${count} phone${count === 1 ? '' : 's'}`
const capital = (text) => text[0].toUpperCase() + text.slice(1)
const trustText = (drain) => (drain.trust === 'confirmed' ? `Confirmed ${kindOf(drain).name}` : `${capital(kindOf(drain).name)}, reported, not confirmed`)
const metresText = (metres) => (metres < 1000 ? `${Math.round(metres / 10) * 10} m` : `${(metres / 1000).toFixed(1)} km`)

function DrainCard({ drain, onChange }) {
  const [state, setState] = useState('ready') // ready, sending, open, covered, failed, full

  async function say(open) {
    if (state === 'sending') return
    setState('sending')
    try {
      onChange(await sendSeen(drain.id, getPerson(), open))
      setState(open ? 'open' : 'covered')
    } catch (error) {
      setState(error.status === 429 ? 'full' : 'failed')
    }
  }

  return (
    <section>
      <h2 ref={(element) => element?.focus({ preventScroll: true })} tabIndex={-1}>{trustText(drain)}</h2>
      <p>
        {drain.people > 0 && `${phones(drain.people)} reported it${drain.last_seen ? `, last on ${new Date(drain.last_seen).toLocaleDateString()}` : ''}.`}
        {drain.covered > 0 && ` ${phones(drain.covered)} said it is ${kindOf(drain).gone.toLowerCase()}, not checked yet. Expect it to be there.`}
      </p>
      {state === 'open' && <p role="status">Thank you. Noted as still there.</p>}
      {state === 'covered' && <p role="status">Thank you. The warning stays until a reviewer has checked it.</p>}
      {state === 'failed' && <p role="alert">Not sent. Check your connection and try again. If it keeps failing, a reviewer may have removed this drain.</p>}
      {state === 'full' && <p role="alert">Not sent. Too many answers came from your network in the last hour. Try again later, at most an hour from now, or use another network.</p>}
      <p>Seen it today, on dry ground?</p>
      <div className="row">
        <button onClick={() => say(true)}>Still there</button>
        <button onClick={() => say(false)}>{kindOf(drain).gone}</button>
      </div>
      {!noServer() && <a className="button" href={whatsAppLink(drain)} target="_blank" rel="noreferrer">Share on WhatsApp</a>}
    </section>
  )
}

/** Every reported drain. `drainId` comes from a shared link. */
export default function DrainMap({ drainId }) {
  const [drains, setDrains] = useState(null) // null while loading, or 'failed'
  const [note, setNote] = useState(null) // in a big city, when this part of the map is not loaded
  const area = useRef(null) // what is loaded, see nearby.js
  const [here, setHere] = useState(null)
  const [chosen, setChosen] = useState(drainId ?? null)

  useEffect(() => {
    let open = true
    async function load() {
      area.current = await loadDrains(cellsAround([BENGALURU]))
      const linked = drainId && !area.current.drains.some(({ id }) => id === drainId) && (await getDrain(drainId).catch(() => null))
      if (linked) area.current = merge(area.current, { ...area.current, drains: [...area.current.drains, linked] })
      if (open) setDrains(area.current.drains)
    }
    load().catch(() => open && setDrains('failed'))
    if (!drainId && !noServer()) whereAmI().then(({ lat, lon }) => open && setHere({ lat, lon })).catch(() => {}) // the map still works
    return () => {
      open = false
    }
  }, [drainId])

  /** Only matters in a big city, where the list holds a part of the drains. */
  const look = useCallback(async (view) => {
    if (!area.current?.cells) return
    const cells = cellsIn(view, MOST_CELLS)
    if (!cells) return setNote('Zoom in to see the drains here.')
    setNote(null)
    if ([...cells].every((cell) => area.current.cells.has(cell))) return
    try {
      const more = await loadDrains(cells)
      area.current = merge(area.current, more)
      setDrains(area.current.drains)
    } catch {
      setNote('The drains in this part did not load. Move the map to try again.')
    }
  }, [])

  if (drains === null) return <main><p role="status" className="lead">Loading the drains</p></main>
  const failed = drains === 'failed'
  const list = failed ? [] : drains
  const drain = list.find(({ id }) => id === chosen)
  const from = here ?? (noServer() ? START : list[0]) ?? BENGALURU
  const nearest = list.map((one) => ({ ...one, metres: distance(from, one) })).sort((a, b) => a.metres - b.metres).slice(0, LISTED)

  return (
    <main className="people">
      <Header />
      <h2 ref={drain ? undefined : startHere} tabIndex={-1}>Drain map</h2>
      <Practice />
      {failed && <p role="alert"><strong>The drains did not load.</strong> There may be drains here that you can&rsquo;t see.</p>}
      {!failed && !list.length && <p>Nobody has reported a drain yet.</p>}
      {drainId && !drain && !failed && <p role="alert">That drain is no longer on the map. It may have been covered or filled.</p>}
      <RideMap drains={list} start={drain ?? from} zoom={list.length || here ? 16 : 12} selected={chosen} onDrain={setChosen} onView={look} />
      {note && <p role="status"><strong>{note}</strong></p>}
      <div className="legend">
        <p><span className="drain-pin confirmed" aria-hidden="true">!</span>Confirmed</p>
        <p><span className="drain-pin reported" aria-hidden="true">?</span>Reported, not confirmed</p>
        <p>A street without marks is not known to be safe.</p>
      </div>
      {drain && <DrainCard key={drain.id} drain={drain} onChange={(next) => {
        area.current = { ...area.current, drains: list.map((one) => (one.id === next.id ? next : one)) }
        setDrains(area.current.drains)
      }} />}
      <a className="button primary" href="#report">Report a danger</a>
      {list.length > 0 && !noServer() && <button onClick={() => saveList(list)}>Save these as a repair list</button>}
      {list.length > 0 && !noServer() && <button onClick={() => saveMapFile(list)}>Save these as a map file</button>}
      {list.length > 0 && !noServer() && <p>The repair list is a table for the people who repair the road, with a map link for each place. The map file (GeoJSON) is for map programs. Both have what is loaded on this map, not the photos.</p>}
      {nearest.length > 0 && (
        <section className="drain-list">
          <h2>{here ? 'Nearest to you' : 'Reported dangers'}</h2>
          {nearest.map((one) => (
            <button key={one.id} aria-pressed={one.id === chosen} onClick={() => setChosen(one.id)}>
              <strong>{trustText(one)}</strong>
              <span>{here ? `${metresText(one.metres)} away, ` : ''}{phones(one.people)}</span>
            </button>
          ))}
        </section>
      )}
    </main>
  )
}
