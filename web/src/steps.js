import { useEffect, useRef, useState } from 'react'

/**
 * Screens inside one page that the phone's Back button walks through, one at a time.
 * `onBack` runs when the person goes back, to stop whatever the screen they left was doing.
 */
export function useSteps(first, onBack) {
  const [step, setStep] = useState(first)
  const left = useRef(onBack)
  const own = useRef(false) // a back() from our own button has already changed the screen
  left.current = onBack

  useEffect(() => {
    // A reload, or coming back from another page, starts again at the first screen.
    window.history.replaceState({ step: first }, '')
    const moved = ({ state }) => {
      if (own.current) {
        own.current = false
        return
      }
      left.current?.(state?.step ?? first)
      setStep(state?.step ?? first)
    }
    window.addEventListener('popstate', moved)
    return () => window.removeEventListener('popstate', moved)
  }, [first])

  return {
    step,
    open(next) {
      window.history.pushState({ step: next }, '')
      setStep(next)
    },
    swap(next) {
      window.history.replaceState({ step: next }, '')
      setStep(next)
    },
    back(to) {
      own.current = true
      setStep(to)
      window.history.back()
    },
  }
}
