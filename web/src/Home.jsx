import Icon from './icons.jsx'
import Waterline from './Waterline.jsx'

function Choice({ href, icon, title, children, primary }) {
  return (
    <a className={`choice${primary ? ' primary' : ''}`} href={href}>
      <Icon name={icon} />
      <span><strong>{title}</strong><span>{children}</span></span>
    </a>
  )
}

/** Sorted by the moment a person is in, because nobody thinks of themselves as "a reporter". */
export default function Home() {
  return (
    <main className="home">
      <h1>DryDay</h1>
      <Waterline />
      <p className="lead">Know where the open drains are, before the water hides them.</p>
      <h2 className="when">On your way</h2>
      <Choice href="#ride" icon="ride" title="Ride with warnings" primary>It speaks before each known drain.</Choice>
      <h2 className="when">On a dry day</h2>
      <Choice href="#report" icon="report" title="Report a drain">One photo and a place on the map.</Choice>
      <Choice href="#map" icon="map" title="Drain map">See what is near you. Say if it is still open.</Choice>
      <h2 className="when">On foot, at the water</h2>
      <Choice href="#check" icon="water" title="Check a flood photo">Stay on dry ground. Works on streets that are mapped.</Choice>
      <a href="#saved">See saved results</a>
    </main>
  )
}
