import { useEffect, useReducer } from 'react'
import { createVoice, voiceFor } from './voice.js'
import { LANGUAGES, line, textIn } from './words.js'

const EXAMPLE = line('warning', false, [{ kind: 'drain', trust: 'confirmed', onSide: 'left' }], 80)

/** The language of the voice. A tap also speaks an example, so nobody finds out on the road that it stays silent. */
export default function VoiceChoice({ language, onChoose }) {
  const { name, tag, checkedBy } = LANGUAGES[language]
  const [, look] = useReducer((count) => count + 1, 0)
  useEffect(() => {
    const speech = window.speechSynthesis
    speech?.getVoices() // makes the browser load its voices now, not at the first warning
    speech?.addEventListener?.('voiceschanged', look)
    return () => speech?.removeEventListener?.('voiceschanged', look)
  }, [])

  function choose(next) {
    onChoose(next)
    window.speechSynthesis?.cancel()
    createVoice(undefined, next).say(EXAMPLE)
  }

  const missing = language !== 'en' && window.speechSynthesis?.getVoices().length > 0 && !voiceFor(language)
  return (
    <section>
      <h2>Language of the voice</h2>
      <div className="row">
        {Object.entries(LANGUAGES).map(([code, { name, ownName }]) => (
          <button key={code} aria-pressed={code === language} onClick={() => choose(code)}>
            {ownName && <><b lang={code}>{ownName}</b> </>}{name}
          </button>
        ))}
      </div>
      <p>Tap one to hear an example. The screen stays in English.</p>
      {checkedBy === null && (
        <>
          <p className="notice"><strong>Not checked yet.</strong> Nobody who speaks {name} has confirmed these words. If they sound wrong, choose English.</p>
          <p lang={tag}>{textIn(language, EXAMPLE)}</p>
          <p>It should mean: {EXAMPLE.text}</p>
        </>
      )}
      {missing && <p role="alert"><strong>This phone has no {name} voice, so you will hear English.</strong> Some phones can add one in the text-to-speech settings.</p>}
    </section>
  )
}
