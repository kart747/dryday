import Credit from './Credit.jsx'
import Header from './Header.jsx'
import { noServer } from './copy.js'
import ResultCard from './ResultCard.jsx'
import { useSaved } from './saved.js'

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
      {Array.isArray(saved) && saved.map(({ photo, width, height, caption, result, credit }) => (
        <section key={photo}>
          <h2>{caption}</h2>
          <ResultCard src={`saved/${photo}`} size={[width, height]} result={result} />
          {credit && <Credit {...credit} />}
        </section>
      ))}
      {noServer() ? <a href="#ride">Play a simulated ride</a> : <a href="#check">Check a street now</a>}
    </main>
  )
}
