import { useEffect, useState } from 'react'
import { getDrains } from './api.js'
import Icon from './icons.jsx'
import { noServer } from './NoServer.jsx'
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
  const [drains, setDrains] = useState([])
  useEffect(() => {
    if (noServer()) return
    let open = true
    getDrains().then((list) => open && setDrains(list)).catch(() => {})
    return () => {
      open = false
    }
  }, [])
  if (!drains.length) return null
  return (
    <dl className="counts">
      <div><dt>{drains.length === 1 ? 'drain' : 'drains'} on the map</dt><dd>{drains.length}</dd></div>
      <div><dt>confirmed</dt><dd>{drains.filter(({ trust }) => trust === 'confirmed').length}</dd></div>
    </dl>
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
      {noServer() && <p className="notice"><strong>Copy for judges.</strong> It works without our server: try the <a href="#ride">simulated ride</a> and the <a href="#saved">saved answers</a>.</p>}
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
        <Choice href="#report" icon="report" when="On a dry day" title="Report a drain">One photo and a place on the map.</Choice>
        <Choice href="#map" icon="map" when="On a dry day" title="Drain map">See what is near you. Say if it is still open.</Choice>
        <Choice href="#check" icon="water" when="On foot, at the water" title="Check a flood photo">Stay on dry ground. Works on streets that are mapped.</Choice>
      </div>
      <div className="heard">
        <h2 className="headline">Heard, <span>not read.</span></h2>
        <blockquote>&ldquo;Open drain in 80 metres, on your left. <strong>Slow down, and keep away from the left edge.</strong>&rdquo;</blockquote>
        <p>This is what a rider hears. Try it with a short simulated ride and made-up drains.</p>
        <a className="more" href="#ride">Go to the ride screen</a>
      </div>
      <footer><a href="#saved">Saved results</a></footer>
    </main>
  )
}
