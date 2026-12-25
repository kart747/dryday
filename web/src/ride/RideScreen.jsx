import { useEffect, useMemo, useRef, useState } from 'react'
import { getDrains } from '../api.js'
import { startHere } from '../focus.js'
import Header from '../Header.jsx'
import { noServer } from '../NoServer.jsx'
import { useSteps } from '../steps.js'
import LiveRide from './LiveRide.jsx'
import RideMap from './RideMap.jsx'
import { whereAmI } from './gps.js'
import { drainsOnRoute } from './guide.js'
import sample from './sample.json'
import { findPlaces, getRoute } from './services.js'
import { getHome, getSpots, keepDrains, lastDrains, removeSpot, setHome } from './store.js'
import { createVoice } from './voice.js'
import './ride.css'

const BENGALURU = { lat: 12.9716, lon: 77.5946 }
const REFRESH_MS = 5 * 60_000
const RETRY_MS = 20_000
const THERE_M = 30
const TOO_FAR_M = 100_000 // also keeps the phone from working through a huge route

/** The shared drains, loaded again now and then. list: "loading", "ok", "old" (from an earlier visit) "failed", or "none" in the copy without a server. */
function useDrains() {
  const [state, setState] = useState({ list: 'loading', shared: [] })
  useEffect(() => {
    if (noServer()) return setState({ list: 'none', shared: [] })
    let open = true
    let timer
    async function load() {
      try {
        const shared = await getDrains()
        if (!open) return
        keepDrains(shared)
        setState({ list: 'ok', shared })
        timer = setTimeout(load, REFRESH_MS)
      } catch {
        if (!open) return
        const kept = lastDrains()
        // A list that loaded minutes ago is still in use, so nothing is lost by a failed refresh.
        setState((now) => (now.list === 'ok' || now.list === 'old' ? { ...now, list: 'old' } : kept ? { list: 'old', shared: kept.drains } : { list: 'failed', shared: [] }))
        timer = setTimeout(load, RETRY_MS)
      }
    }
    load()
    return () => {
      open = false
      clearTimeout(timer)
    }
  }, [])
  return state
}

function Summary({ route, drains }) {
  const known = drainsOnRoute(route, drains)
  const sure = known.filter(({ trust }) => trust !== 'reported').length
  const unsure = known.length - sure
  return (
    <div className="ride-summary">
      <p className="lead">{sure ? `${sure} known drain${sure > 1 ? 's' : ''} on this way` : 'No known drains on this way'}</p>
      {unsure > 0 && <p>And {unsure} reported, not confirmed.</p>}
      <p>{(route.metres / 1000).toFixed(1)} km. Drains nobody has reported are not shown, so this does not mean it is safe.</p>
    </div>
  )
}

/** Set up a ride, then hand over to the live screen. */
export default function RideScreen() {
  const [here, setHere] = useState(null)
  const [target, setTarget] = useState(null)
  const [route, setRoute] = useState(null)
  const [places, setPlaces] = useState(null)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(null)
  const [home, keepHome] = useState(getHome)
  const [spots, keepSpots] = useState(getSpots)
  const { list, shared } = useDrains()
  const [ride, setRide] = useState(null)
  const [noVoice, setNoVoice] = useState(false)
  // A reload during a ride ends it too.
  const [ended, setEnded] = useState(() => window.history.state?.step === 'riding')
  const { open, back } = useSteps('setup', () => finish())
  const words = useRef(null)
  const latest = useRef(0) // a slow route must not replace a newer choice

  useEffect(() => {
    let open = true
    // Start the map here if location is already allowed. Never ask before the person does something.
    navigator.permissions
      ?.query({ name: 'geolocation' })
      .then(({ state }) => (state === 'granted' ? whereAmI() : null))
      .then((fix) => open && fix && setHere((now) => now ?? fix))
      .catch(() => {})
    return () => {
      open = false
    }
  }, [])
  useEffect(() => () => ride?.voice.stop('Ride ended. Drain warnings are off.'), [ride])

  const drains = useMemo(() => [...shared, ...spots], [shared, spots])

  async function goTo(place) {
    const mine = ++latest.current
    setTarget(place)
    setPlaces(null)
    setRoute(null)
    setProblem(null)
    setBusy('Finding the way')
    try {
      const from = await whereAmI().catch(() => Promise.reject(new Error('gps')))
      if (mine !== latest.current) return
      setHere(from)
      const found = await getRoute(from, place)
      if (mine !== latest.current) return
      if (found.metres < THERE_M) setProblem('You are already there. Choose another place.')
      else if (found.metres > TOO_FAR_M) setProblem('That is too far for one ride. Choose a place within 100 km.')
      else setRoute(found)
    } catch (error) {
      if (mine !== latest.current) return
      setProblem(
        error.message === 'gps'
          ? 'Your position was not found. Allow location for this page, then try again.'
          : 'The route did not load. You can still ride with warnings, without a route.',
      )
    } finally {
      if (mine === latest.current) setBusy(null)
    }
  }

  async function search(event) {
    event.preventDefault()
    const text = words.current.value.trim()
    if (!text) return
    setProblem(null)
    setBusy('Searching')
    try {
      const found = await findPlaces(text, here)
      setPlaces(found)
      if (!found.length) setProblem('Nothing found with that name.')
    } catch {
      setProblem('The search did not work. You can tap the map instead.')
    } finally {
      setBusy(null)
    }
  }

  /** Called from a tap, because phones only allow sound after one. */
  function start(options) {
    setNoVoice(false)
    const voice = createVoice(() => setNoVoice(true))
    voice.start()
    // Said straight from the tap, because iPhones keep a page silent otherwise.
    voice.say({ text: 'Drain warnings are on. Not every drain is known.', urgent: false })
    setEnded(false)
    setRide({ ...options, voice })
    open('riding')
  }

  /** Also when the phone's Back button is pressed by accident, so it must be noticed. */
  function finish() {
    setRide(null)
    setEnded(true)
    keepSpots(getSpots())
  }

  function end() {
    finish()
    back('setup')
  }

  if (ride) return <LiveRide drains={drains} list={list} {...ride} noVoice={noVoice} onSpot={() => keepSpots(getSpots())} onEnd={end} />

  const tryIt = (
    <section>
      <h2>Try it from here</h2>
      <p>A short simulated ride in Bengaluru with made-up drains. Turn the sound on.</p>
      <button className={noServer() ? 'primary' : ''} onClick={() => start({ route: sample.route, target: sample.route.points.at(-1), drains: sample.drains, list: 'ok', simulated: true })}>Play a simulated ride</button>
    </section>
  )

  return (
    <main className="ride-setup">
      <Header />
      {ended && <p role="status" className="notice"><strong>Ride ended.</strong> Drain warnings are off.</p>}
      <h2 ref={startHere} tabIndex={-1}>Ride with drain warnings</h2>
      <p>Set it before you leave. It speaks before each known drain, so you don't need to look at the phone.</p>
      {noServer() && tryIt}
      {noServer() && <section><h2>With your own position</h2></section>}
      <form onSubmit={search} role="search">
        <input ref={words} type="search" aria-label="Where are you going?" placeholder="Where are you going?" enterKeyHint="search" />
        <button type="submit" className="small">Search</button>
      </form>
      {home && <button onClick={() => goTo(home)}><strong>Home</strong></button>}
      {places?.map((place) => <button key={`${place.lat},${place.lon}`} className="place" onClick={() => goTo(place)}>{place.name}</button>)}
      <RideMap route={route} drains={drains} target={target} start={here ?? home ?? BENGALURU} onPick={goTo} />
      {!target && <p className="hint">Or tap the map where you are going.</p>}
      {busy && <p role="status">{busy}</p>}
      {problem && <p role="alert"><strong>{problem}</strong></p>}
      {list === 'none' && <p role="alert"><strong>This copy has no shared drain list.</strong> Only spots you marked will be spoken.</p>}
      {list === 'failed' && <p role="alert"><strong>The shared drain list did not load.</strong> Only spots you marked will be spoken. It is tried again by itself.</p>}
      {list === 'old' && <p>No connection. Using the last drain list that loaded.</p>}
      {route && ['ok', 'old'].includes(list) && <Summary route={route} drains={drains} />}
      {route && <button className="primary" onClick={() => start({ route, target })}><strong>Start ride</strong></button>}
      <button className={route ? '' : 'primary'} onClick={() => start({ route: null, target: null })}>Ride without a route</button>
      {target && !(home && home.lat === target.lat && home.lon === target.lon) && (
        <button onClick={() => (setHome(target) ? keepHome(target) : setProblem('This phone did not keep it.'))}>Save this place as Home</button>
      )}
      <p><strong>Keep this screen open.</strong> Warnings stop if you lock the phone or open another app.</p>
      {!noServer() && tryIt}
      {spots.length > 0 && (
        <section>
          <h2>Spots you marked</h2>
          {spots.map((spot) => (
            <p key={spot.id} className="spot">
              {new Date(spot.at).toLocaleString()}
              <a className="button small" href={`#report/${spot.id}`}>Report</a>
              <button className="small" onClick={() => removeSpot(spot.id) && keepSpots(getSpots())}>Remove</button>
            </p>
          ))}
          <p>Only on this phone. Report them, so other people are warned too.</p>
        </section>
      )}
      <p className="credit">Your start and destination go to the free OpenStreetMap search and route services. Your position during the ride stays on the phone, except to load the map and to find a new route.</p>
    </main>
  )
}
