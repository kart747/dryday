import { useEffect, useMemo, useRef, useState } from 'react'
import RideMap from './RideMap.jsx'
import { followGps } from './gps.js'
import { createGuide, drainsOnRoute, warningText } from './guide.js'
import { getRoute } from './services.js'
import { simulate } from './simulate.js'
import { addSpot } from './store.js'

const REROUTE_MS = 20_000
const LOST = 'GPS signal lost. Drain warnings are paused.'
const metresText = (metres) => (metres < 15 ? 'Here' : metres < 1000 ? `${Math.round(metres / 10) * 10} m` : `${(metres / 1000).toFixed(1)} km`)
const capital = (text) => text[0].toUpperCase() + text.slice(1)

/** Which side the drains are on. Not drawn when a side is unknown, so it never points the wrong way. */
function RoadSide({ drains }) {
  const sides = new Set(drains.map(({ onSide }) => onSide))
  if (sides.has(null) || sides.has(undefined)) return null
  return (
    <svg className="road-side" viewBox="0 0 88 88" aria-hidden="true">
      <path className="lane" d="M22 0H66L80 88H8Z" />
      <path className="middle" d="M44 2V60" />
      {sides.has('left') && <g><path className="hole" d="M6 16H32V42H4Z" /><path className="bang" d="M18.5 22v9M18.5 37v.2" /></g>}
      {sides.has('right') && <g><path className="hole" d="M56 16H82L84 42H56Z" /><path className="bang" d="M69.5 22v9M69.5 37v.2" /></g>}
      <circle className="you" cx="44" cy="72" r="9" />
    </svg>
  )
}

/** Keeps the screen on, because the browser stops GPS when it goes dark. */
function useScreenOn() {
  useEffect(() => {
    let lock = null
    let open = true
    const ask = async () => {
      if (document.visibilityState !== 'visible') return
      try {
        lock = await navigator.wakeLock?.request('screen')
        if (!open) lock?.release()
      } catch {
        // The phone said no, for example with a low battery. The start screen asks to keep it on.
      }
    }
    ask()
    document.addEventListener('visibilitychange', ask)
    return () => {
      open = false
      document.removeEventListener('visibilitychange', ask)
      lock?.release?.()
    }
  }, [])
}

/** The screen during a ride. Everything on it can be missed, because it is also said. */
export default function LiveRide({ route: firstRoute, target, drains: firstDrains, voice, noVoice, simulated, onEnd }) {
  const [route, setRoute] = useState(firstRoute)
  const [drains, setDrains] = useState(firstDrains)
  const [fix, setFix] = useState(null)
  const [state, setState] = useState(null)
  const [gps, setGps] = useState(simulated ? 'ok' : 'waiting')
  const [note, setNote] = useState(null)
  const [wasHidden, setWasHidden] = useState(false)
  const player = useRef(null)
  const guide = useMemo(() => createGuide(firstRoute, firstDrains), [firstRoute, firstDrains])
  useScreenOn()

  useEffect(() => {
    let lastRoute = 0
    let open = true
    let lost = false

    function onFix(next) {
      const found = guide.update(next)
      setFix(next)
      setState(found)
      found.say.forEach(voice.say)
      if (found.offRoute && target && !simulated && Date.now() - lastRoute > REROUTE_MS) {
        lastRoute = Date.now()
        getRoute(next, target)
          .then((better) => {
            if (!open) return
            guide.setRoute(better)
            setRoute(better)
            voice.say({ text: 'New route.', urgent: false })
          })
          .catch(() => {}) // drain warnings go on without a route, and it is tried again
      }
    }

    function onState(next) {
      setGps(next)
      if (next === 'lost') voice.say({ text: LOST, urgent: true })
      if (next === 'ok' && lost) voice.say({ text: 'GPS is back. Drain warnings are on.', urgent: false })
      lost = next === 'lost'
    }

    voice.say({ text: 'Drain warnings are on. Not every drain is known.', urgent: false })
    player.current = simulated ? simulate(firstRoute, onFix) : followGps(onFix, onState)
    const hidden = () => document.visibilityState === 'hidden' && !simulated && setWasHidden(true)
    document.addEventListener('visibilitychange', hidden)
    return () => {
      open = false
      player.current.stop()
      document.removeEventListener('visibilitychange', hidden)
    }
  }, [guide, voice, simulated, target, firstRoute])

  function markHere() {
    if (simulated) return setNote('Simulated ride: nothing was saved.')
    if (!fix || gps !== 'ok') return setNote('Not saved. There is no GPS position right now.')
    const spot = addSpot(fix)
    if (!spot) return setNote('Not saved. This phone did not keep it.')
    const all = [...drains, spot]
    guide.setDrains(all)
    guide.markWarned(spot.id)
    setDrains(all)
    setNote('Saved on this phone.')
    voice.say({ text: 'Hazard saved.', urgent: false })
  }

  function skip() {
    const along = drainsOnRoute(route, drains).filter(({ trust }) => trust === 'confirmed').map((drain) => drain.along)
    const next = along.find((place) => place - 130 > state.along)
    player.current.skipTo(next ? next - 130 : Infinity)
  }

  const blind = gps !== 'ok'
  const warning = !blind && state?.warning
  const next = !blind && state?.next
  const turn = !blind && state?.turn

  return (
    <main className="ride">
      {simulated && <p className="sample-strip">Simulated ride. Made-up drains.</p>}
      {warning ? (
        <div className="ride-alert">
          <strong>{metresText(warning.metres)}</strong>
          <RoadSide drains={warning.drains} />
          <span>{warningText(warning.drains, warning.metres).replace(/ (in \d+ metres|right ahead)/, '')}</span>
        </div>
      ) : blind ? (
        <div className="ride-alert blind" role="alert">
          {gps === 'waiting' && 'Looking for GPS. No drain warnings yet.'}
          {gps === 'lost' && LOST}
          {gps === 'denied' && 'No access to your location, so there are no drain warnings. Allow it in the browser settings.'}
        </div>
      ) : (
        <div className="ride-turn">
          {turn ? <><strong>{metresText(turn.metres)}</strong><span>{capital(turn.text)}</span></> : (
            <span>{state?.arrived ? 'You have arrived' : state?.offRoute ? 'Off the route' : route ? 'Go on to the end of the route' : 'Watching for known drains'}</span>
          )}
        </div>
      )}
      <RideMap route={route} drains={drains} rider={fix} heading={state?.heading} target={target} start={fix ?? target ?? firstRoute?.points[0] ?? { lat: 12.97, lon: 77.59 }} />
      <div className="ride-panel">
        {noVoice && <p role="alert"><strong>This device has no voice.</strong> You will only see the warnings.</p>}
        {wasHidden && <p role="alert">Warnings were off while this screen was hidden. <button className="small" onClick={() => setWasHidden(false)}>OK</button></p>}
        {!blind && !warning && (
          <p>{next
            ? `Next ${next.trust === 'reported' ? 'reported drain, not confirmed' : 'known drain'}: ${metresText(next.metres)}`
            : 'No known drain ahead. This does not mean it is safe.'}</p>
        )}
        {note && <p role="status">{note}</p>}
        <button className="primary" onClick={markHere}><strong>Hazard here</strong></button>
        <div className="ride-more">
          {simulated && !state?.arrived && <button onClick={skip}>Next drain</button>}
          <button onClick={onEnd}>End ride</button>
        </div>
      </div>
    </main>
  )
}
