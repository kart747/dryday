import { Suspense, lazy, useEffect, useState } from 'react'
import App from './App.jsx'
import Home from './Home.jsx'
import { noServer } from './copy.js'
import SavedResults from './SavedResults.jsx'

// The map library is only loaded on the screens with a map.
const DemoScreen = lazy(() => import('./demo/DemoScreen.jsx'))
const RideScreen = lazy(() => import('./ride/RideScreen.jsx'))
const ReportScreen = lazy(() => import('./people/ReportScreen.jsx'))
const DrainMap = lazy(() => import('./people/DrainMap.jsx'))
const ReviewScreen = lazy(() => import('./people/ReviewScreen.jsx'))

function pick(hash) {
  const [page, id] = hash.slice(1).split('/')
  if (page === 'saved' || (page === 'check' && noServer())) return <SavedResults />
  if (page === 'demo') return <DemoScreen />
  if (page === 'ride') return <RideScreen />
  if (page === 'report') return <ReportScreen key={hash} spotId={id} />
  if (page === 'map') return <DrainMap key={hash} drainId={id} />
  if (page === 'review') return <ReviewScreen />
  if (page === 'check') return <App />
  return <Home />
}

/** One screen per address, such as #ride or #map/<drain>. A hash works on any static host, in any folder. */
export default function Root() {
  const [hash, setHash] = useState(window.location.hash)

  useEffect(() => {
    const update = () => setHash(window.location.hash)
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])

  return <Suspense fallback={<main><p role="status">Loading</p></main>}>{pick(hash)}</Suspense>
}
