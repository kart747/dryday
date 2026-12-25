import ThemeToggle from './ThemeToggle.jsx'

/** The name, light or dark, and one way back that is always in the same place. */
export default function Header({ onBack }) {
  return (
    <header className="bar">
      <a
        className="round"
        href="#"
        aria-label={onBack ? 'Back' : 'Back to the start'}
        onClick={(event) => {
          if (!onBack) return
          event.preventDefault()
          onBack()
        }}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 4 7 12l8 8" /></svg>
      </a>
      <h1>DryDay</h1>
      <ThemeToggle />
    </header>
  )
}
