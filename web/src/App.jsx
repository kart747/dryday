import { useEffect, useRef, useState } from 'react'
import { REFUSED_MESSAGE, localize } from './api.js'
import { startHere } from './focus.js'
import { checkPhoto } from './photoCheck.js'
import { useSteps } from './steps.js'
import CameraGuide from './CameraGuide.jsx'
import Header from './Header.jsx'
import LiveResult from './LiveResult.jsx'
import StreetCheck from './StreetCheck.jsx'

/** Checking a flood photo. One screen at a time: street, unlisted, guide, working, result. */
export default function App() {
  const [street, setStreet] = useState(null)
  const [problem, setProblem] = useState(null) // why the last photo was turned away
  const [answer, setAnswer] = useState(null) // { file, result }, always from the same photo
  const [checked, setChecked] = useState(false)
  const run = useRef(null)
  const { step: wanted, open, swap, back } = useSteps('street', () => stop())
  // The browser's Forward button can ask for an answer that is already thrown away.
  const step = !street && wanted !== 'unlisted' ? 'street' : (wanted === 'result' && !answer) || (wanted === 'working' && run.current?.signal.aborted) ? 'guide' : wanted

  useEffect(() => () => run.current?.abort(), [])

  function stop(reason = null) {
    run.current?.abort()
    setProblem(reason)
    setAnswer(null)
  }

  function backToGuide(reason = null) {
    stop(reason)
    back('guide')
  }

  async function usePhoto(file) {
    const current = new AbortController()
    run.current = current
    setChecked(false)
    open('working')
    const verdict = await checkPhoto(file)
    // A late answer must never appear next to a newer photo.
    if (current.signal.aborted) return
    if (verdict !== 'ok') return backToGuide(verdict)
    setChecked(true)
    const result = await localize(file, street.id, current.signal)
    if (current.signal.aborted) return
    setAnswer({ file, result })
    swap('result') // so Back goes to the guide, not to a photo that is done
  }

  function chooseStreet(map) {
    setStreet(map)
    stop()
    open('guide')
  }

  const toStreets = () => {
    stop()
    back('street')
  }
  const goBack = { street: undefined, unlisted: toStreets, guide: toStreets, working: () => backToGuide(), result: () => backToGuide() }[step]

  return (
    <main>
      <Header onBack={goBack} />
      {step === 'street' && <StreetCheck onChoose={chooseStreet} onUnlisted={() => open('unlisted')} />}
      {step === 'unlisted' && (
        <>
          <p ref={startHere} tabIndex={-1} role="alert" className="warning">{REFUSED_MESSAGE}</p>
          <p>DryDay only works on streets it has mapped.</p>
          <button onClick={toStreets}>Back to the streets</button>
        </>
      )}
      {step === 'guide' && street && (
        <CameraGuide street={street} problem={problem} onPhoto={usePhoto} onChangeStreet={toStreets} />
      )}
      {step === 'working' && (
        <>
          <p ref={startHere} tabIndex={-1} role="status" className="lead">{checked ? 'Finding your position' : 'Checking the photo'}</p>
          <div className="wave" aria-hidden="true" />
          <p>Stay where you are.</p>
          <button onClick={() => backToGuide()}>Cancel</button>
        </>
      )}
      {step === 'result' && (
        <>
          <LiveResult file={answer.file} result={answer.result} />
          <button className="primary" onClick={() => backToGuide()}>Check another view</button>
        </>
      )}
    </main>
  )
}
