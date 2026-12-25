import { useSyncExternalStore } from 'react'

const KEY = 'dryday.theme'
const BACKGROUND = { light: '#ffffff', dark: '#0e0f11' }
const listeners = new Set()

function chosen() {
  try {
    const theme = localStorage.getItem(KEY)
    return theme in BACKGROUND ? theme : null
  } catch {
    return null // storage is blocked: the choice lasts until the page closes
  }
}

function show(theme) {
  document.documentElement.dataset.theme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', BACKGROUND[theme])
  listeners.forEach((listener) => listener())
}

const current = () => document.documentElement.dataset.theme ?? 'light'

/** Follows the phone until the person picks one. index.html does the same before the first paint. */
export function startTheme() {
  const phone = window.matchMedia('(prefers-color-scheme: dark)')
  const follow = () => show(chosen() ?? (phone.matches ? 'dark' : 'light'))
  follow()
  phone.addEventListener('change', follow)
}

export function useTheme() {
  const theme = useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, current)
  function toggle() {
    const next = theme === 'dark' ? 'light' : 'dark'
    try {
      localStorage.setItem(KEY, next)
    } catch {
      // Still shown, only not kept.
    }
    show(next)
  }
  return [theme, toggle]
}
