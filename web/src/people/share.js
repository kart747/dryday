/** Opens WhatsApp with a link to one drain. Nothing to install for the person who gets it. */
export function whatsAppLink(drain) {
  const page = `${window.location.href.split('#')[0]}#map/${drain.id}`
  const what = drain.trust === 'confirmed' ? 'Open drain here' : 'Someone reported an open drain here, not confirmed yet'
  return `https://wa.me/?text=${encodeURIComponent(`${what}. Take care when the street floods: ${page}`)}`
}
