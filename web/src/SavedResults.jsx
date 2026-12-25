import { useEffect, useState } from 'react'
import Credit from './Credit.jsx'
import Header from './Header.jsx'
import ResultCard from './ResultCard.jsx'

/** Answers saved earlier, for when the server is off. The files are in web/public/saved. */
export default function SavedResults() {
  const [saved, setSaved] = useState(null) // null while loading, or 'failed'

  useEffect(() => {
    let open = true
    fetch('saved/results.json')
      .then((response) => (response.ok ? response.json() : Promise.reject(response.status)))
      .then((list) => open && setSaved(list))
      .catch(() => open && setSaved('failed'))
    return () => {
      open = false
    }
  }, [])

  return (
    <main>
      <Header />
      <h2>Saved results</h2>
      <p>This is not a live check. These are answers DryDay gave earlier, saved with their photos.</p>
      {saved === null && <p role="status">Loading the saved results</p>}
      {saved === 'failed' && <p role="alert">The saved results did not load. Reload the page.</p>}
      {saved?.length === 0 && <p>No saved results yet.</p>}
      {Array.isArray(saved) && saved.map(({ photo, width, height, caption, result, credit }) => (
        <section key={photo}>
          <h2>{caption}</h2>
          <ResultCard src={`saved/${photo}`} size={[width, height]} result={result} />
          {credit && <Credit {...credit} />}
        </section>
      ))}
      <a href="#check">Check a street now</a>
    </main>
  )
}
