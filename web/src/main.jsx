import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/geist/wght.css'
import Root from './Root.jsx'
import './style.css'
import { startTheme } from './theme.js'

startTheme()

// Keeps the app on the phone, for a ride without a connection. Without it, everything else still works.
if (import.meta.env.PROD) navigator.serviceWorker?.register('./sw.js').catch(() => {})

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
