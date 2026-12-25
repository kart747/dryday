import { useEffect, useRef, useState } from 'react'
import { getDrains } from '../api.js'
import { startHere } from '../focus.js'
import Header from '../Header.jsx'
import { useSteps } from '../steps.js'
import LiveRide from './LiveRide.jsx'
import RideMap from './RideMap.jsx'
import { whereAmI } from './gps.js'
import { drainsOnRoute } from './guide.js'
import sample from './sample.json'
import { findPlaces, getRoute } from './services.js'
import { getHome, getSpots, removeSpot, setHome } from './store.js'
import { createVoice } from './voice.js'
import './ride.css'

const BENGALURU = { lat: 12.9716, lon: 77.5946 }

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
  const [shared, setShared] = useState([])
  const [sharedFailed, setSharedFailed] = useState(false)
  const [ride, setRide] = useState(null)
  const [noVoice, setNoVoice] = useState(false)
  const [ended, setEnded] = useState(false)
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
    getDrains().then((list) => open && setShared(list)).catch(() => open && setSharedFailed(true))
    return () => {
      open = false
    }
  }, [])
  useEffect(() => () => ride?.voice.stop('Ride ended. Drain warnings are off.'), [ride])

  const drains = [...shared, ...spots]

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
      if (mine === latest.current) setRoute(found)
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

  if (ride) return <LiveRide {...ride} noVoice={noVoice} onEnd={end} />

  return (
    <main className="ride-setup">
      <Header />
      {ended && <p role="status" className="notice"><strong>Ride ended.</strong> Drain warnings are off.</p>}
      <h2 ref={startHere} tabIndex={-1}>Ride with drain warnings</h2>
      <p>Set it before you leave. It speaks before each known drain, so you don't need to look at the phone.</p>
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
      {sharedFailed && <p role="alert">The shared drain list did not load. Only spots you marked will be spoken.</p>}
      {route && <Summary route={route} drains={drains} />}
      {route && <button className="primary" onClick={() => start({ route, target, drains })}><strong>Start ride</strong></button>}
      <button className={route ? '' : 'primary'} onClick={() => start({ route: null, target: null, drains })}>Ride without a route</button>
      {target && !(home && home.lat === target.lat && home.lon === target.lon) && (
        <button onClick={() => (setHome(target) ? keepHome(target) : setProblem('This phone did not keep it.'))}>Save this place as Home</button>
      )}
      <p><strong>Keep this screen open.</strong> Warnings stop if you lock the phone or open another app.</p>
      <section>
        <h2>Try it from here</h2>
        <p>A short simulated ride in Bengaluru with made-up drains. Turn the sound on.</p>
        <button onClick={() => start({ route: sample.route, target: sample.route.points.at(-1), drains: sample.drains, simulated: true })}>Play a simulated ride</button>
      </section>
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
