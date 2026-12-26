import { noServer } from './copy.js'

/** Says on each screen that uses practice.js that nothing here is real. */
export default function Practice({ children }) {
  if (!noServer()) return null
  return <p className="notice"><strong>Practice copy: every drain here is made up.</strong> What you add stays in this tab and is gone when you reload. {children}</p>
}
