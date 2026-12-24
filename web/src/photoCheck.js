// Catches blurred and dark photos before the upload. The limits are loose, because a good photo
// turned away helps nobody and the server's safety gate still refuses what slips through.

const SIDE_PX = 1024 // the size the server matches at
const TILE_PX = 64
const TILE_RANK = 0.1 // look at the sharpest tenth, because water and sky are smooth
// Calibrated on 14 public photos of buildings: sharp ones score 5.6 or more, 1.4 or more with a
// smooth lower half, and 0.9 or less with a 3 px blur at 1024 px.
const MIN_EDGE_PERCENT = 1.2
const MIN_BRIGHT = 30 // of 255. A guess: no real dark photos to measure yet.

function percentile95(gray) {
  const counts = new Uint32Array(256)
  for (const value of gray) counts[Math.round(value)]++
  let left = gray.length * 0.05
  let level = 255
  while (level > 0 && (left -= counts[level]) > 0) level--
  return level
}

/** Edge strength across one direction, in the tile at the edge of the sharpest tenth. */
function edgeStrength(gray, width, height, step) {
  const tiles = []
  for (let top = 1; top + TILE_PX < height; top += TILE_PX) {
    for (let left = 1; left + TILE_PX < width; left += TILE_PX) {
      let sum = 0
      let squares = 0
      for (let y = top; y < top + TILE_PX; y++) {
        for (let i = y * width + left; i < y * width + left + TILE_PX; i++) {
          const edge = 2 * gray[i] - gray[i - step] - gray[i + step]
          sum += edge
          squares += edge * edge
        }
      }
      const count = TILE_PX * TILE_PX
      tiles.push(Math.sqrt(Math.max(0, squares / count - (sum / count) ** 2)))
    }
  }
  tiles.sort((a, b) => b - a)
  return tiles[Math.floor(tiles.length * TILE_RANK)] ?? 0
}

/** 'ok', 'blurred' or 'dark', from grey values 0 to 255 in rows. */
export function judge(gray, width, height) {
  const bright = percentile95(gray)
  if (bright < MIN_BRIGHT) return 'dark'
  // A shaky hand blurs one direction only, so the weaker direction decides.
  const edges = Math.min(edgeStrength(gray, width, height, 1), edgeStrength(gray, width, height, width))
  return (100 * edges) / bright < MIN_EDGE_PERCENT ? 'blurred' : 'ok'
}

/**
 * Is this a HEIC photo? The server can't open those. Looks at the brands in the file's first box,
 * because the name and type can be missing or wrong.
 */
async function isHeic(file) {
  const bytes = new Uint8Array(await file.slice(0, 128).arrayBuffer())
  const text = String.fromCharCode(...bytes)
  if (text.slice(4, 8) !== 'ftyp') return false
  const size = new DataView(bytes.buffer).getUint32(0)
  const brands = [text.slice(8, 12), ...(text.slice(16, size).match(/.{4}/gs) ?? [])]
  return brands.some((brand) => /^he[iv][cxms]$/.test(brand))
}

/** 'ok', 'blurred', 'dark', 'heic' or 'unreadable'. Only looks at a small copy, the file stays as it is. */
export async function checkPhoto(file) {
  let bitmap
  try {
    // Before decoding, because Safari can open HEIC and the server would then refuse it without a reason.
    if (await isHeic(file)) return 'heic'
    bitmap = await createImageBitmap(file)
    const scale = SIDE_PX / Math.max(bitmap.width, bitmap.height)
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    const context = canvas.getContext('2d', { willReadFrequently: true })
    context.imageSmoothingQuality = 'high'
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    const { data } = context.getImageData(0, 0, canvas.width, canvas.height)
    const gray = new Float32Array(data.length / 4)
    for (let i = 0; i < gray.length; i++) {
      gray[i] = 0.299 * data[4 * i] + 0.587 * data[4 * i + 1] + 0.114 * data[4 * i + 2]
    }
    return judge(gray, canvas.width, canvas.height)
  } catch {
    return 'unreadable'
  } finally {
    bitmap?.close()
  }
}
