import { useEffect, useState } from 'react'
import { REFUSED_MESSAGE, getMaps, getNearest } from './api.js'

const GPS_OPTIONS = { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 }

function Street({ map, label, onChoose }) {
  return (
    <button className={label ? 'primary' : ''} onClick={() => onChoose(map)}>
      {label && <span>{label}</span>}
      <strong>{map.id}</strong>
      <span>Mapped on {map.captured_on}</span>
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
      ({ coords }) =>
        getNearest(coords.latitude, coords.longitude)
          .then((map) => open && setNearId(map?.id ?? null))
          .catch(() => {}), // no suggestion, the list still works
      () => {},
      GPS_OPTIONS,
    )
    return () => {
      open = false
    }
  }, [attempt])

  if (!maps) return <p role="status" className="lead">Loading the mapped streets</p>
  if (!maps.length) {
    return (
      <>
        <p role="alert" className="warning">{REFUSED_MESSAGE}</p>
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
  const near = maps.find((map) => map.id === nearId)
  return (
    <>
      <h2>Which street are you on?</h2>
      {near && <Street map={near} label="You seem to be here" onChoose={onChoose} />}
      {maps.filter((map) => map !== near).map((map) => <Street key={map.id} map={map} onChoose={onChoose} />)}
      <button onClick={onUnlisted}>My street is not listed</button>
    </>
  )
}
