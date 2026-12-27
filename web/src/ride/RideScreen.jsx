import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { startHere } from '../focus.js'
import Header from '../Header.jsx'
import { noServer } from '../copy.js'
import { list as practiceDrains } from '../practice.js'
import { useSteps } from '../steps.js'
import LiveRide from './LiveRide.jsx'
import RideMap from './RideMap.jsx'
import VoiceChoice from './VoiceChoice.jsx'
import { cellOf, cellsAround, placesAlong } from './cells.js'
import { whereAmI } from './gps.js'
import { drainsOnRoute } from './guide.js'
import { oldListText, useDrains } from './nearby.js'
import sample from './sample.json'
import { SCENARIOS } from './scenarios.js'
import { nameOf } from './kinds.js'
import { findPlaces, getRoute } from './services.js'
import { getHome, getLanguage, getSpots, removeSpot, setHome, setLanguage } from './store.js'
import { createVoice } from './voice.js'
import { LANGUAGES, line } from './words.js'
import './ride.css'

const BENGALURU = { lat: 12.9716, lon: 77.5946 }
const THERE_M = 30
const TOO_FAR_M = 100_000 // also keeps the phone from working through a huge route

function Summary({ route, drains }) {
  const known = drainsOnRoute(route, drains)
  const surely = known.filter(({ trust }) => trust !== 'reported')
  const sure = surely.length
  const unsure = known.length - sure
  return (
    <div className="ride-summary">
      <p className="lead">{sure ? `${sure} known ${nameOf(surely)} on this way` : 'No known dangers on this way'}</p>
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
  const [rider, setRider] = useState(null) // during a ride, a new one for each map square
  const [detour, setDetour] = useState(null) // a new route that was found during the ride
  const at = rider ?? here ?? home ?? BENGALURU
  const way = detour ?? route
  const cells = useMemo(() => cellsAround([at, ...placesAlong(way?.points ?? [])]), [at, way])
  const { list, listAt, shared, complete } = useDrains(cells, at, noServer())
  const [ride, setRide] = useState(null)
  const [noVoice, setNoVoice] = useState(false)
  const [language, pickLanguage] = useState(() => (LANGUAGES[getLanguage()] ? getLanguage() : 'en'))
  const [english, setEnglish] = useState(false) // the chosen language did not work
  // A reload during a ride ends it too.
  const [ended, setEnded] = useState(() => window.history.state?.step === 'riding')
  const { open, back } = useSteps('setup', () => finish())
  const words = useRef(null)
  const latest = useRef(0) // a slow route must not replace a newer choice
  const asked = useRef(0) // nor a slow search a newer search or choice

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
  useEffect(() => () => ride?.voice.stop(line('ended', false)), [ride])

  const drains = useMemo(() => [...shared, ...spots], [shared, spots])
  const follow = useCallback((fix) => setRider((now) => (now && cellOf(now) === cellOf(fix) ? now : { lat: fix.lat, lon: fix.lon })), [])

  async function goTo(place) {
    const mine = ++latest.current
    asked.current++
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
    const mine = ++asked.current
    setProblem(null)
    setBusy('Searching')
    try {
      const found = await findPlaces(text, here)
      if (mine !== asked.current) return
      setPlaces(found)
      if (!found.length) setProblem('Nothing found with that name.')
    } catch {
      if (mine === asked.current) setProblem('The search did not work. You can tap the map instead.')
    } finally {
      if (mine === asked.current) setBusy(null)
    }
  }

  /** Called from a tap, because phones only allow sound after one. */
  function start(options) {
    setNoVoice(false)
    setEnglish(false)
    const voice = createVoice(() => setNoVoice(true), language, () => setEnglish(true))
    voice.start()
    // Said straight from the tap, because iPhones keep a page silent otherwise.
    voice.say(line('started', false))
    setEnded(false)
    setDetour(null)
    setRide({ ...options, voice })
    open('riding')
  }

  function play(scenario) {
    const { route, path, drains, walking, list = 'ok' } = scenario
    start({ route, target: path.points.at(-1), drains, walking, list, simulated: scenario })
  }

  function chooseLanguage(next) {
    pickLanguage(next)
    setLanguage(next)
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

  if (ride) return <LiveRide drains={drains} list={list} listAt={listAt} {...ride} noVoice={noVoice} missingVoice={english && LANGUAGES[language].name} onMove={follow} onDetour={setDetour} onSpot={() => keepSpots(getSpots())} onEnd={end} />

  const tryIt = (
    <section>
      <h2>Try it from here</h2>
      <p>A short simulated ride in Bengaluru with made-up drains. Turn the sound on.{noServer() && ' Drains that you reported and confirmed in this copy are in it too.'}</p>
      <button className={noServer() ? 'primary' : ''} onClick={() => start({ route: sample.route, target: sample.route.points.at(-1), drains: noServer() ? practiceDrains() : sample.drains, list: 'ok', simulated: { path: sample.route, canSkip: true } })}>Play a simulated ride</button>
      <details className="scenarios">
        <summary>Or try one situation: on foot, GPS lost, a missed turn and more</summary>
        <p>Each takes one to three minutes. Everything in them is made up.</p>
        {SCENARIOS.map((scenario) => (
          <button key={scenario.id} className="scenario" onClick={() => play(scenario)}><strong>{scenario.title}</strong><span>{scenario.about}</span></button>
        ))}
      </details>
    </section>
  )

  return (
    <main className="ride-setup">
      <Header />
      {ended && <p role="status" className="notice"><strong>Ride ended.</strong> Drain warnings are off.</p>}
      <h2 ref={startHere} tabIndex={-1}>Ride with drain warnings</h2>
      <p>Set it before you leave. It speaks before each known danger, such as an open drain, a deep pothole or an underpass that floods, so you don't need to look at the phone.</p>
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
      {list === 'old' && <p>{oldListText(listAt)}</p>}
      {route && complete && <Summary route={route} drains={drains} />}
      {route && !complete && list !== 'none' && (
        <p role="status">{list === 'ok' || list === 'loading' ? 'Loading the drains on this way.' : 'The drains on this way did not load. It is tried again by itself.'}</p>
      )}
      {route && <button className="primary" onClick={() => start({ route, target })}><strong>Start ride</strong></button>}
      <button className={route ? '' : 'primary'} onClick={() => start({ route: null, target: null })}>Ride without a route</button>
      <button onClick={() => start({ route: null, target: null, walking: true })}>I&rsquo;m walking</button>
      <p>On foot it speaks later, from about 25 metres. GPS can be 10 metres off or more, so it can&rsquo;t say exactly where to step.</p>
      {target && !(home && home.lat === target.lat && home.lon === target.lon) && (
        <button onClick={() => (setHome(target) ? keepHome(target) : setProblem('This phone did not keep it.'))}>Save this place as Home</button>
      )}
      <p><strong>Keep this screen open.</strong> Warnings stop if you lock the phone or open another app.</p>
      <VoiceChoice language={language} onChoose={chooseLanguage} />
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
