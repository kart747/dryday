import { useEffect, useRef, useState } from 'react'
import { REFUSED_MESSAGE, localize } from './api.js'
import { startHere } from './focus.js'
import { checkPhoto } from './photoCheck.js'
import { useSteps } from './steps.js'
import CameraGuide from './CameraGuide.jsx'
import Credit from './Credit.jsx'
import Header from './Header.jsx'
import LiveResult from './LiveResult.jsx'
import Samples, { getSampleFile } from './Samples.jsx'
import StreetCheck from './StreetCheck.jsx'

/** Checking a flood photo. One screen at a time: street, unlisted, guide or samples, working, result. */
export default function App() {
  const [street, setStreet] = useState(null)
  const [problem, setProblem] = useState(null) // why the last photo was turned away
  const [answer, setAnswer] = useState(null) // { file, result }, always from the same photo
  const [checked, setChecked] = useState(false)
  const [sample, setSample] = useState(null) // the sample photo that is being checked, or null for a real one
  const run = useRef(null)
  const { step: wanted, open, swap, back } = useSteps('street', () => stop())
  // The browser's Forward button can ask for an answer that is already thrown away.
  const source = sample ? 'samples' : 'guide' // where a photo comes from, and where Back goes
  const gone = (wanted === 'result' && !answer) || (wanted === 'working' && (!run.current || run.current.signal.aborted))
  const asked = gone ? source : wanted
  const step = asked === 'guide' && !street ? 'street' : asked

  useEffect(() => () => run.current?.abort(), [])

  function stop(reason = null) {
    run.current?.abort()
    setProblem(reason)
    setAnswer(null)
  }

  function backToSource(reason = null) {
    stop(reason)
    back(source)
  }

  /** `load` gives the photo, `mapId` is its street, and `from` the screen to go back to if it can't be used. */
  async function check(load, mapId, from) {
    const current = new AbortController()
    run.current = current
    setChecked(false)
    open('working')
    const file = await load().catch(() => null)
    const verdict = file ? await checkPhoto(file) : 'missing'
    // A late answer must never appear next to a newer photo.
    if (current.signal.aborted) return
    if (verdict !== 'ok') {
      stop(verdict)
      return back(from)
    }
    setChecked(true)
    const result = await localize(file, mapId, current.signal)
    if (current.signal.aborted) return
    setAnswer({ file, result })
    swap('result') // so Back goes to the guide, not to a photo that is done
  }

  function useSample(next) {
    setSample(next)
    check(() => getSampleFile(next), next.map_id, 'samples')
  }

  function chooseStreet(map) {
    setStreet(map)
    setSample(null)
    stop()
    open('guide')
  }

  const toStreets = () => {
    stop()
    back('street')
  }
  const goBack = { street: undefined, unlisted: toStreets, guide: toStreets, samples: toStreets, working: () => backToSource(), result: () => backToSource() }[step]

  return (
    <main>
      <Header onBack={goBack} />
      {step === 'street' && <StreetCheck onChoose={chooseStreet} onUnlisted={() => open('unlisted')} onSamples={() => { stop(); open('samples') }} />}
      {step === 'samples' && <Samples failed={Boolean(problem)} onChoose={useSample} />}
      {step === 'unlisted' && (
        <>
          <p ref={startHere} tabIndex={-1} role="alert" className="warning">{REFUSED_MESSAGE}</p>
          <p>DryDay only works on streets it has mapped.</p>
          <button onClick={toStreets}>Back to the streets</button>
        </>
      )}
      {step === 'guide' && street && (
        <CameraGuide street={street} problem={problem} onPhoto={(file) => check(async () => file, street.id, 'guide')} onChangeStreet={toStreets} />
      )}
      {step === 'working' && (
        <>
          <p ref={startHere} tabIndex={-1} role="status" className="lead">{checked ? 'Finding your position' : 'Checking the photo'}</p>
          <div className="wave" aria-hidden="true" />
          {!sample && <p>Stay where you are.</p>}
          <button onClick={() => backToSource()}>Cancel</button>
        </>
      )}
      {step === 'result' && (
        <>
          {sample && <p className="notice"><strong>Simulation.</strong> {sample.title}</p>}
          <LiveResult file={answer.file} result={answer.result} />
          {sample?.credit && <Credit {...sample.credit} />}
          <button className="primary" onClick={() => backToSource()}>{sample ? 'Try another sample' : 'Check another view'}</button>
        </>
      )}
    </main>
  )
}
