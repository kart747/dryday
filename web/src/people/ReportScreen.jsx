import { useEffect, useMemo, useRef, useState } from 'react'
import { sendReport } from '../api.js'
import { noServer } from '../copy.js'
import { startHere } from '../focus.js'
import Header from '../Header.jsx'
import { checkPhoto } from '../photoCheck.js'
import Practice from '../Practice.jsx'
import { START } from '../practice.js'
import RideMap from '../ride/RideMap.jsx'
import { cellOf, cellsAround } from '../ride/cells.js'
import { distance } from '../ride/geo.js'
import { POOR_M, whereAmI } from '../ride/gps.js'
import { loadDrains } from '../ride/nearby.js'
import { KINDS, kindOf } from '../ride/kinds.js'
import { getPerson, getSpots, removeSpot } from '../ride/store.js'
import AddVideo from './AddVideo.jsx'
import { readCompass } from './compass.js'
import { whatsAppLink } from './share.js'
import { shrink } from './shrink.js'
import '../ride/ride.css'

const BENGALURU = { lat: 12.9716, lon: 77.5946 }
const SAME_M = 25
const capital = (text) => text[0].toUpperCase() + text.slice(1)
let draft = null // an unsent report, so an accidental Back does not lose it. Gone when the page closes.
const PHOTO_PROBLEMS = {
  blurred: 'This photo is blurred. Take it again, or go on if the drain can be seen.',
  dark: 'This photo is dark. Take it again, or go on if the drain can be seen.',
  heic: "DryDay can't read HEIC photos. Set your camera app to save photos as JPEG.",
  unreadable: "Can't read this photo. Choose another one.",
}
const UNUSABLE = ['heic', 'unreadable']

/** The number turns dark once the step is done. */
function Step({ number, done, children }) {
  return <legend><span className={`number${done ? ' done' : ''}`}>{number}</span>{children}</legend>
}

function Photo({ file, onFile }) {
  const [problem, setProblem] = useState(null)
  const src = useMemo(() => file && URL.createObjectURL(file), [file])
  useEffect(() => () => src && URL.revokeObjectURL(src), [src])

  async function choose(event) {
    const [next] = event.target.files
    event.target.value = ''
    if (!next) return
    const verdict = await checkPhoto(next)
    setProblem(PHOTO_PROBLEMS[verdict] ?? null)
    onFile(UNUSABLE.includes(verdict) ? null : next)
  }

  return (
    <fieldset>
      <Step number={1} done={Boolean(file)}>Photo of it</Step>
      {src && <img className="preview" src={src} alt="Your photo of the drain" />}
      {problem && <p role="alert"><strong>{problem}</strong></p>}
      {/* Two buttons, because newer Android phones leave the camera out when a page asks for "an image". */}
      <div className="row">
        <label className={`button camera${file ? '' : ' primary'}`}>
          {file ? 'Take again' : 'Take a photo'}
          <input type="file" accept="image/*" capture="environment" onChange={choose} />
        </label>
        <label className="button">
          {file ? 'Choose again' : 'Choose photo'}
          <input type="file" accept="image/*" onChange={choose} />
        </label>
      </div>
      <p>Keep people and number plates out of it. Only a reviewer sees the photo, and its hidden location data is removed.</p>
    </fieldset>
  )
}

function Side({ side, onSide }) {
  const [noCompass, setNoCompass] = useState(false)

  async function choose(name) {
    const heading = await readCompass()
    setNoCompass(heading == null)
    onSide(heading == null ? null : { side: name, heading })
  }

  return (
    <fieldset className="step">
      <Step number={3} done={Boolean(side)}>Which side of the road?</Step>
      <p>Point the phone along the road, then say where the drain is. Skip this if you are not there now.</p>
      <div className="row">
        {['left', 'right'].map((name) => (
          <button key={name} type="button" aria-pressed={side?.side === name} onClick={() => choose(name)}>
            {name === 'left' ? 'On my left' : 'On my right'}
          </button>
        ))}
      </div>
      {noCompass && <p role="status">This device has no compass, so the side is left out. The report still works.</p>}
    </fieldset>
  )
}

function Sent({ drain, onMore }) {
  const isDrain = kindOf(drain) === kindOf({ kind: 'drain' }) // potholes are not looked for on flood photos
  return (
    <main className="people">
      <Header />
      <p ref={startHere} tabIndex={-1} role="status" className="lead">Reported. Thank you.</p>
      {drain.trust === 'confirmed' ? (
        <p>It is confirmed, so riders hear a warning before it.</p>
      ) : (
        <p>It is on the map as &ldquo;reported&rdquo;. Riders hear it once a reviewer confirms it, or phones on 3 different networks have reported it. So far: {drain.people} phone{drain.people === 1 ? '' : 's'}.</p>
      )}
      {noServer()
        ? <a className="button primary" href="#review">Now confirm it as the reviewer</a>
        : <a className="button primary" href={whatsAppLink(drain)} target="_blank" rel="noreferrer">Share on WhatsApp</a>}
      <a className="button" href={`#map/${drain.id}`}>See it on the map</a>
      <button onClick={onMore}>Report another one</button>
      {isDrain && !noServer() && <AddVideo drainId={drain.id} />}
    </main>
  )
}

/** Dry-day reporting. `spotId` is a place marked earlier during a ride. */
export default function ReportScreen({ spotId }) {
  const [spot, setSpot] = useState(() => getSpots().find(({ id }) => id === spotId) ?? null)
  const [kept] = useState(() => (spot ? null : draft))
  const [photo, setPhoto] = useState(kept?.photo ?? null)
  const [view, setView] = useState(spot ?? kept?.place ?? (noServer() ? START : BENGALURU)) // where the map starts
  const [place, setPlace] = useState(spot ?? kept?.place ?? (noServer() ? START : null)) // null until GPS or a person sets it
  const byHand = useRef(Boolean(kept?.place)) // then a late GPS answer must not move it
  const [accuracy, setAccuracy] = useState(spot?.accuracy ?? null)
  const [gpsFailed, setGpsFailed] = useState(false)
  const [side, setSide] = useState(kept?.side ?? null)
  const [kind, setKind] = useState(kept?.kind ?? 'drain')
  const [known, setKnown] = useState([])
  const [asked, setAsked] = useState(0) // one more: load them again
  const [same, setSame] = useState(null) // a drain id, or 'new'
  const [state, setState] = useState('ready') // ready, sending, failed, full
  const [sent, setSent] = useState(null)

  function locate() {
    setGpsFailed(false)
    byHand.current = false
    whereAmI()
      .then((fix) => {
        if (byHand.current) return
        const { lat, lon } = fix
        setView({ lat, lon })
        setAccuracy(fix.accuracy)
        // Hundreds of metres off is only good enough to open the map in the right area.
        setPlace(fix.accuracy <= POOR_M ? { lat, lon } : null)
      })
      .catch(() => setGpsFailed(true))
  }

  useEffect(() => {
    if (!spot && !kept?.place && !noServer()) locate()
    // Once, when the screen opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // The drains around the place, only used to spot doubles.
  const around = place ?? view
  const cell = cellOf(around)
  useEffect(() => {
    let open = true
    loadDrains(cellsAround([around])).then(({ drains }) => open && setKnown(drains)).catch(() => {})
    return () => {
      open = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cell, asked])

  function choose(next) {
    setKind(next)
    setSame(null) // it was asked about the other kind
  }

  function placeByHand(centre) {
    byHand.current = true
    setPlace(centre)
  }

  const unsent = useRef(null)
  // Without a photo to remind them, a person may be somewhere else by now. Then GPS sets the place again.
  const keptPlace = photo || byHand.current ? place : null
  unsent.current = !sent && !spot && (photo || kind === 'wire') ? { photo, place: keptPlace, side, kind } : null
  useEffect(() => () => {
    draft = unsent.current
  }, [])

  const near = place
    ? known.filter((drain) => kindOf(drain) === kindOf({ kind })).map((drain) => ({ ...drain, metres: distance(place, drain) })).filter(({ metres }) => metres <= SAME_M).sort((a, b) => a.metres - b.metres)
    : []
  const [closest] = near
  const answered = !closest || same === 'new' || same === closest.id
  const missing = !photo && !spot && kind !== 'wire' && !noServer() ? 'Add a photo first.' : !place ? 'Set the place on the map.' : !answered ? 'Say if it is the same drain.' : null

  async function submit() {
    if (missing || state === 'sending') return
    setState('sending')
    const sided = kindOf({ kind }).sided ? side : null
    try {
      const drain = await sendReport({
        photo: photo && (await shrink(photo)),
        lat: place.lat,
        lon: place.lon,
        side: sided?.side,
        heading: sided && sided.heading.toFixed(0),
        same_as: closest && same === closest.id ? same : null,
        person: getPerson(),
        kind,
      })
      if (spot) removeSpot(spot.id)
      setSent(drain)
      setState('ready')
    } catch (error) {
      setState(error.status === 429 ? 'full' : 'failed')
      // The answer may have been lost, or the drain removed, so look at the list again.
      setAsked(asked + 1)
    }
  }

  function again() {
    setSent(null)
    setSpot(null)
    setPhoto(null)
    setPlace(null)
    setSide(null)
    setSame(null)
    setAsked(asked + 1)
    if (noServer()) setPlace(START)
    else locate()
  }

  if (sent) return <Sent drain={sent} onMore={again} />

  return (
    <main className="people">
      <Header />
      <h2 ref={startHere} tabIndex={-1}>Report a danger on the road</h2>
      <Practice>You can leave the photo out. The cross starts on the road of the simulated ride.</Practice>
      <p><strong>Only on a dry day, and not while riding.</strong> Stand well back from the edge and out of the traffic.</p>
      <fieldset className="step">
        <legend>What is it?</legend>
        <div className="row">
          {Object.entries(KINDS).map(([name, { button }]) => (
            <button key={name} type="button" aria-pressed={kind === name} onClick={() => choose(name)}>{button}</button>
          ))}
        </div>
        {kind === 'wire' && <p role="alert"><strong>Stay far away, and don&rsquo;t touch the water near it.</strong> Call your electricity company before you report it here. This app does not tell them. You can leave the photo out.</p>}
      </fieldset>
      <Photo file={photo} onFile={setPhoto} />
      <fieldset className="step">
        <Step number={2} done={Boolean(place)}>Where is it?</Step>
        <p>Move the map until the cross is on it.</p>
        <RideMap drains={known} start={view} zoom={view === BENGALURU ? 12 : 18} onCentre={placeByHand} />
        {accuracy != null && (accuracy <= POOR_M
          ? <p>Your phone knows its place to about {Math.round(accuracy)} m, so please check the cross.</p>
          : !place && <p role="alert">GPS is too rough here, about {Math.round(accuracy)} m off. Move the map to the drain by hand.</p>)}
        {gpsFailed && <p role="alert">Your position was not found. Move the map to the drain by hand.</p>}
        <button type="button" onClick={() => { setPlace(null); locate() }}>Use my position</button>
      </fieldset>
      {closest && (
        <fieldset className="step">
          <legend>{capital(kindOf({ kind }).a)} was already reported about {Math.max(1, Math.round(closest.metres))} m from here. Is it the same one?</legend>
          <div className="row">
            <button type="button" aria-pressed={same === closest.id} onClick={() => setSame(closest.id)}>Yes, the same</button>
            <button type="button" aria-pressed={same === 'new'} onClick={() => setSame('new')}>No, another one</button>
          </div>
        </fieldset>
      )}
      {kindOf({ kind }).sided && !(closest && same === closest.id) && <Side side={side} onSide={setSide} />}
      <div className="send">
        {state === 'failed' && <p role="alert"><strong>Not sent.</strong> The server did not take it. Try again, nothing on this page is lost.</p>}
        {state === 'full' && <p role="alert"><strong>Not sent yet.</strong> Too many reports came from your network in the last hour. Keep this page open, nothing on it is lost. Send it again later, at most an hour from now, or use another network.</p>}
        {missing && <p id="missing">{missing}</p>}
        <button className="primary" aria-disabled={Boolean(missing) || state === 'sending'} aria-describedby={missing ? 'missing' : undefined} onClick={submit}>
          <strong>{state === 'sending' ? 'Sending' : 'Send the report'}</strong>
        </button>
      </div>
    </main>
  )
}
