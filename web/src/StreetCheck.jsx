import { useEffect, useState } from 'react'
import { REFUSED_MESSAGE, getMaps, getNearest } from './api.js'
import { startHere } from './focus.js'

const MAX_GPS_ERROR_M = 100 // phones can share a location that is kilometres off
const GPS_OPTIONS = { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 }

/** The label line is always there, so a late GPS answer moves nothing. */
function Street({ map, near, onChoose }) {
  return (
    <button className={near ? 'primary' : ''} onClick={() => onChoose(map)}>
      <strong>{map.id}</strong>
      <span>Mapped on {map.captured_on}</span>
      <span className="near">{near && 'You seem to be here'}</span>
    </button>
  )
}

/** GPS only suggests a street. The person always picks it. */
export default function StreetCheck({ onChoose, onUnlisted }) {
  const [maps, setMaps] = useState(null) // null while loading
  const [nearId, setNearId] = useState(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let open = true
    getMaps().catch(() => []).then((list) => open && setMaps(list))
    navigator.geolocation?.getCurrentPosition(
      ({ coords }) => {
        if (!(coords.accuracy <= MAX_GPS_ERROR_M)) return
        getNearest(coords.latitude, coords.longitude)
          .then((map) => open && setNearId(map?.id ?? null))
          .catch(() => {}) // no suggestion, the list still works
      },
      () => {},
      GPS_OPTIONS,
    )
    return () => {
      open = false
    }
  }, [attempt])

  if (!maps) return <p ref={startHere} tabIndex={-1} role="status" className="lead">Loading the mapped streets</p>
  if (!maps.length) {
    return (
      <>
        <p ref={startHere} tabIndex={-1} role="alert" className="warning">{REFUSED_MESSAGE}</p>
        <p>The list of mapped streets is empty or did not load.</p>
        <button
          onClick={() => {
            setMaps(null)
            setAttempt(attempt + 1)
          }}
        >
          Try again
        </button>
      </>
    )
  }
  return (
    <>
      <h2 ref={startHere} tabIndex={-1}>Which street are you on?</h2>
      {maps.map((map) => <Street key={map.id} map={map} near={map.id === nearId} onChoose={onChoose} />)}
      <button onClick={onUnlisted}>My street is not listed</button>
    </>
  )
}
