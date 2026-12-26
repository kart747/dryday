import { useState } from 'react'
import Credit from './Credit.jsx'
import Header from './Header.jsx'
import { noServer } from './copy.js'
import ResultCard from './ResultCard.jsx'
import { useSaved } from './saved.js'

/** One saved answer. With a dry picture from the same spot, the water can be taken away under the marker. */
function Saved({ photo, dry, width, height, caption, result, credit }) {
  const [isDry, setIsDry] = useState(false)
  return (
    <section>
      <h2>{caption}</h2>
      <ResultCard src={`saved/${isDry ? dry : photo}`} size={[width, height]} result={result} />
      {dry && <button aria-pressed={isDry} onClick={() => setIsDry(!isDry)}>{isDry ? 'Put the water back' : 'Take the water away'}</button>}
      {dry && <p>The marker comes from the flooded picture only. The dry one was not checked.</p>}
      {credit && <Credit {...credit} />}
    </section>
  )
}

/** Answers saved earlier, for when the server is off. The files are in web/public/saved. */
export default function SavedResults() {
  const saved = useSaved()

  return (
    <main>
      <Header />
      <h2>Saved results</h2>
      <p>This is not a live check. These are answers DryDay gave earlier, saved with their photos.</p>
      {noServer() && <p>Checking a new photo needs our server, which is not part of this copy.</p>}
      {saved === null && <p role="status">Loading the saved results</p>}
      {saved === 'failed' && <p role="alert">The saved results did not load. Reload the page.</p>}
      {saved?.length === 0 && <p>No saved results yet.</p>}
      {Array.isArray(saved) && saved.map((entry) => <Saved key={entry.photo} {...entry} />)}
      {noServer() ? <a href="#ride">Play a simulated ride</a> : <a href="#check">Check a street now</a>}
    </main>
  )
}
