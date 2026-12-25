import { useEffect, useState } from 'react'
import { getReviewPhoto, getReviews, sendDecision } from '../api.js'
import { startHere } from '../focus.js'
import Header from '../Header.jsx'
import { kindOf } from '../ride/kinds.js'
import RideMap from '../ride/RideMap.jsx'
import '../ride/ride.css'

function ReportPhoto({ reviewKey, name }) {
  const [src, setSrc] = useState(null)
  useEffect(() => {
    let open = true
    let url = null
    getReviewPhoto(reviewKey, name)
      .then((next) => {
        url = next
        if (open) setSrc(next)
        else URL.revokeObjectURL(next)
      })
      .catch(() => open && setSrc('failed'))
    return () => {
      open = false
      if (url) URL.revokeObjectURL(url)
    }
  }, [reviewKey, name])
  if (src === 'failed') return <p role="alert">A photo did not load.</p>
  return src && <img className="preview" src={src} alt="Reported drain" />
}

/** For the person who checks reports. The server asks for the key each time. */
export default function ReviewScreen() {
  const [key, setKey] = useState('')
  const [items, setItems] = useState(null)
  const [problem, setProblem] = useState(null)

  async function load(event) {
    event?.preventDefault()
    setProblem(null)
    try {
      setItems(await getReviews(key))
    } catch (error) {
      setProblem(/403/.test(error.message) ? 'That key is wrong, or reviewing is off on this server.' : 'The reports did not load.')
    }
  }

  async function decide(id, decision) {
    setProblem(null)
    try {
      await sendDecision(key, id, decision)
      setItems((now) => now.filter((item) => item.id !== id))
    } catch {
      setProblem('Not saved. Try again.')
    }
  }

  return (
    <main className="people">
      <Header />
      <h2 ref={startHere} tabIndex={-1}>Review reports</h2>
      {problem && <p role="alert"><strong>{problem}</strong></p>}
      {!items && (
        <form onSubmit={load} style={{ display: 'grid', gap: '1rem' }}>
          <input type="password" aria-label="Review key" placeholder="Review key" value={key} autoComplete="off" onChange={(event) => setKey(event.target.value)} />
          <button className="primary">Open the reports</button>
        </form>
      )}
      {items?.length === 0 && <p>Nothing to review.</p>}
      {items?.map((item) => (
        <section key={item.id}>
          <h2>{item.reviewed ? `Said to be ${kindOf(item).gone.toLowerCase()}` : `New report: ${kindOf(item).name}`}</h2>
          {item.photos.length ? item.photos.map((name) => <ReportPhoto key={name} reviewKey={key} name={name} />) : <p><strong>No photo.</strong> It was marked during a ride.</p>}
          <RideMap drains={[item]} start={item} zoom={18} />
          <p>{item.people} say it is there, {item.covered} say {kindOf(item).gone.toLowerCase()}. {item.side ? `Side: ${item.side}, heading ${Math.round(item.heading)}°.` : 'Side not known.'}</p>
          <button className="primary" onClick={() => decide(item.id, 'confirmed')}>{item.reviewed ? 'Still open: keep the warning' : 'Confirm: warn riders'}</button>
          <button onClick={() => decide(item.id, 'removed')}>{item.reviewed ? `${kindOf(item).gone}: remove the warning` : `Not ${kindOf(item).name === 'open drain' ? 'an open drain' : 'a deep pothole'}: remove`}</button>
        </section>
      ))}
    </main>
  )
}
