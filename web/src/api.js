// Talks to the DryDay API. Routes and shapes are in CONTRACT.md. The copy for judges has no server, then practice.js answers.

import { noServer } from './copy.js'
import * as practice from './practice.js'

export const REFUSED_MESSAGE = "Can't locate this street. Don't walk through the water."
export const MESSAGES = {
  drain: "Open drain here. Don't step here.",
  nearby: "Open drain near you, outside this photo. Don't walk through the water.",
  noDrain: 'No mapped drain in this view. This does not mean it is safe.',
}

const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')
const LIST_TIMEOUT_MS = 10_000
const DRAINS_TIMEOUT_MS = 45_000 // the list of a big city on a slow mobile network
const VIDEO_TIMEOUT_MS = 5 * 60_000 // about 15 MB of pictures
const LOCALIZE_TIMEOUT_MS = 60_000 // a full-size photo on a slow mobile network
// /v1/maps/near has no distance limit, so a street in another city would be suggested.
const NEAR_LIMIT_M = 300

async function getJson(path, timeout = LIST_TIMEOUT_MS) {
  const response = await fetch(API_URL + path, { signal: AbortSignal.timeout(timeout) })
  if (!response.ok) throw Object.assign(new Error(`${path} answered ${response.status}`), { status: response.status })
  return response.json()
}

/** All mapped streets. Throws if the list can't be loaded. */
export async function getMaps() {
  const maps = await getJson('/v1/maps')
  if (!Array.isArray(maps)) throw new Error('/v1/maps did not answer with a list')
  return maps
}

function distanceM(lat1, lon1, lat2, lon2) {
  const rad = Math.PI / 180
  const a =
    Math.sin(((lat2 - lat1) * rad) / 2) ** 2 +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(((lon2 - lon1) * rad) / 2) ** 2
  return 2 * 6_371_000 * Math.asin(Math.sqrt(a))
}

/** The mapped street the person is probably standing in, or null. */
export async function getNearest(lat, lon) {
  const map = await getJson(`/v1/maps/near?lat=${lat}&lon=${lon}`)
  return map && distanceM(lat, lon, map.lat, map.lon) <= NEAR_LIMIT_M ? map : null
}

const isShape = (px) =>
  Array.isArray(px) && px.length >= 3 && px.every((c) => c?.length === 2 && c.every(Number.isFinite))
const canDraw = (h) => isShape(h?.outline_px) && isShape(h.danger_zone_px) && typeof h.direction === 'string'
const canDescribe = (near) => Number.isFinite(near?.distance_m) && near.distance_m >= 0 && typeof near.direction === 'string'

/** Is this about the right street, and does the message say the same as the drains listed? */
function isClear(result, mapId) {
  if (result?.status !== 'located' || result.map?.id !== mapId) return false
  if (!Array.isArray(result.hazards) || !result.hazards.every(canDraw)) return false
  if (!(result.nearby_hazards ?? []).every(canDescribe)) return false
  const expected = result.hazards.length
    ? MESSAGES.drain
    : result.nearby_hazards?.length
      ? MESSAGES.nearby
      : MESSAGES.noDrain
  return result.message === expected
}

/**
 * Where the drains are in this photo. Never throws: anything but a clear answer is a refusal.
 * Sends the file as it is, because re-encoding it would lose the EXIF focal length.
 * `cancel` is an optional AbortSignal that stops the upload.
 */
export async function localize(file, mapId, cancel) {
  const body = new FormData()
  body.append('photo', file)
  body.append('map_id', mapId)
  const abort = new AbortController()
  const stop = () => abort.abort()
  const timer = setTimeout(stop, LOCALIZE_TIMEOUT_MS)
  cancel?.addEventListener('abort', stop)
  try {
    const response = await fetch(`${API_URL}/v1/localize`, { method: 'POST', body, signal: abort.signal })
    const result = response.status === 200 ? await response.json() : null
    if (result?.status === 'refused') return { ...result, message: REFUSED_MESSAGE }
    if (isClear(result, mapId)) return result
  } catch {
    // Offline, timed out, or not JSON. Refused below.
  } finally {
    clearTimeout(timer)
    cancel?.removeEventListener('abort', stop)
  }
  return { status: 'refused', reason: 'no_answer', message: REFUSED_MESSAGE }
}

/** Tells the server that a marker looks wrong. Throws if that didn't work. Sends no photo. */
export async function sendLooksWrong(resultId) {
  const response = await fetch(`${API_URL}/v1/feedback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ result_id: resultId, kind: 'looks_wrong' }),
    signal: AbortSignal.timeout(LIST_TIMEOUT_MS),
  })
  if (!response.ok) throw new Error(`/v1/feedback answered ${response.status}`)
}

const isDrain = (drain) =>
  typeof drain?.id === 'string' &&
  Number.isFinite(drain.lat) &&
  Number.isFinite(drain.lon) &&
  ['reported', 'confirmed'].includes(drain.trust)

/** Every drain that people reported, or those in some squares. Throws if it can't be loaded, with status 413 if there are too many for one list. */
export async function getDrains(cells) {
  if (noServer()) return practice.list()
  const drains = await getJson(cells ? `/v1/drains?cells=${cells.join()}` : '/v1/drains', DRAINS_TIMEOUT_MS)
  if (!Array.isArray(drains) || !drains.every(isDrain)) throw new Error('/v1/drains did not answer with drains')
  return drains
}

export async function getDrain(id) {
  if (noServer()) return practice.one(id)
  const drain = await getJson(`/v1/drains/${encodeURIComponent(id)}`)
  if (!isDrain(drain)) throw new Error('/v1/drains did not answer with a drain')
  return drain
}

/** { drains, confirmed }: how many there are. */
export const countDrains = () => getJson('/v1/drains/count')

async function send(path, options, timeout = LOCALIZE_TIMEOUT_MS) {
  const response = await fetch(API_URL + path, { ...options, signal: AbortSignal.timeout(timeout) })
  if (!response.ok) throw Object.assign(new Error(`${path} answered ${response.status}`), { status: response.status })
  return response.json()
}
const asJson = (body, headers) => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json', ...headers },
  body: JSON.stringify(body),
})

/** Sends a report: { photo, lat, lon, side, heading, same_as, person }. Throws if it didn't arrive, with status 429 when this network sent too many. */
export async function sendReport(report) {
  if (noServer()) return practice.report(report)
  const body = new FormData()
  for (const [name, value] of Object.entries(report)) if (value != null) body.append(name, value)
  return send('/v1/drains', { method: 'POST', body })
}

/** Pictures picked out of a video, for the drain that was just reported. Throws like sendReport. */
export function sendVideo(id, about, pictures) {
  const body = new FormData()
  for (const [name, value] of Object.entries(about)) if (value != null) body.append(name, value)
  for (const picture of pictures) body.append('pictures', picture)
  return send(`/v1/drains/${id}/video`, { method: 'POST', body }, VIDEO_TIMEOUT_MS)
}

export const sendSeen = async (id, person, open) => (noServer() ? practice.seen(id, person, open) : send(`/v1/drains/${id}/seen`, asJson({ person, open })))

const withKey = (key) => ({ 'X-Review-Key': key })
export const getReviews = async (key) => (noServer() ? practice.reviews() : send('/v1/review', { headers: withKey(key) }))
export const sendDecision = async (key, id, decision) => (noServer() ? practice.decide(id, decision) : send(`/v1/review/${id}`, asJson({ decision }, withKey(key))))

export const deleteVideo = (key, id) => send(`/v1/review/videos/${id}/delete`, asJson({}, withKey(key)))

/** A picture as an address for <img>, such as photos/<name> or videos/<id>/<number>. The key can't go in a plain image link. */
export async function getReviewPhoto(key, path) {
  if (noServer()) return practice.photo(path)
  const response = await fetch(`${API_URL}/v1/review/${path}`, { headers: withKey(key) })
  if (!response.ok) throw new Error(`photo answered ${response.status}`)
  return URL.createObjectURL(await response.blob())
}
