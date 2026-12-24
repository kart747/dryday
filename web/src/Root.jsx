import { useEffect, useState } from 'react'
import App from './App.jsx'
import SavedResults from './SavedResults.jsx'

/** The app, or the saved results at #saved. A hash works on any static host, in any folder. */
export default function Root() {
  const [hash, setHash] = useState(window.location.hash)

  useEffect(() => {
    const update = () => setHash(window.location.hash)
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])

  return hash === '#saved' ? <SavedResults /> : <App />
}
