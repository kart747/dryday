import { kindOf } from '../ride/kinds.js'

/** Opens WhatsApp with a link to one drain. Nothing to install for the person who gets it. */
export function whatsAppLink(drain) {
  const page = `${window.location.href.split('#')[0]}#map/${drain.id}`
  const { name, a } = kindOf(drain)
  const what = drain.trust === 'confirmed' ? `Careful, ${name} here` : `Someone reported ${a} here, not confirmed yet`
  return `https://wa.me/?text=${encodeURIComponent(`${what}. Take care when the street floods: ${page}`)}`
}
