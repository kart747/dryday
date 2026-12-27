import { useCallback, useEffect, useRef, useState } from 'react'
import Icon from '../icons.jsx'
import { MarkedPhoto } from '../ResultCard.jsx'
import LiveRide from '../ride/LiveRide.jsx'
import '../ride/ride.css'
import { SPEED } from '../ride/simulate.js'
import { createVoice } from '../ride/voice.js'
import { line as words } from '../ride/words.js'
import { useSaved } from '../saved.js'
import './demo.css'
import { CAPTIONS, CHAPTERS, DRAIN, PLACES, RIDE } from './story.js'
import { drawStreet } from './street.js'

const LANE = -1.2 // riding on the left
const AWAY = { left: 0.9, right: -2.4 }
const LOOK_FROM = 5.5 // metres before the drain
const AFTER_ARRIVING_MS = 5500 // the last sentence takes that long
const ease = (share) => {
  const x = Math.min(1, Math.max(0, share))
  return x * x * (3 - 2 * x)
}

/** What the street looks like this many seconds into a chapter. The ride itself comes from its GPS fixes. */
function viewOf(chapter, seconds, ride) {
  const still = { x: LANE - 0.6, z: DRAIN.z - LOOK_FROM }
  if (chapter === 'dry') return { camera: { ...still, z: DRAIN.z - 15 + (15 - LOOK_FROM) * ease(seconds / 6) }, wet: 0, flood: 0 }
  if (chapter === 'rain') return { camera: still, wet: ease(seconds / 2.5), flood: ease((seconds - 1.5) / 5) }
  if (chapter === 'reveal') return { camera: still, wet: 1 - 0.6 * ease((seconds - 4) / 3), flood: 1 - ease((seconds - 3) / 3.5), mark: ease((seconds - 6) / 1) }
  if (chapter === 'start') return { camera: still, wet: 1, flood: 1 }
  return { camera: { x: ride.x, z: ride.z, lean: ride.lean }, wet: 1, flood: 1, riding: chapter === 'ride' }
}

function Street({ chapter, ride }) {
  const canvas = useRef(null)
  useEffect(() => {
    const ctx = canvas.current.getContext('2d')
    if (!ctx) return
    const calm = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    const began = performance.now()
    let last = began
    let frame
    function draw(now) {
      const { clientWidth: width, clientHeight: height } = canvas.current
      const sharp = Math.min(2, window.devicePixelRatio || 1)
      if (canvas.current.width !== Math.round(width * sharp) || canvas.current.height !== Math.round(height * sharp)) {
        canvas.current.width = Math.round(width * sharp)
        canvas.current.height = Math.round(height * sharp)
      }
      ctx.setTransform(sharp, 0, 0, sharp, 0, 0)
      const at = ride.current
      const passed = Math.min(0.1, (now - last) / 1000)
      last = now
      // Between two fixes the rider goes on at the same speed.
      at.z = at.along + Math.min(1, (Date.now() - at.time) / 1000) * at.speed
      const move = ((at.wanted - at.x) * passed) / 0.9
      at.x += move
      at.lean = calm ? 0 : Math.max(-0.05, Math.min(0.05, passed ? (move / passed) * 0.03 : 0))
      drawStreet(ctx, width, height, { ...viewOf(chapter, (now - began) / 1000, at), dangers: PLACES, time: now / 1000, calm })
      frame = requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [chapter, ride])
  return <canvas ref={canvas} className="demo-street" role="img" aria-label="A drawn street from the eyes of a rider" />
}

/** The phone before the ride. A short version of the report and review screens. */
function ReportPhone({ beat, rain }) {
  return (
    <div className="demo-card">
      <h2>{rain ? 'Drain map' : 'Report a danger'}</h2>
      <p><Icon name="report" /> <strong>Open drain</strong>, on the left side of the road</p>
      <ol>
        <li className="on">Seen on a dry day</li>
        <li className={rain || beat >= 1 ? 'on' : ''}>Reported</li>
        <li className={rain || beat >= 2 ? 'on' : ''}>Confirmed by a reviewer</li>
      </ol>
      {(rain || beat >= 2) && <p role="status" className="demo-done">Riders will be warned.</p>}
    </div>
  )
}

/** The answers are real ones from the photo check, saved with their drawn pictures. */
function answersIn(saved) {
  if (!Array.isArray(saved)) return null
  const found = saved.find(({ dry, result }) => dry && result.status === 'located')
  const refused = saved.find(({ result }) => result.status === 'refused')
  return found && refused ? { found, refused } : null
}

export default function DemoScreen() {
  const [at, setAt] = useState(null) // the chapter number, null before the first tap
  const [run, setRun] = useState(0) // a chapter that is played again starts from its beginning
  const [beat, setBeat] = useState(0)
  const [place, setPlace] = useState('before')
  const [voice, setVoice] = useState(null)
  const [noVoice, setNoVoice] = useState(false)
  const ride = useRef({ along: 0, time: 0, speed: 0, x: LANE, z: 0, wanted: LANE, lean: 0 })
  const arriving = useRef(null)
  const answers = answersIn(useSaved())
  const chapter = CHAPTERS[at]
  const id = chapter?.id ?? 'start'

  const go = useCallback((next) => {
    clearTimeout(arriving.current)
    arriving.current = null
    ride.current = { along: 0, time: Date.now(), speed: 0, x: LANE, z: 0, wanted: LANE, lean: 0 }
    setBeat(0)
    setPlace('before')
    setAt(next)
    setRun((count) => count + 1)
  }, [])

  /** Called from a tap, because phones only allow sound after one. */
  function play(next) {
    voice?.stop()
    setNoVoice(false)
    const fresh = createVoice(() => setNoVoice(true))
    fresh.start()
    setVoice(fresh)
    go(next)
  }
  useEffect(() => () => voice?.stop(), [voice])
  useEffect(() => () => clearTimeout(arriving.current), [])

  useEffect(() => {
    if (!chapter) return
    if (chapter.id === 'ride') voice.say(words('started', false))
    const timers = chapter.beats.map((seconds, i) => setTimeout(() => setBeat(i + 1), seconds * 1000))
    if (chapter.seconds) timers.push(setTimeout(() => go(at + 1), chapter.seconds * 1000))
    return () => timers.forEach(clearTimeout)
  }, [chapter, at, run, voice, go])

  /** The drawing follows the same fixes and the same warnings as the ride screen. */
  const follow = useCallback((fix, found) => {
    const now = ride.current
    now.along = fix.along
    now.time = Date.now()
    now.speed = fix.speed ? SPEED : 0
    const [first] = found.warning?.drains ?? []
    if (first) {
      now.wanted = AWAY[first.onSide] ?? LANE
      setPlace(first.kind)
    } else {
      now.wanted = LANE
      setPlace(PLACES.every(({ z }) => z < fix.along) ? 'after' : fix.along > DRAIN.z ? 'between' : 'before')
    }
    if (found.arrived && !arriving.current) arriving.current = setTimeout(() => go(CHAPTERS.findIndex((one) => one.id === 'ride') + 1), AFTER_ARRIVING_MS)
  }, [go])
  const leaveRide = useCallback(() => go(CHAPTERS.findIndex((one) => one.id === 'ride') + 1), [go])

  const photo = id === 'photo' && answers && (beat === 2 ? answers.refused : answers.found)
  const caption = !chapter ? null : id === 'ride' ? CAPTIONS.ride[place] : CAPTIONS[id][Math.min(beat, CAPTIONS[id].length - 1)]

  return (
    <div className={chapter ? 'demo' : 'demo waiting'}>
      <p className="demo-strip"><strong>Simulation.</strong> Drawn street, made-up dangers. <a href="#">Close</a></p>
      <div className="demo-stage">
        {photo ? (
          <div className="demo-photo"><MarkedPhoto key={photo.photo} src={`saved/${beat === 1 ? photo.dry : photo.photo}`} size={[photo.width, photo.height]} hazards={photo.result.hazards} plain /></div>
        ) : <Street key={run} chapter={id} ride={ride} />}
        {!chapter && (
          <div className="demo-start">
            <h1>Can you see the open drain?</h1>
            <p>Neither can a rider. This is how DryDay warns them. Two minutes, turn the sound on.</p>
            <button className="primary" onClick={() => play(0)}><strong>Play the demo</strong></button>
          </div>
        )}
        {caption && <p className="demo-caption" role="status">{caption}</p>}
      </div>
      {chapter && <div className="demo-phone">
        {id === 'ride' ? <LiveRide key={run} {...RIDE} voice={voice} noVoice={noVoice} onUpdate={follow} onEnd={leaveRide} />
          : id === 'photo' ? (
            <div className="demo-card">
              <h2>Flood photo check</h2>
              {photo ? <p className="warning">{photo.result.message}</p> : <p>The saved answers did not load.</p>}
              {photo?.result.hazards.map((hazard) => <p key={hazard.id} className="where">{hazard.direction}</p>)}
              <p>A real answer of our models and safety checks, for a street drawn by a computer.</p>
            </div>
          ) : id === 'limits' ? (
            <div className="demo-card">
              <h2>What we don&rsquo;t know yet</h2>
              <ul>
                <li>Not tested on a real ride or in a real flood.</li>
                <li>It only knows what people reported.</li>
                <li>It never says that a road is safe.</li>
              </ul>
              <button className="primary" onClick={() => play(0)}>Play it again</button>
              <a className="button" href="#ride">Try it yourself</a>
            </div>
          ) : <ReportPhone beat={beat} rain={id !== 'dry'} />}
      </div>}
      <nav className="demo-chapters" aria-label="Parts of the demo">
        {CHAPTERS.map(({ id: each, name }, i) => <button key={each} className="small" aria-current={i === at ? 'step' : undefined} onClick={() => play(i)}>{name}</button>)}
      </nav>
    </div>
  )
}
