import { useEffect, useState } from 'react'
import { countDrains } from './api.js'
import Icon from './icons.jsx'
import { noServer } from './copy.js'
import { hasSaved, useSaved } from './saved.js'
import ThemeToggle from './ThemeToggle.jsx'
import Waterline from './Waterline.jsx'

function Choice({ href, icon, when, title, children }) {
  return (
    <a className="choice" href={href}>
      <Icon name={icon} />
      <span><small>{when}</small><strong>{title}</strong><span>{children}</span></span>
    </a>
  )
}

/** Counted by the server just now. Nothing is shown for an empty map or a failed request. */
function Counts() {
  const [count, setCount] = useState(null)
  useEffect(() => {
    if (noServer()) return
    let open = true
    countDrains().then((found) => open && setCount(found)).catch(() => {})
    return () => {
      open = false
    }
  }, [])
  if (!count?.drains) return null
  return (
    <dl className="counts">
      <div><dt>{count.drains === 1 ? 'drain' : 'drains'} on the map</dt><dd>{count.drains}</dd></div>
      <div><dt>confirmed</dt><dd>{count.confirmed}</dd></div>
    </dl>
  )
}

/** Offers saved answers only if this copy has some, so nobody lands on an empty page. */
function ForJudges() {
  const more = hasSaved(useSaved())
  return (
    <p className="notice">
      <strong>Copy for judges, with made-up drains.</strong> Everything runs in your browser. <a href="#report">Report a drain</a>, <a href="#review">confirm it as the reviewer</a>, then hear it on the <a href="#ride">simulated ride</a>. Short on time? <a href="#demo">Play the two-minute demo</a>.{more && <> See also the <a href="#saved">saved photo answers</a>.</>}
    </p>
  )
}

/** Sorted by the moment a person is in, because nobody thinks of themselves as "a reporter". */
export default function Home() {
  return (
    <main className="home">
      <header className="bar">
        <img src="icon.svg" alt="" width="32" height="32" />
        <h1>DryDay</h1>
        <nav aria-label="Main">
          <a href="#ride">Ride</a><a href="#report">Report</a><a href="#map">Drain map</a><a href="#check">Photo check</a>
        </nav>
        <ThemeToggle />
      </header>
      {noServer() && <ForJudges />}
      <div className="hero">
        <p className="headline">Know where the open drains are, <span>before the water hides them.</span></p>
        <p className="intro">People mark open drains on dry days. When it floods, DryDay <strong>speaks before each one it knows,</strong> so your eyes stay on the road.</p>
        <div className="actions">
          <a className="button primary" href="#ride">Ride with warnings</a>
          <a className="more" href="#report">Report a drain</a>
        </div>
      </div>
      <Waterline />
      <Counts />
      <div className="choices">
        <Choice href="#report" icon="report" when="On a dry day" title="Report a danger">Open drain, deep pothole, open trench, underpass that floods or live wire.</Choice>
        <Choice href="#map" icon="map" when="On a dry day" title="Drain map">See what is near you. Save it as a repair list for your ward.</Choice>
        <Choice href="#check" icon="water" when="On foot, at the water" title="Check a flood photo">Stay on dry ground. Works on streets that are mapped.</Choice>
      </div>
      <div className="heard">
        <h2 className="headline">Heard, <span>not read.</span></h2>
        <blockquote>&ldquo;Open drain in 80 metres, on your left. <strong>Slow down, and keep away from the left edge.</strong>&rdquo;</blockquote>
        <p>This is what a rider hears. Watch it in a drawn street, or try it with a short simulated ride. The drains in both are made up.</p>
        <div className="actions">
          <a className="button" href="#demo">Play the demo</a>
          <a className="more" href="#ride">Go to the ride screen</a>
        </div>
      </div>
      {!noServer() && <footer><a href="#saved">Saved results</a></footer>}
    </main>
  )
}
