import { useEffect, useState } from 'react'
import { getDrains, sendSeen } from '../api.js'
import { startHere } from '../focus.js'
import Header from '../Header.jsx'
import RideMap from '../ride/RideMap.jsx'
import { distance } from '../ride/geo.js'
import { whereAmI } from '../ride/gps.js'
import { getPerson } from '../ride/store.js'
import { whatsAppLink } from './share.js'
import '../ride/ride.css'

const BENGALURU = { lat: 12.9716, lon: 77.5946 }
const LISTED = 10
const phones = (count) => `${count} phone${count === 1 ? '' : 's'}`
const trustText = ({ trust }) => (trust === 'confirmed' ? 'Confirmed open drain' : 'Reported, not confirmed')
const metresText = (metres) => (metres < 1000 ? `${Math.round(metres / 10) * 10} m` : `${(metres / 1000).toFixed(1)} km`)

function DrainCard({ drain, onChange }) {
  const [state, setState] = useState('ready') // ready, sending, open, covered, failed

  async function say(open) {
    if (state === 'sending') return
    setState('sending')
    try {
      onChange(await sendSeen(drain.id, getPerson(), open))
      setState(open ? 'open' : 'covered')
    } catch {
      setState('failed')
    }
  }

  return (
    <section>
      <h2 ref={(element) => element?.focus({ preventScroll: true })} tabIndex={-1}>{trustText(drain)}</h2>
      <p>
        {drain.people > 0 && `${phones(drain.people)} reported it open${drain.last_seen ? `, last on ${new Date(drain.last_seen).toLocaleDateString()}` : ''}.`}
        {drain.covered > 0 && ` ${phones(drain.covered)} said it is covered now, not checked yet. Treat it as open.`}
      </p>
      {state === 'open' && <p role="status">Thank you. Noted as still open.</p>}
      {state === 'covered' && <p role="status">Thank you. The warning stays until a reviewer has checked it.</p>}
      {state === 'failed' && <p role="alert">Not sent. Check your connection and try again. If it keeps failing, a reviewer may have removed this drain.</p>}
      <p>Seen it today, on dry ground?</p>
      <div className="row">
        <button onClick={() => say(true)}>Still open</button>
        <button onClick={() => say(false)}>Covered now</button>
      </div>
      <a className="button" href={whatsAppLink(drain)} target="_blank" rel="noreferrer">Share on WhatsApp</a>
    </section>
  )
}

/** Every reported drain. `drainId` comes from a shared link. */
export default function DrainMap({ drainId }) {
  const [drains, setDrains] = useState(null) // null while loading, or 'failed'
  const [here, setHere] = useState(null)
  const [chosen, setChosen] = useState(drainId ?? null)

  useEffect(() => {
    let open = true
    getDrains().then((list) => open && setDrains(list)).catch(() => open && setDrains('failed'))
    if (!drainId) whereAmI().then(({ lat, lon }) => open && setHere({ lat, lon })).catch(() => {}) // the map still works
    return () => {
      open = false
    }
  }, [drainId])

  if (drains === null) return <main><p role="status" className="lead">Loading the drains</p></main>
  const failed = drains === 'failed'
  const list = failed ? [] : drains
  const drain = list.find(({ id }) => id === chosen)
  const from = here ?? list[0] ?? BENGALURU
  const nearest = list.map((one) => ({ ...one, metres: distance(from, one) })).sort((a, b) => a.metres - b.metres).slice(0, LISTED)

  return (
    <main className="people">
      <Header />
      <h2 ref={drain ? undefined : startHere} tabIndex={-1}>Drain map</h2>
      {failed && <p role="alert"><strong>The drains did not load.</strong> There may be drains here that you can&rsquo;t see.</p>}
      {!failed && !list.length && <p>Nobody has reported a drain yet.</p>}
      {drainId && !drain && !failed && <p role="alert">That drain is no longer on the map. It may have been covered.</p>}
      <RideMap drains={list} start={drain ?? from} zoom={list.length || here ? 16 : 12} selected={chosen} onDrain={setChosen} />
      <div className="legend">
        <p><span className="drain-pin confirmed" aria-hidden="true">!</span>Confirmed open drain</p>
        <p><span className="drain-pin reported" aria-hidden="true">?</span>Reported, not confirmed</p>
        <p>A street without marks is not known to be safe.</p>
      </div>
      {drain && <DrainCard key={drain.id} drain={drain} onChange={(next) => setDrains(list.map((one) => (one.id === next.id ? next : one)))} />}
      <a className="button primary" href="#report">Report an open drain</a>
      {nearest.length > 0 && (
        <section className="drain-list">
          <h2>{here ? 'Nearest to you' : 'Drains'}</h2>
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
