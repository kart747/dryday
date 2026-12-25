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
          <p className="lead">Stay on dry ground and take the photo from here.</p>
          <p>DryDay marks open drains hidden under flood water, on streets mapped on a dry day.</p>
          <a className="button primary" href="#ride">Ride with drain warnings</a>
          <button onClick={() => setStep('street')}>Check my street</button>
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
