/** Speaks warnings, with a tone and a buzz first. Must be started from a tap, or phones stay silent. */
export function createVoice(onProblem = () => {}) {
  const speech = window.speechSynthesis
  let sound = null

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

  function say({ text, urgent }) {
    if (urgent) {
      navigator.vibrate?.([200, 100, 200])
      tone()
    }
    if (!speech) return onProblem()
    if (urgent) speech.cancel() // a drain can't wait for a turn to be read out
    const words = new SpeechSynthesisUtterance(text)
    words.lang = 'en-IN'
    words.onerror = ({ error }) => !['interrupted', 'canceled'].includes(error) && onProblem()
    speech.speak(words)
  }

  function start() {
    const Sound = window.AudioContext ?? window.webkitAudioContext
    if (Sound) {
      sound = new Sound()
      sound.resume?.().catch(() => {})
    }
    // Browsers load their voices late. Without any, speak() does nothing and reports nothing.
    if (speech) setTimeout(() => speech.getVoices().length || onProblem(), 2000)
  }

  function stop(last) {
    speech?.cancel()
    if (last) say({ text: last, urgent: false })
    sound?.close?.().catch(() => {})
    sound = null
  }

  return { start, say, stop }
}
