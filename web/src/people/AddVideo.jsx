import { useEffect, useRef, useState } from 'react'
import { sendVideo } from '../api.js'
import { getPerson } from '../ride/store.js'
import { MAX_SECONDS, MIN_SECONDS, pickFrames } from './videoFrames.js'

const PROBLEMS = {
  short: `That video is too short. Film for ${MIN_SECONDS} to ${MAX_SECONDS} seconds.`,
  long: `That video is too long. Film for at most ${MAX_SECONDS} seconds.`,
  unreadable: "This phone can't take pictures out of that video. Set the camera to H.264 (\"most compatible\"), then film again.",
  full: 'Not sent. Too many reports came from your network in the last hour. Try again later, at most an hour from now.',
  big: 'Not sent. The pictures are too big together. Film a shorter video, about 30 seconds.',
  gone: 'Not sent. A reviewer has removed this drain.',
  failed: 'Not sent. Check your connection and try again.',
}
const localDay = (date) => new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)

/**
 * After a report: one short video in place of many photos, so this drain can also be found on a
 * flood photo later. The phone keeps the video and only sends pictures from it.
 */
export default function AddVideo({ drainId }) {
  const [state, setState] = useState('ready') // ready, picking, picked, sending, sent
  const [problem, setProblem] = useState(null)
  const [done, setDone] = useState(0)
  const [film, setFilm] = useState(null) // { pictures, day }
  const [note, setNote] = useState('')
  const cancel = useRef(null)
  useEffect(() => () => cancel.current?.abort(), [])

  async function choose(event) {
    const [file] = event.target.files
    event.target.value = ''
    if (!file) return
    cancel.current?.abort()
    const mine = (cancel.current = new AbortController())
    setProblem(null)
    setDone(0)
    setState('picking')
    try {
      const pictures = await pickFrames(file, { onProgress: setDone, cancel: mine.signal })
      if (mine.signal.aborted) return
      setFilm({ pictures, day: localDay(new Date(file.lastModified)) })
      setState('picked')
    } catch (error) {
      if (mine.signal.aborted) return
      setFilm(null)
      setProblem(PROBLEMS[error.reason] ?? PROBLEMS.unreadable)
      setState('ready')
    }
  }

  async function send() {
    if (state === 'sending') return
    setProblem(null)
    setState('sending')
    try {
      await sendVideo(drainId, { person: getPerson(), filmed_on: film.day, note: note.trim() || null }, film.pictures)
      setState('sent')
    } catch (error) {
      setProblem(PROBLEMS[{ 429: 'full', 413: 'big', 404: 'gone' }[error.status] ?? 'failed'])
      setState('picked')
    }
  }

  if (state === 'sent') {
    return (
      <section>
        <h2>Video</h2>
        <p role="status"><strong>{film.pictures.length} pictures sent.</strong> A person must build and check the map before flood photos work here. Until then the flood photo check does not know this street.</p>
      </section>
    )
  }
  return (
    <section>
      <h2>Add a short video</h2>
      <p>With it, this drain can later be found on a flood photo too. One video is enough, no need for many photos.</p>
      <ol>
        <li>Stand well back, on a dry day, out of the traffic.</li>
        <li>Film 20 to {MAX_SECONDS} seconds. Walk slowly around the drain, and turn slowly.</li>
        <li>Keep the drain and the walls or houses behind it in the picture.</li>
      </ol>
      {problem && <p role="alert"><strong>{problem}</strong></p>}
      {state === 'picking' ? (
        <p role="status">Picking sharp pictures on your phone, {Math.round(done * 100)}%. Keep this page open.</p>
      ) : (
        <label className={`button${film ? '' : ' primary'}`}>
          {film ? 'Choose another video' : 'Choose the video'}
          <input type="file" accept="video/*" onChange={choose} disabled={state === 'sending'} />
        </label>
      )}
      {film && state !== 'picking' && (
        <>
          <p role="status">{film.pictures.length} pictures are ready, about {Math.max(1, Math.round(film.pictures.reduce((sum, { size }) => sum + size, 0) / 1e6))} MB. The video and its sound stay on your phone.</p>
          <label>
            A size you know in the video, if any
            <input type="text" maxLength={200} value={note} onChange={(event) => setNote(event.target.value)} placeholder="The drain is 60 cm wide" />
          </label>
          <label>
            Filmed on
            <input type="date" value={film.day} max={localDay(new Date())} onChange={(event) => event.target.value && setFilm({ ...film, day: event.target.value })} />
          </label>
          <p>Only a reviewer sees the pictures. Send none with people, number plates or the inside of a home in them.</p>
          <button className="primary" aria-disabled={state === 'sending'} onClick={send}><strong>{state === 'sending' ? 'Sending' : 'Send the pictures'}</strong></button>
        </>
      )}
    </section>
  )
}
