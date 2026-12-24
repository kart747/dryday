/**
 * A ref for the first line of a new screen, with tabIndex={-1}. The old screen took the focus and
 * may have been scrolled down, so a warning could open out of sight and unread.
 */
export function startHere(element) {
  if (!element) return
  window.scrollTo(0, 0)
  element.focus({ preventScroll: true })
}
