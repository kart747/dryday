import { useEffect, useState } from 'react'
import { deleteVideo, getReviewPhoto, getReviews, sendDecision } from '../api.js'
import { noServer } from '../copy.js'
import { startHere } from '../focus.js'
import Header from '../Header.jsx'
import Practice from '../Practice.jsx'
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

/** Already confirmed and nobody says it is gone, so only its video is waiting. */
const onlyVideo = (item) => item.reviewed && !item.covered

/** A map needs a person: see "Map a street from one video" in README. */
function Film({ reviewKey, film, onDelete }) {
  return (
    <>
      <h3>Video of {film.filmed_on}, {film.pictures} pictures</h3>
      {film.note && <p>Size given: {film.note}</p>}
      <div className="film">
        {[0.1, 0.5, 0.9].map((share) => <ReportPhoto key={share} reviewKey={reviewKey} name={`videos/${film.id}/${Math.floor(share * film.pictures)}`} />)}
      </div>
      <p>To build the map, use the folder <code>videos/{film.id}</code> on the server.</p>
      <button onClick={onDelete}>Delete these pictures</button>
    </>
  )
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

  useEffect(() => {
    if (noServer()) load() // nothing private in it, so no key
    // Once, when the screen opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function decide(id, decision) {
    setProblem(null)
    try {
      await sendDecision(key, id, decision)
      setItems((now) => now.filter((item) => item.id !== id))
    } catch {
      setProblem('Not saved. Try again.')
    }
  }

  async function removeVideo(id) {
    setProblem(null)
    try {
      await deleteVideo(key, id)
      await load()
    } catch {
      setProblem('Not deleted. Try again.')
    }
  }

  return (
    <main className="people">
      <Header />
      <h2 ref={startHere} tabIndex={-1}>Review reports</h2>
      {problem && <p role="alert"><strong>{problem}</strong></p>}
      <Practice>Confirm a report, then <a href="#ride">play the simulated ride</a> to hear it.</Practice>
      {!items && !noServer() && (
        <form onSubmit={load} style={{ display: 'grid', gap: '1rem' }}>
          <input type="password" aria-label="Review key" placeholder="Review key" value={key} autoComplete="off" onChange={(event) => setKey(event.target.value)} />
          <button className="primary">Open the reports</button>
        </form>
      )}
      {items?.length === 0 && <p>Nothing to review.</p>}
      {items?.map((item) => (
        <section key={item.id}>
          <h2>{onlyVideo(item) ? 'Video for a map' : item.reviewed ? `Said to be ${kindOf(item).gone.toLowerCase()}` : `New report: ${kindOf(item).name}`}</h2>
          {item.photos.length ? item.photos.map((name) => <ReportPhoto key={name} reviewKey={key} name={`photos/${name}`} />) : <p><strong>No photo.</strong> {item.kind === 'wire' ? 'Nobody has to go near a live wire for one.' : noServer() ? '' : 'It was marked during a ride.'}</p>}
          <RideMap drains={[item]} start={item} zoom={18} />
          <p>{item.people} say it is there, {item.covered} say {kindOf(item).gone.toLowerCase()}. {item.side ? `Side: ${item.side}, heading ${Math.round(item.heading)}°.` : 'Side not known.'}</p>
          {item.videos?.map((film) => <Film key={film.id} reviewKey={key} film={film} onDelete={() => removeVideo(film.id)} />)}
          {!onlyVideo(item) && <button className="primary" onClick={() => decide(item.id, 'confirmed')}>{item.reviewed ? 'Still open: keep the warning' : 'Confirm: warn riders'}</button>}
          <button onClick={() => decide(item.id, 'removed')}>{item.reviewed ? `${kindOf(item).gone}: remove the warning` : `Not ${kindOf(item).a}: remove`}</button>
        </section>
      ))}
    </main>
  )
}
