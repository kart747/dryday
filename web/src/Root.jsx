import { Suspense, lazy, useEffect, useState } from 'react'
import App from './App.jsx'
import SavedResults from './SavedResults.jsx'

// The map library is only loaded by people who ride.
const RideScreen = lazy(() => import('./ride/RideScreen.jsx'))

/** The app, the ride at #ride, or the saved results at #saved. A hash works on any static host, in any folder. */
export default function Root() {
  const [hash, setHash] = useState(window.location.hash)

  useEffect(() => {
    const update = () => setHash(window.location.hash)
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])

  if (hash === '#ride') {
    return <Suspense fallback={<main><p role="status">Loading</p></main>}><RideScreen /></Suspense>
  }
  return hash === '#saved' ? <SavedResults /> : <App />
}
