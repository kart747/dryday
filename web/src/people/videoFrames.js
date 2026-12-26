/**
 * Picks the sharpest pictures out of a phone video, on the phone. Only those are sent: no sound, no
 * location, and a few MB in place of a hundred. The map is built from them later.
 */
export const PER_SECOND = 2 // tried on one real yard video, see README
export const MIN_SECONDS = 5
export const MAX_SECONDS = 60
const TRIES = 2 // places looked at in each part, the sharper one is kept
const SIDE_PX = 1280 // matching works at 1024
const LOOK_PX = 512
const QUALITY = 0.8
const MAX_BYTES = 25_000_000 // the server takes 30 MB, with everything around the pictures
const LOWEST = 0.4
const LOAD_MS = 15_000
const SEEK_MS = 5000
const PAINT_MS = 250
const FLAT = 2 // a black or empty picture has less edge strength than this

/** Edge strength of a grey picture: the variance of its Laplacian, as in mapping/capture.py. */
export function sharpness({ data, width, height }) {
  const gray = new Float32Array(width * height)
  for (let i = 0; i < gray.length; i++) gray[i] = 0.299 * data[4 * i] + 0.587 * data[4 * i + 1] + 0.114 * data[4 * i + 2]
  let sum = 0
  let squares = 0
  let count = 0
  for (let y = 1; y < height - 1; y++) {
    for (let i = y * width + 1; i < (y + 1) * width - 1; i++) {
      const edge = gray[i - 1] + gray[i + 1] + gray[i - width] + gray[i + width] - 4 * gray[i]
      sum += edge
      squares += edge * edge
      count++
    }
  }
  return count ? squares / count - (sum / count) ** 2 : 0
}

/** The moments to look at, in groups. One picture is kept from each group. */
export function moments(seconds) {
  const parts = Math.floor(seconds * PER_SECOND)
  return Array.from({ length: parts }, (_, part) =>
    Array.from({ length: TRIES }, (_, n) => (part + (n + 0.5) / TRIES) / PER_SECOND),
  )
}

const problem = (reason) => Object.assign(new Error(reason), { reason })

function happens(target, name, ms) {
  return new Promise((resolve, reject) => {
    const done = (finish, value) => {
      clearTimeout(timer)
      target.removeEventListener(name, good)
      target.removeEventListener('error', bad)
      finish(value)
    }
    const good = () => done(resolve)
    const bad = () => done(reject, problem('unreadable'))
    const timer = setTimeout(bad, ms)
    target.addEventListener(name, good)
    target.addEventListener('error', bad)
  })
}

/** After "seeked", some browsers still show the old picture for a moment. */
async function goTo(video, seconds) {
  const painted = new Promise((resolve) => {
    video.requestVideoFrameCallback?.(resolve)
    setTimeout(resolve, SEEK_MS)
  })
  const there = happens(video, 'seeked', SEEK_MS)
  video.currentTime = seconds
  await there
  await Promise.race([painted, new Promise((resolve) => setTimeout(resolve, PAINT_MS))])
}

function draw(video, side) {
  const scale = Math.min(1, side / Math.max(video.videoWidth, video.videoHeight))
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(video.videoWidth * scale)
  canvas.height = Math.round(video.videoHeight * scale)
  const context = canvas.getContext('2d', { willReadFrequently: side === LOOK_PX })
  context.drawImage(video, 0, 0, canvas.width, canvas.height)
  return { canvas, context }
}

const toJpeg = (canvas, quality) => new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))

/** A JPEG of at most `bytes`, less exact if it must be, so that all pictures together can be sent. */
export async function fit(canvas, bytes) {
  let quality = QUALITY
  let blob = await toJpeg(canvas, quality)
  while (blob && blob.size > bytes && quality > LOWEST) {
    quality -= 0.1
    blob = await toJpeg(canvas, quality)
  }
  return blob
}

/**
 * A list of JPEG files in time order. onProgress gets 0 to 1. Throws an error whose `reason` is
 * "short", "long" or "unreadable", or an AbortError when `cancel` was used.
 */
export async function pickFrames(file, { onProgress = () => {}, cancel } = {}) {
  const src = URL.createObjectURL(file)
  const video = document.createElement('video')
  Object.assign(video, { muted: true, playsInline: true, preload: 'auto' })
  try {
    const ready = happens(video, 'loadeddata', LOAD_MS)
    video.src = src
    video.load()
    await ready
    if (!video.videoWidth || !Number.isFinite(video.duration)) throw problem('unreadable')
    if (video.duration < MIN_SECONDS) throw problem('short')
    if (video.duration > MAX_SECONDS + 1) throw problem('long')
    const parts = moments(Math.min(video.duration, MAX_SECONDS))
    const pictures = []
    let clear = 0
    for (const [part, places] of parts.entries()) {
      let best = null
      for (const seconds of places) {
        cancel?.throwIfAborted()
        await goTo(video, seconds)
        const { canvas, context } = draw(video, LOOK_PX)
        const score = sharpness(context.getImageData(0, 0, canvas.width, canvas.height))
        if (!best || score > best.score) best = { score, seconds, canvas: draw(video, SIDE_PX).canvas }
      }
      if (best.score > FLAT) clear++
      const blob = await fit(best.canvas, MAX_BYTES / parts.length)
      if (!blob) throw problem('unreadable')
      pictures.push(new File([blob], `video-${best.seconds.toFixed(2).padStart(7, '0')}s.jpg`, { type: 'image/jpeg' }))
      onProgress((part + 1) / parts.length)
    }
    if (clear < parts.length / 2) throw problem('unreadable') // some phones play a format they can't draw
    return pictures
  } finally {
    video.removeAttribute('src')
    video.load()
    URL.revokeObjectURL(src)
  }
}
