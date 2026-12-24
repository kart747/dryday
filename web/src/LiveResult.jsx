import { useEffect, useState } from 'react'
import { sendLooksWrong } from './api.js'
import ResultCard from './ResultCard.jsx'

/** One tap. The warning stays, and nobody is asked to go and look. */
function LooksWrong({ resultId }) {
  const [state, setState] = useState('ready') // ready, sending, sent, failed

  async function report() {
    setState('sending')
    try {
      await sendLooksWrong(resultId)
      setState('sent')
    } catch {
      setState('failed')
    }
  }

  if (state === 'sent') return <p role="status">Reported. Still don't step there.</p>
  return (
    <>
      {state === 'failed' && <p role="status">Could not send the report. Still don't step there.</p>}
      <button disabled={state === 'sending'} onClick={report}>Marker looks wrong</button>
    </>
  )
}

/** The answer to the photo the person just took. */
export default function LiveResult({ file, result }) {
  const [src, setSrc] = useState(null)

  useEffect(() => {
    const url = URL.createObjectURL(file)
    setSrc(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  if (!src) return null
  return (
    <>
      <ResultCard src={src} result={result} urgent />
      {result.status === 'located' && result.hazards.length > 0 && result.result_id && (
        <LooksWrong resultId={result.result_id} />
      )}
    </>
  )
}
