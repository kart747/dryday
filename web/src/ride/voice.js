import { LANGUAGES, textIn } from './words.js'

const LONGEST_WARNING_MS = 12_000 // some browsers say they are still speaking when they are not

/** This phone's voice for a language. One that works without a connection comes first. */
export function voiceFor(language) {
  const { codes } = LANGUAGES[language]
  // Phones write it as kn-IN, kn_IN or kan_IND.
  const found = (window.speechSynthesis?.getVoices() ?? []).filter(({ lang }) => codes.includes(lang?.toLowerCase().split(/[-_]/)[0]))
  return found.find(({ localService }) => localService) ?? found[0] ?? null
}

/**
 * Speaks warnings, with a tone and a buzz first. Must be started from a tap, or phones stay silent.
 * Without a working voice for the language it speaks English, says so once and calls `onEnglish`.
 */
export function createVoice(onProblem = () => {}, language = 'en', onEnglish = () => {}) {
  const speech = window.speechSynthesis
  let sound = null
  let english = language === 'en'
  let warnedAt = -Infinity

  function tone() {
    if (!sound) return
    const now = sound.currentTime
    for (const [start, pitch] of [[0, 880], [0.18, 660]]) {
      const wave = sound.createOscillator()
      const volume = sound.createGain()
      wave.frequency.value = pitch
      volume.gain.setValueAtTime(0.4, now + start)
      volume.gain.exponentialRampToValueAtTime(0.001, now + start + 0.16)
      wave.connect(volume).connect(sound.destination)
      wave.start(now + start)
      wave.stop(now + start + 0.17)
    }
  }

  function speak(text, tag, onFail, voice) {
    const words = new SpeechSynthesisUtterance(text)
    words.lang = tag
    if (voice) words.voice = voice
    words.onerror = ({ error }) => !['interrupted', 'canceled'].includes(error) && onFail()
    speech.speak(words)
  }
  const inEnglish = (text) => speak(text, LANGUAGES.en.tag, onProblem)

  function useEnglish() {
    if (english) return
    english = true
    onEnglish()
    inEnglish(`There is no working ${LANGUAGES[language].name} voice on this phone, so you hear English.`)
  }

  function say(message) {
    if (message.urgent) {
      navigator.vibrate?.([200, 100, 200])
      tone()
    }
    if (!speech) return onProblem()
    // A drain can't wait for a turn to be read out. But a warning is said once, so news about the list waits for it.
    const warning = speech.speaking && Date.now() - warnedAt < LONGEST_WARNING_MS
    if (message.urgent && !(warning && message.name.startsWith('list'))) speech.cancel()
    if (message.name === 'warning') warnedAt = Date.now()
    const voice = english ? null : voiceFor(language)
    if (voice) {
      speak(textIn(language, message), LANGUAGES[language].tag, () => {
        inEnglish(message.text) // the warning first, then why it is in English
        useEnglish()
      }, voice)
    } else {
      inEnglish(message.text)
      if (speech.getVoices().length) useEnglish() // an empty list only means that it is still loading
    }
  }

  function start() {
    const Sound = window.AudioContext ?? window.webkitAudioContext
    if (Sound) {
      sound = new Sound()
      sound.resume?.().catch(() => {})
    }
    if (speech?.speaking) speech.cancel() // an example that is still being read
    // Browsers load their voices late. Without any, speak() does nothing and reports nothing.
    if (speech) setTimeout(() => speech.getVoices().length || onProblem(), 2000)
  }

  function stop(last) {
    speech?.cancel()
    if (last) say(last)
    sound?.close?.().catch(() => {})
    sound = null
  }

  return { start, say, stop }
}
