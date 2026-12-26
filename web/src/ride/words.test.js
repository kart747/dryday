import { afterEach, describe, expect, test, vi } from 'vitest'
import { readRoute } from './services.js'
import { createVoice, voiceFor } from './voice.js'
import { LANGUAGES, line, textIn } from './words.js'

const drain = (more) => ({ kind: 'drain', trust: 'confirmed', onSide: 'left', ...more })
const pothole = drain({ kind: 'pothole' })
const underpass = drain({ kind: 'underpass', onSide: null })
const wire = drain({ kind: 'wire' })
const trench = drain({ kind: 'trench' })
const own = drain({ kind: undefined, trust: 'own', onSide: null })
const SCRIPTS = { kn: /\p{Script=Kannada}/u, hi: /\p{Script=Devanagari}/u }

/** Every group of hazards, distance and turn the guide can hand over. */
const groups = [[drain()], [pothole], [own], [drain(), drain({ onSide: 'right' })], [pothole, pothole], [drain(), pothole], [own, own], [drain({ kind: undefined, onSide: null })], [underpass], [underpass, underpass], [wire], [wire, wire], [wire, pothole], [trench], [trench, trench]]
const warnings = groups.flatMap((group) => [4, 80].flatMap((metres) => [false, true].map((another) => line('warning', true, group, metres, another))))
const ways = ['left', 'right', 'slight left', 'slight right', 'sharp left', 'sharp right', 'uturn']
const turns = [...ways.map((go) => ({ go })), { go: 'roundabout', exit: 2 }, { go: 'roundabout' }]
  .flatMap((turn) => [4, 80].map((metres) => line('turn', false, metres, { ...turn, text: 'ENGLISH' })))

describe.each(['kn', 'hi'])('%s', (language) => {
  test('has every sentence, with nothing missing or left in English', () => {
    expect(Object.keys(LANGUAGES[language].say).sort()).toEqual(Object.keys(LANGUAGES.en.say).sort())
    const fixed = Object.keys(LANGUAGES.en.say).filter((name) => !['warning', 'turn'].includes(name)).map((name) => line(name, false))
    for (const message of [...warnings, ...turns, ...fixed]) {
      const text = textIn(language, message)
      expect(text).toMatch(SCRIPTS[language])
      expect(text).not.toMatch(/[A-Za-z]|undefined|\[object/)
    }
  })

  test('every warning says to slow down, and different warnings sound different', () => {
    const texts = warnings.map((message) => textIn(language, message))
    const slow = { kn: 'ನಿಧಾನವಾಗಿ ಹೋಗಿ', hi: 'धीरे चलें' }[language]
    texts.forEach((text) => expect(text).toContain(slow))
    expect(new Set(texts).size).toBe(new Set(warnings.map(({ text }) => text)).size)
  })

  test('the number stands right before the hazards', () => {
    const word = { kn: 'ಅಪಾಯಗಳು', hi: 'खतरे' }[language]
    for (const another of [false, true]) expect(textIn(language, line('warning', true, [own, own], 80, another))).toContain(`2 ${word}`)
  })

  test('left and right are never mixed up', () => {
    const [left, right] = { kn: ['ಎಡ', 'ಬಲ'], hi: [/बाईं|बाएँ/, /दाईं|दाएँ/] }[language]
    const has = (text, word) => (word instanceof RegExp ? word.test(text) : text.includes(word))
    const check = (text, isLeft) => expect([has(text, left), has(text, right)]).toEqual([isLeft, !isLeft])
    for (const onSide of ['left', 'right']) check(textIn(language, line('warning', true, [drain({ onSide })], 80)), onSide === 'left')
    for (const go of ways.slice(0, 6)) check(textIn(language, line('turn', false, 80, { go, text: '' })), go.includes('left'))
  })
})

test('nobody has checked Kannada and Hindi until a person says so', () => {
  // Change this line together with `checkedBy`, and only after a person confirmed the words.
  expect([LANGUAGES.kn.checkedBy, LANGUAGES.hi.checkedBy]).toEqual([null, null])
})

test('a turn we have no words for is said in English', () => {
  expect(textIn('kn', line('turn', false, 80, { go: 'jump', text: 'jump over it' }))).toBe('jump over it.')
})

test('a route says which roundabout exit to take', () => {
  const maneuver = { type: 'roundabout', modifier: 'left', exit: 3, location: [77.58, 12.931] }
  const { turns: [turn] } = readRoute({ distance: 111, duration: 9, geometry: { coordinates: [[77.58, 12.93], [77.58, 12.931]] }, legs: [{ steps: [{ name: '', distance: 1, maneuver }] }] })
  expect(turn).toMatchObject({ go: 'roundabout', exit: 3 })
})

describe('the voice', () => {
  const warning = line('warning', true, [drain()], 80)
  let spoken, voices
  function phone(...langs) {
    spoken = []
    voices = langs.map((lang) => ({ lang, localService: !lang.endsWith('online') }))
    vi.stubGlobal('speechSynthesis', { speak: (words) => spoken.push(words), cancel: vi.fn(), getVoices: () => voices })
    vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(text) { this.text = text } })
  }
  afterEach(() => vi.unstubAllGlobals())
  const texts = () => spoken.map(({ text }) => text)

  test.each(['kn-IN', 'kn_IN', 'kan_IND'])('finds a voice called %s', (lang) => {
    phone('en-US', 'kok-IN', lang)
    expect(voiceFor('kn')?.lang).toBe(lang)
    expect(voiceFor('hi')).toBeNull()
  })

  test('takes the one that works without a connection', () => {
    phone('hi-online', 'hi-IN')
    expect(voiceFor('hi').lang).toBe('hi-IN')
  })

  test('speaks the chosen language', () => {
    phone('en-IN', 'kn-IN')
    const onEnglish = vi.fn()
    createVoice(undefined, 'kn', onEnglish).say(warning)
    expect(texts()).toEqual([textIn('kn', warning)])
    expect(spoken[0]).toMatchObject({ lang: 'kn-IN', voice: voices[1] })
    expect(onEnglish).not.toHaveBeenCalled()
  })

  test('without a voice for it, says the warning in English, and says why once', () => {
    phone('en-IN')
    const onEnglish = vi.fn()
    const voice = createVoice(undefined, 'kn', onEnglish)
    voice.say(warning)
    voice.say(warning)
    expect(texts()).toEqual([warning.text, expect.stringMatching(/no working Kannada voice/), warning.text])
    expect(onEnglish).toHaveBeenCalledOnce()
  })

  test('while the voices are still loading it speaks English, then the chosen language', () => {
    phone()
    const voice = createVoice(undefined, 'hi')
    voice.say(warning)
    voices.push({ lang: 'hi-IN' })
    voice.say(warning)
    expect(texts()).toEqual([warning.text, textIn('hi', warning)])
  })

  test('a voice that fails loses no warning: it is said again in English, and so are the next ones', () => {
    phone('en-IN', 'hi-IN')
    const onProblem = vi.fn()
    const voice = createVoice(onProblem, 'hi')
    voice.say(warning)
    spoken[0].onerror({ error: 'network' })
    voice.say(warning)
    expect(texts()).toEqual([textIn('hi', warning), warning.text, expect.stringMatching(/no working Hindi voice/), warning.text])
    expect(onProblem).not.toHaveBeenCalled()
    spoken[3].onerror({ error: 'synthesis-failed' })
    expect(onProblem).toHaveBeenCalledOnce()
  })

  test('news about the drain list waits for a warning, a newer warning and a locked phone do not', () => {
    phone('en-IN')
    speechSynthesis.speaking = true
    const { cancel } = speechSynthesis
    const voice = createVoice()
    voice.say(warning)
    cancel.mockClear()
    voice.say(line('listFailed', true))
    expect(cancel).not.toHaveBeenCalled()
    expect(texts()).toHaveLength(2)
    voice.say(warning)
    voice.say(line('hidden', true))
    expect(cancel).toHaveBeenCalledTimes(2)
  })

  test('a warning that was cut off by a newer one is not repeated', () => {
    phone('hi-IN')
    createVoice(undefined, 'hi').say(warning)
    spoken[0].onerror({ error: 'interrupted' })
    expect(spoken).toHaveLength(1)
  })
})

test('a trench is not called a drain, in any language', () => {
  const text = (language, kind) => textIn(language, line('warning', true, [drain({ kind })], 80))
  expect(text('en', 'trench')).toBe('Open trench in 80 metres, on your left. Slow down, and keep away from the left edge.')
  for (const language of ['kn', 'hi']) expect(text(language, 'trench')).not.toBe(text(language, 'drain'))
})

test('an underpass and a live wire say what to do, in each language', () => {
  const text = (language, group) => textIn(language, line('warning', true, group, 80))
  expect(text('en', [underpass])).toBe('Underpass that floods in 80 metres. Slow down. Turn back if there is water.')
  expect(text('en', [wire])).toMatch(/^Electric danger in 80 metres, on your left.*Stay away from water and poles there\.$/)
  expect(text('en', [wire, underpass])).toMatch(/^2 hazards.*Stay away from water.*Turn back if there is water/)
  for (const language of ['kn', 'hi']) {
    expect(text(language, [underpass]).length).toBeGreaterThan(text(language, [drain({ onSide: null })]).length + 8)
    expect(textIn(language, line('warning', true, [drain()], 20, false, true))).not.toBe(text(language, [drain()]))
  }
})
