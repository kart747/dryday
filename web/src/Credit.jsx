import { Fragment } from 'react'

/** Who made a photo that is not ours, with links to the source and the licence. */
export default function Credit({ text, links }) {
  return (
    <p className="credit">
      {text}
      {links.map((link) => <Fragment key={link.url}> <a href={link.url}>{link.text}</a></Fragment>)}
    </p>
  )
}
