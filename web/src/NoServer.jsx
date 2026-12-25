import Header from './Header.jsx'
import { startHere } from './focus.js'
import { hasSaved, useSaved } from './saved.js'

/** Built with VITE_NO_SERVER=1: the copy for judges, on a static host, while our laptops are off. */
export const noServer = () => import.meta.env.VITE_NO_SERVER === '1'

const SCREENS = {
  report: ['Report a drain', 'People send a photo of an open drain and its place on the map.'],
  map: ['Drain map', 'It shows the drains that people reported, and lets neighbours say if they are still open.'],
  check: ['Check a flood photo', 'It finds the drains that a flood photo hides, on streets that are mapped.'],
  review: ['Review reports', 'A reviewer checks each report before riders are warned.'],
}

/** Instead of an empty map or an error, which would look like "no drains here". */
export default function NoServer({ page }) {
  const [title, does] = SCREENS[page]
  const more = hasSaved(useSaved())
  return (
    <main>
      <Header />
      <h2 ref={startHere} tabIndex={-1}>{title}</h2>
      <p><strong>This needs our server, which is not part of this copy.</strong> {does}</p>
      <p>{more ? 'These work here:' : 'This works here:'}</p>
      <a className="button primary" href="#ride">Play a simulated ride</a>
      {more && <a className="button" href="#saved">See saved answers to flood photos</a>}
    </main>
  )
}
