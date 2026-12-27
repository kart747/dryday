import { useEffect, useRef, useState } from 'react'
import RideMap from './RideMap.jsx'
import { followGps } from './gps.js'
import { createGuide, drainsOnRoute } from './guide.js'
import { oldListText } from './nearby.js'
import { getRoute } from './services.js'
import { simulate } from './simulate.js'
import { addSpot } from './store.js'
import { distance } from './geo.js'
import { nameOf } from './kinds.js'
import { LANGUAGES, line, warningText } from './words.js'

const REROUTE_MS = 20_000
const NOTE_MS = 5000
const SLOW_LIST_MS = 8000
const SAME_SPOT_M = 15
const BENGALURU = { lat: 12.9716, lon: 77.5946 }
const { gpsLost: LOST, gpsDenied: DENIED } = LANGUAGES.en.say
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

/** The screen during a ride. Everything on it can be missed, because it is also said. `simulated` is a scenario, see scenarios.js. */
export default function LiveRide({ route: firstRoute, target, drains, list = 'ok', listAt, voice, noVoice, missingVoice, simulated, walking = false, onMove, onDetour, onSpot, onUpdate, onEnd }) {
  const [route, setRoute] = useState(firstRoute)
  const [fix, setFix] = useState(null)
  const [state, setState] = useState(null)
  const [gps, setGps] = useState(simulated ? 'ok' : 'waiting')
  const [note, setNote] = useState(null)
  const [wasHidden, setWasHidden] = useState(false)
  const [over, setOver] = useState(false) // the made-up way is done
  const player = useRef(null)
  // Made once. Drains can arrive or change during the ride, without forgetting what was said.
  const [guide] = useState(() => createGuide(firstRoute, drains, { walking }))
  useScreenOn()

  useEffect(() => guide.setDrains(drains), [guide, drains])

  useEffect(() => {
    if (!note) return
    const timer = setTimeout(() => setNote(null), NOTE_MS)
    return () => clearTimeout(timer)
  }, [note])

  // Silence must never mean "the list is missing".
  const said = useRef('ok')
  useEffect(() => {
    if (list === 'loading') {
      const timer = setTimeout(() => {
        said.current = 'failed'
        voice.say(line('listSlow', true))
      }, SLOW_LIST_MS)
      return () => clearTimeout(timer)
    }
    if (list === 'failed' || list === 'none') voice.say(line(list === 'none' ? 'listNone' : 'listFailed', true))
    if (said.current === 'failed' && list === 'ok') voice.say(line('listLoaded', false))
    if (said.current === 'failed' && list === 'old') voice.say(line('listOld', false))
    said.current = list
  }, [list, voice])

  useEffect(() => {
    let lastRoute = 0
    let open = true
    let lost = false

    function onFix(next) {
      const found = guide.update(next)
      setFix(next)
      setState(found)
      if (!simulated) onMove(next)
      onUpdate?.(next, found)
      found.say.forEach(voice.say)
      if (found.offRoute && target && (!simulated || simulated.detour) && Date.now() - lastRoute > REROUTE_MS) {
        lastRoute = Date.now()
        ;(simulated ? Promise.resolve(simulated.detour) : getRoute(next, target))
          .then((better) => {
            if (!open) return
            guide.setRoute(better)
            setRoute(better)
            if (!simulated) onDetour(better)
            voice.say(line('newRoute', false))
          })
          .catch(() => {}) // drain warnings go on without a route, and it is tried again
      }
    }

    function onState(next) {
      setGps(next)
      if (next === 'hidden') {
        setWasHidden(true)
        voice.say(line('hidden', true)) // at once, because a phone may stop the page a moment later
      }
      if (next === 'lost') voice.say(line('gpsLost', true))
      if (next === 'denied') voice.say(line('gpsDenied', true))
      if (next === 'ok' && lost) voice.say(line('gpsBack', false))
      lost = next !== 'ok'
    }

    player.current = simulated ? simulate(simulated.path, onFix, { ...simulated, onState, onEnd: () => setOver(true) }) : followGps(onFix, onState)
    return () => {
      open = false
      player.current.stop()
    }
  }, [guide, voice, simulated, target, firstRoute, onMove, onDetour, onUpdate])

  function markHere() {
    if (simulated) return setNote('Simulated ride: nothing was saved.')
    if (!fix || gps !== 'ok') return setNote('Not saved. There is no GPS position right now.')
    if (drains.some((drain) => drain.trust === 'own' && distance(drain, fix) < SAME_SPOT_M)) return setNote('You already marked this spot.')
    const spot = addSpot(fix)
    if (!spot) return setNote('Not saved. This phone did not keep it.')
    guide.markWarned(spot.id, fix.time)
    onSpot()
    setNote('Saved on this phone.')
    voice.say(line('saved', false))
  }

  function skip() {
    const before = walking ? 45 : 130 // a little earlier than it speaks
    const along = drainsOnRoute(simulated.path, drains).filter(({ trust }) => trust === 'confirmed').map((drain) => drain.along)
    const next = along.find((place) => place - before > player.current.along())
    player.current.skipTo(next ? next - before : Infinity)
  }

  const blind = gps !== 'ok'
  const warning = !blind && state?.warning
  const next = !blind && state?.next
  const turn = !blind && state?.turn

  return (
    <main className="ride">
      {simulated && <p className="sample-strip">{simulated.title ? `Simulated: ${simulated.title}. Nothing here is real.` : 'Simulated ride. Made-up drains.'}</p>}
      {warning ? (
        <div className="ride-alert">
          <strong>{metresText(warning.metres)}</strong>
          <RoadSide drains={warning.drains} />
          <span>{warningText(warning.drains, warning.metres, false, walking).replace(/ (in \d+ metres|right ahead)/, '')}</span>
        </div>
      ) : blind ? (
        <div className="ride-alert blind" role="alert">
          {['waiting', 'hidden'].includes(gps) && 'Looking for GPS. No drain warnings yet.'}
          {gps === 'lost' && LOST}
          {gps === 'denied' && `${DENIED} Allow it in the browser settings.`}
        </div>
      ) : (
        <div className="ride-turn">
          {turn ? <><strong>{metresText(turn.metres)}</strong><span>{capital(turn.text)}</span></> : (
            <span>{state?.arrived ? 'You have arrived' : over ? 'The simulation is over' : state?.offRoute ? 'Off the route' : route ? 'Go on to the end of the route' : 'Watching for known dangers'}</span>
          )}
        </div>
      )}
      <RideMap route={route} drains={drains} rider={fix} heading={state?.heading} target={target} start={target ?? BENGALURU} />
      <div className="ride-panel">
        {noVoice && <p role="alert"><strong>This device has no voice.</strong> You will only see the warnings.</p>}
        {!noVoice && missingVoice && <p role="alert"><strong>No working {missingVoice} voice on this phone.</strong> You hear English.</p>}
        {wasHidden && <p role="alert">Warnings were off while this screen was hidden. <button className="small" onClick={() => setWasHidden(false)}>OK</button></p>}
        {list === 'loading' && <p role="status">Loading the drain list. No shared warnings yet.</p>}
        {list === 'failed' && <p role="alert"><strong>The drain list did not load.</strong> You only get warnings for spots you marked.</p>}
        {list === 'none' && <p role="alert"><strong>This copy has no shared drain list.</strong> You only get warnings for spots you marked.</p>}
        {list === 'old' && <p>{oldListText(listAt)}</p>}
        {!blind && !warning && (next || ['ok', 'old'].includes(list)) && (
          <p>{next
            ? `Next ${next.trust === 'own' ? 'hazard you marked' : next.trust === 'reported' ? `reported ${nameOf([next])}, not confirmed` : `known ${nameOf([next])}`}: ${metresText(next.metres)}`
            : 'No known danger ahead. This does not mean it is safe.'}</p>
        )}
        {note && <p role="status">{note}</p>}
        <button className="primary" onClick={markHere}><strong>Hazard here</strong></button>
        <div className="ride-more">
          {simulated?.canSkip && !state?.arrived && !over && <button onClick={skip}>{simulated.title ? 'Next danger' : 'Next drain'}</button>}
          <button onClick={onEnd}>End ride</button>
        </div>
      </div>
    </main>
  )
}
