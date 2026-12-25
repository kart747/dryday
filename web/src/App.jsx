import { useEffect, useRef, useState } from 'react'
import { REFUSED_MESSAGE, localize } from './api.js'
import { startHere } from './focus.js'
import { checkPhoto } from './photoCheck.js'
import CameraGuide from './CameraGuide.jsx'
import LiveResult from './LiveResult.jsx'
import StreetCheck from './StreetCheck.jsx'

/** One screen at a time: home, street, unlisted, guide, working, result. */
export default function App() {
  const [step, setStep] = useState('home')
  const [street, setStreet] = useState(null)
  const [problem, setProblem] = useState(null) // why the last photo was turned away
  const [answer, setAnswer] = useState(null) // { file, result }, always from the same photo
  const [checked, setChecked] = useState(false)
  const run = useRef(null)

  useEffect(() => () => run.current?.abort(), [])

  function openGuide(reason = null) {
    run.current?.abort()
    setProblem(reason)
    setAnswer(null)
    setStep('guide')
  }

  async function usePhoto(file) {
    const current = new AbortController()
    run.current = current
    setChecked(false)
    setStep('working')
    const verdict = await checkPhoto(file)
    // A late answer must never appear next to a newer photo.
    if (current.signal.aborted) return
    if (verdict !== 'ok') return openGuide(verdict)
    setChecked(true)
    const result = await localize(file, street.id, current.signal)
    if (current.signal.aborted) return
    setAnswer({ file, result })
    setStep('result')
  }

  function chooseStreet(map) {
    setStreet(map)
    openGuide()
  }

  return (
    <main>
      <h1>DryDay</h1>
      {step === 'home' && (
        <>
          <p className="lead">Know where the open drains are, before the water hides them.</p>
          <a className="button choice primary" href="#ride"><strong>Ride with warnings</strong><span>It speaks before each known drain on your way.</span></a>
          <a className="button choice" href="#report"><strong>Report a drain</strong><span>On a dry day. One photo and a place on the map.</span></a>
          <a className="button choice" href="#map"><strong>Drain map</strong><span>See what is reported near you, and say if it is still open.</span></a>
          <button className="choice" aria-label="Check a flood photo" onClick={() => setStep('street')}><strong>Check a flood photo</strong><span>On foot at the water? Stay on dry ground. Works on streets that are mapped.</span></button>
          <a href="#saved">See saved results</a>
        </>
      )}
      {step === 'street' && <StreetCheck onChoose={chooseStreet} onUnlisted={() => setStep('unlisted')} />}
      {step === 'unlisted' && (
        <>
          <p ref={startHere} tabIndex={-1} role="alert" className="warning">{REFUSED_MESSAGE}</p>
          <p>DryDay only works on streets it has mapped.</p>
          <button onClick={() => setStep('street')}>Back to the streets</button>
        </>
      )}
      {step === 'guide' && (
        <CameraGuide street={street} problem={problem} onPhoto={usePhoto} onChangeStreet={() => setStep('street')} />
      )}
      {step === 'working' && (
        <>
          <p ref={startHere} tabIndex={-1} role="status" className="lead">{checked ? 'Finding your position' : 'Checking the photo'}</p>
          <p>Stay where you are.</p>
          <button onClick={() => openGuide()}>Cancel</button>
        </>
      )}
      {step === 'result' && (
        <>
          <LiveResult file={answer.file} result={answer.result} />
          <button className="primary" onClick={() => openGuide()}>Check another view</button>
        </>
      )}
    </main>
  )
}
