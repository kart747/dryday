import { useEffect, useState } from 'react'
import { startHere } from './focus.js'

/**
 * Photos for people who have no flooded street in front of them. The list is the file
 * samples/samples.json next to the app, see README. Without that file there are none.
 */
export async function getSamples() {
  const response = await fetch('samples/samples.json')
  const list = response.ok ? await response.json() : []
  return Array.isArray(list) ? list.filter(({ photo, map_id, title }) => photo && map_id && title) : []
}

/** The sample as a file, so it goes the same way as a photo from the camera. */
export async function getSampleFile({ photo }) {
  const response = await fetch(`samples/${photo}`)
  if (!response.ok) throw new Error(`samples/${photo} answered ${response.status}`)
  return new File([await response.blob()], photo, { type: 'image/jpeg' })
}

export default function Samples({ failed, onChoose }) {
  const [samples, setSamples] = useState([])
  useEffect(() => {
    let open = true
    getSamples().then((list) => open && setSamples(list)).catch(() => {})
    return () => {
      open = false
    }
  }, [])
  return (
    <>
      <h2 ref={startHere} tabIndex={-1}>Pick a sample photo</h2>
      <p><strong>A simulation.</strong> The photo goes to the real check, but the water is painted and the drains are made up.</p>
      {failed && <p role="alert"><strong>The sample did not load.</strong> Try again.</p>}
      {samples.map((sample) => (
        <button key={sample.photo} className="sample" onClick={() => onChoose(sample)}>
          <img src={`samples/${sample.photo}`} alt="" loading="lazy" />
          <span>{sample.title}</span>
        </button>
      ))}
    </>
  )
}
