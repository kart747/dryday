import { useEffect, useState } from 'react'

/** The answers in web/public/saved: null while loading, a list, or 'failed'. */
export function useSaved() {
  const [saved, setSaved] = useState(null)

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

  return saved
}

export const hasSaved = (saved) => Array.isArray(saved) && saved.length > 0
