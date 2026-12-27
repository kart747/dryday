import { useState } from 'react'
import { startHere } from './focus.js'

const corners = (px) => px.map((corner) => corner.join()).join(' ')

/** Such as "About 1.5 m away, behind you". Rounded down, so a drain never sounds further than it is. */
function away({ distance_m, direction }) {
  if (direction === 'where you are standing') return `Right ${direction}`
  const distance = Math.floor(distance_m * 2) / 2
  return `${distance < 1 ? 'Less than 1 m' : `About ${distance} m`} away, ${direction}`
}

/** The photo with the drains drawn on it. `size` is the size the corners were measured in. `plain` leaves out the words. */
export function MarkedPhoto({ src, size, hazards, plain = false }) {
  const [loaded, setLoaded] = useState(null) // width and height, after EXIF rotation like the corners
  const [failed, setFailed] = useState(false)
  const [width, height] = size ?? loaded ?? []

  if (failed) return <p>Can't show the photo here. The words above still count.</p>
  return (
    <>
      <div className="photo">
        <img
          src={src}
          alt="The photo that was checked"
          onLoad={({ target }) => setLoaded([target.naturalWidth, target.naturalHeight])}
          onError={() => setFailed(true)}
        />
        {loaded && hazards.length > 0 && (
          <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
            {hazards.map((h) => <polygon key={h.id} className="zone" points={corners(h.danger_zone_px)} />)}
            {hazards.map((h) => <polygon key={h.id} className="outline" points={corners(h.outline_px)} />)}
          </svg>
        )}
      </div>
      {hazards.length > 0 && !plain && (
        <p>White line: the drain. Red: the danger zone around it. Water outside the red is not shown to be safe.</p>
      )}
    </>
  )
}

/** One answer: message, directions, marked photo, map date. `urgent` reads the message out at once and moves there. */
export default function ResultCard({ src, size, result, urgent = false }) {
  const located = result.status === 'located' // a refusal never shows a position, whatever it holds
  const hazards = located ? result.hazards : []
  // A drain partly in the photo is in both lists. It is already drawn.
  const nearby = (located && result.nearby_hazards ? result.nearby_hazards : []).filter(
    (near) => !hazards.some((h) => h.id === near.id),
  )
  return (
    <>
      <p {...(urgent && { role: 'alert', ref: startHere, tabIndex: -1 })} className="warning">{result.message}</p>
      {hazards.map((h) => <p key={h.id} className="where">{h.direction}</p>)}
      {hazards.length > 0 && nearby.length > 0 && <h2>Another open drain near you, outside this photo</h2>}
      {nearby.map((near) => <p key={near.id} className="where">{away(near)}</p>)}
      <MarkedPhoto src={src} size={size} hazards={hazards} />
      {result.map && <p>Street mapped on {result.map.captured_on}. Changes since then are not shown.</p>}
    </>
  )
}
