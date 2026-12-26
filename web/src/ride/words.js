/**
 * Everything the voice can say, in each language. The screen stays in English.
 *
 * A language counts as checked once a person who speaks it has confirmed every sentence: only then
 * put their name in `checkedBy`. Until then the app says that nobody has checked it.
 * A new sentence is needed in every language, a test makes sure of it.
 */
import { kindOf, nameOf } from './kinds.js'

const capital = (text) => text[0].toUpperCase() + text.slice(1)
const tens = (metres) => Math.round(metres / 10) * 10
const isClose = (metres) => metres < 15

/** What to do about each kind in the group, once. A mixed group gets all of it. */
const adviceFor = (drains, adviceOf) => [...new Set(drains.filter(({ trust }) => trust !== 'own').map(adviceOf))].filter(Boolean)

/** `another`: one that was already said is still ahead, so this is not the same one again. `walking`: said to a person on foot. */
export function warningText(drains, metres, another = false, walking = false) {
  const own = drains.every(({ trust }) => trust === 'own')
  const count = drains.length
  const many = another ? `${count} more` : count
  const what = own
    ? count > 1 ? `${many} hazards you marked` : `${another ? 'Another' : 'A'} hazard you marked`
    : count > 1 ? `${many} ${nameOf(drains)}` : another ? `Another ${nameOf(drains)}` : capital(nameOf(drains))
  const where = isClose(metres) ? 'right ahead' : `in ${tens(metres)} metres`
  const sides = new Set(drains.map(({ onSide }) => onSide))
  const slow = walking ? 'Walk carefully' : 'Slow down'
  const advice = adviceFor(drains, (drain) => kindOf(drain).advice).map((text) => ` ${text}`).join('')
  if (sides.has(null)) return `${what} ${where}. ${slow}.${advice}`
  if (sides.size > 1) return `${what} ${where}, on both sides. ${slow}.${advice}`
  const [side] = sides
  return `${what} ${where}, on your ${side}. ${slow}, and keep away from the ${side} edge.${advice}`
}

/** The same warning from the pieces of another language: what, how far, which side, what to do. */
function warningFrom(words) {
  return (drains, metres, another = false, walking = false) => {
    const count = drains.length
    const kinds = new Set(drains.map(kindOf))
    const names = drains.every(({ trust }) => trust === 'own') ? words.own
      : kinds.size > 1 ? words.mixed
      : words[drains[0].kind] ?? words.drain
    const what = count > 1 ? (another ? words.more : String)(names.many(count)) : another ? words.another(names.one) : names.one
    const start = `${what}, ${isClose(metres) ? words.rightAhead : words.ahead(tens(metres))}`
    const sides = new Set(drains.map(({ onSide }) => onSide))
    const slow = walking ? words.walk : words.slow
    const advice = adviceFor(drains, ({ kind }) => words[kind]?.advice).map((text) => ` ${text}${words.stop}`).join('')
    if (sides.has(null)) return `${start}${words.stop} ${slow}${words.stop}${advice}`
    if (sides.size > 1) return `${start}, ${words.bothSides}${words.stop} ${slow}${words.stop}${advice}`
    const [side] = sides
    return `${start}, ${words.side[side]}${words.stop} ${slow}, ${words.keepAway[side]}${words.stop}${advice}`
  }
}

/** Street names are left out, because a voice may not be able to read their letters. */
function turnFrom(words) {
  return (metres, { text, go, exit }) => {
    const what = go === 'roundabout' ? words.roundabout(exit) : words.go[go]
    if (!what) return `${text}.`
    return `${isClose(metres) ? '' : `${words.ahead(tens(metres))} `}${what}${words.stop}`
  }
}

const hindi = {
  stop: '।',
  drain: { one: 'खुला नाला', many: (count) => `${count} खुले नाले` },
  pothole: { one: 'गहरा गड्ढा', many: (count) => `${count} गहरे गड्ढे` },
  trench: { one: 'खुदी हुई सड़क', many: (count) => `${count} जगह खुदी हुई सड़क` },
  underpass: { one: 'पानी भरने वाला अंडरपास', many: (count) => `${count} पानी भरने वाले अंडरपास`, advice: 'पानी हो तो वापस लौट जाएँ' },
  wire: { one: 'बिजली का खतरा', many: (count) => `${count} जगह बिजली का खतरा`, advice: 'वहाँ पानी और खंभों से दूर रहें' },
  mixed: { many: (count) => `${count} खतरे` },
  own: { one: 'आपका बताया हुआ खतरा', many: (count) => `आपके बताए हुए ${count} खतरे` },
  another: (name) => `एक और ${name}`,
  more: (names) => `और ${names}`,
  ahead: (metres) => `${metres} मीटर आगे`,
  rightAhead: 'ठीक सामने',
  side: { left: 'आपके बाईं ओर', right: 'आपके दाईं ओर' },
  bothSides: 'दोनों तरफ़',
  slow: 'धीरे चलें',
  walk: 'संभलकर चलें',
  keepAway: { left: 'और बाएँ किनारे से दूर रहें', right: 'और दाएँ किनारे से दूर रहें' },
  go: {
    left: 'बाएँ मुड़ें',
    right: 'दाएँ मुड़ें',
    'slight left': 'बाईं ओर रहें',
    'slight right': 'दाईं ओर रहें',
    'sharp left': 'बाईं ओर तीखा मोड़ लें',
    'sharp right': 'दाईं ओर तीखा मोड़ लें',
    uturn: 'यू-टर्न लें',
  },
  roundabout: (exit) => (exit ? `गोल चक्कर से रास्ता नंबर ${exit} लें` : 'गोल चक्कर पार करें'),
}

const kannada = {
  stop: '.',
  drain: { one: 'ತೆರೆದ ಚರಂಡಿ', many: (count) => `${count} ತೆರೆದ ಚರಂಡಿಗಳು` },
  pothole: { one: 'ಆಳವಾದ ಗುಂಡಿ', many: (count) => `${count} ಆಳವಾದ ಗುಂಡಿಗಳು` },
  trench: { one: 'ಅಗೆದ ರಸ್ತೆ', many: (count) => `${count} ಕಡೆ ಅಗೆದ ರಸ್ತೆ` },
  underpass: { one: 'ನೀರು ತುಂಬುವ ಅಂಡರ್‌ಪಾಸ್', many: (count) => `${count} ನೀರು ತುಂಬುವ ಅಂಡರ್‌ಪಾಸ್‌ಗಳು`, advice: 'ನೀರಿದ್ದರೆ ಹಿಂತಿರುಗಿ' },
  wire: { one: 'ವಿದ್ಯುತ್ ಅಪಾಯ', many: (count) => `${count} ಕಡೆ ವಿದ್ಯುತ್ ಅಪಾಯ`, advice: 'ಅಲ್ಲಿ ನೀರು ಮತ್ತು ಕಂಬಗಳಿಂದ ದೂರವಿರಿ' },
  mixed: { many: (count) => `${count} ಅಪಾಯಗಳು` },
  own: { one: 'ನೀವು ಗುರುತಿಸಿದ ಅಪಾಯ', many: (count) => `ನೀವು ಗುರುತಿಸಿದ ${count} ಅಪಾಯಗಳು` },
  another: (name) => `ಇನ್ನೊಂದು ${name}`,
  more: (names) => `ಇನ್ನೂ ${names}`,
  ahead: (metres) => `${metres} ಮೀಟರ್ ಮುಂದೆ`,
  rightAhead: 'ಇಲ್ಲೇ ಮುಂದೆ',
  side: { left: 'ನಿಮ್ಮ ಎಡಭಾಗದಲ್ಲಿ', right: 'ನಿಮ್ಮ ಬಲಭಾಗದಲ್ಲಿ' },
  bothSides: 'ಎರಡೂ ಬದಿಯಲ್ಲಿ',
  slow: 'ನಿಧಾನವಾಗಿ ಹೋಗಿ',
  walk: 'ಎಚ್ಚರಿಕೆಯಿಂದ ನಡೆಯಿರಿ',
  keepAway: { left: 'ಎಡ ಅಂಚಿನಿಂದ ದೂರವಿರಿ', right: 'ಬಲ ಅಂಚಿನಿಂದ ದೂರವಿರಿ' },
  go: {
    left: 'ಎಡಕ್ಕೆ ತಿರುಗಿ',
    right: 'ಬಲಕ್ಕೆ ತಿರುಗಿ',
    'slight left': 'ಎಡಬದಿಯಲ್ಲಿ ಮುಂದುವರಿಯಿರಿ',
    'slight right': 'ಬಲಬದಿಯಲ್ಲಿ ಮುಂದುವರಿಯಿರಿ',
    'sharp left': 'ಎಡಕ್ಕೆ ಪೂರ್ತಿ ತಿರುಗಿ',
    'sharp right': 'ಬಲಕ್ಕೆ ಪೂರ್ತಿ ತಿರುಗಿ',
    uturn: 'ಯೂ-ಟರ್ನ್ ಮಾಡಿ',
  },
  roundabout: (exit) => (exit ? `ವೃತ್ತದಲ್ಲಿ ${exit}ನೇ ದಾರಿ ಹಿಡಿಯಿರಿ` : 'ವೃತ್ತವನ್ನು ದಾಟಿ ಹೋಗಿ'),
}

export const LANGUAGES = {
  en: {
    name: 'English',
    tag: 'en-IN',
    codes: ['en', 'eng'],
    say: {
      warning: warningText,
      turn: (metres, { text }) => (isClose(metres) ? `${text}.` : `In ${tens(metres)} metres, ${text}.`),
      started: 'Drain warnings are on. Not every drain is known.',
      ended: 'Ride ended. Drain warnings are off.',
      arrived: 'You have arrived. Drain warnings stay on until you end the ride.',
      gpsLost: 'GPS signal lost. Drain warnings are paused.',
      gpsDenied: 'No access to your location, so there are no drain warnings.',
      gpsBack: 'GPS is back. Drain warnings are on.',
      hidden: 'Drain warnings have stopped. Open this app to turn them back on.',
      listSlow: 'The drain list is still loading. You will only hear spots you marked yourself.',
      listFailed: 'The drain list did not load. You will only hear spots you marked yourself.',
      listNone: 'This copy has no drain list. You will only hear spots you marked yourself.',
      listLoaded: 'The drain list has loaded.',
      listOld: 'Drain warnings are on, from the last list that loaded.',
      newRoute: 'New route.',
      saved: 'Hazard saved.',
    },
  },
  kn: {
    name: 'Kannada',
    ownName: 'ಕನ್ನಡ',
    tag: 'kn-IN',
    codes: ['kn', 'kan'],
    checkedBy: null,
    say: {
      warning: warningFrom(kannada),
      turn: turnFrom(kannada),
      started: 'ಚರಂಡಿ ಎಚ್ಚರಿಕೆಗಳು ಆನ್ ಆಗಿವೆ. ಎಲ್ಲಾ ಚರಂಡಿಗಳ ಮಾಹಿತಿ ಇಲ್ಲ.',
      ended: 'ಪ್ರಯಾಣ ಮುಗಿದಿದೆ. ಚರಂಡಿ ಎಚ್ಚರಿಕೆಗಳು ಆಫ್ ಆಗಿವೆ.',
      arrived: 'ನೀವು ತಲುಪಿದ್ದೀರಿ. ನೀವು ಪ್ರಯಾಣ ಮುಗಿಸುವವರೆಗೆ ಚರಂಡಿ ಎಚ್ಚರಿಕೆಗಳು ಆನ್ ಇರುತ್ತವೆ.',
      gpsLost: 'ಜಿಪಿಎಸ್ ಸಿಗ್ನಲ್ ಸಿಗುತ್ತಿಲ್ಲ. ಚರಂಡಿ ಎಚ್ಚರಿಕೆಗಳು ಸದ್ಯಕ್ಕೆ ನಿಂತಿವೆ.',
      gpsDenied: 'ನಿಮ್ಮ ಲೊಕೇಶನ್ ನೋಡಲು ಅನುಮತಿ ಇಲ್ಲ, ಆದ್ದರಿಂದ ಚರಂಡಿ ಎಚ್ಚರಿಕೆಗಳು ಬರುವುದಿಲ್ಲ.',
      gpsBack: 'ಜಿಪಿಎಸ್ ಮತ್ತೆ ಸಿಕ್ಕಿದೆ. ಚರಂಡಿ ಎಚ್ಚರಿಕೆಗಳು ಆನ್ ಆಗಿವೆ.',
      hidden: 'ಚರಂಡಿ ಎಚ್ಚರಿಕೆಗಳು ನಿಂತಿವೆ. ಮತ್ತೆ ಆನ್ ಮಾಡಲು ಈ ಆ್ಯಪ್ ತೆರೆಯಿರಿ.',
      listSlow: 'ಚರಂಡಿಗಳ ಪಟ್ಟಿ ಇನ್ನೂ ಲೋಡ್ ಆಗುತ್ತಿದೆ. ನೀವೇ ಗುರುತಿಸಿದ ಜಾಗಗಳ ಎಚ್ಚರಿಕೆ ಮಾತ್ರ ಕೇಳಿಸುತ್ತದೆ.',
      listFailed: 'ಚರಂಡಿಗಳ ಪಟ್ಟಿ ಲೋಡ್ ಆಗಲಿಲ್ಲ. ನೀವೇ ಗುರುತಿಸಿದ ಜಾಗಗಳ ಎಚ್ಚರಿಕೆ ಮಾತ್ರ ಕೇಳಿಸುತ್ತದೆ.',
      listNone: 'ಈ ಆವೃತ್ತಿಯಲ್ಲಿ ಚರಂಡಿಗಳ ಪಟ್ಟಿ ಇಲ್ಲ. ನೀವೇ ಗುರುತಿಸಿದ ಜಾಗಗಳ ಎಚ್ಚರಿಕೆ ಮಾತ್ರ ಕೇಳಿಸುತ್ತದೆ.',
      listLoaded: 'ಚರಂಡಿಗಳ ಪಟ್ಟಿ ಲೋಡ್ ಆಗಿದೆ.',
      listOld: 'ಚರಂಡಿ ಎಚ್ಚರಿಕೆಗಳು ಆನ್ ಆಗಿವೆ, ಕೊನೆಯ ಸಲ ಲೋಡ್ ಆದ ಪಟ್ಟಿಯಿಂದ.',
      newRoute: 'ಹೊಸ ದಾರಿ.',
      saved: 'ಅಪಾಯದ ಜಾಗ ಸೇವ್ ಆಗಿದೆ.',
    },
  },
  hi: {
    name: 'Hindi',
    ownName: 'हिन्दी',
    tag: 'hi-IN',
    codes: ['hi', 'hin'],
    checkedBy: null,
    say: {
      warning: warningFrom(hindi),
      turn: turnFrom(hindi),
      started: 'नाले की चेतावनियाँ चालू हैं। हर नाले की जानकारी नहीं है।',
      ended: 'सफ़र ख़त्म हुआ। नाले की चेतावनियाँ बंद हैं।',
      arrived: 'आप पहुँच गए हैं। जब तक आप सफ़र ख़त्म नहीं करते, नाले की चेतावनियाँ चालू रहेंगी।',
      gpsLost: 'जीपीएस सिग्नल नहीं मिल रहा। नाले की चेतावनियाँ अभी रुकी हुई हैं।',
      gpsDenied: 'आपकी लोकेशन देखने की अनुमति नहीं है, इसलिए नाले की चेतावनियाँ नहीं मिलेंगी।',
      gpsBack: 'जीपीएस वापस आ गया है। नाले की चेतावनियाँ चालू हैं।',
      hidden: 'नाले की चेतावनियाँ रुक गई हैं। फिर चालू करने के लिए यह ऐप खोलें।',
      listSlow: 'नालों की सूची अभी लोड हो रही है। सिर्फ़ आपकी बताई हुई जगहों की चेतावनी सुनाई देगी।',
      listFailed: 'नालों की सूची लोड नहीं हुई। सिर्फ़ आपकी बताई हुई जगहों की चेतावनी सुनाई देगी।',
      listNone: 'इस कॉपी में नालों की सूची नहीं है। सिर्फ़ आपकी बताई हुई जगहों की चेतावनी सुनाई देगी।',
      listLoaded: 'नालों की सूची लोड हो गई है।',
      listOld: 'नाले की चेतावनियाँ चालू हैं, पिछली बार लोड हुई सूची से।',
      newRoute: 'नया रास्ता।',
      saved: 'खतरे की जगह सेव हो गई।',
    },
  },
}

/** One thing to say. It keeps its parts, so the voice can pick the language when it speaks. */
export const line = (name, urgent, ...parts) => ({ name, parts, urgent, text: textIn('en', { name, parts }) })
export function textIn(language, { name, parts }) {
  const words = LANGUAGES[language].say[name]
  return typeof words === 'function' ? words(...parts) : words
}
