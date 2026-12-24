import { afterEach, expect, test, vi } from 'vitest'
import { checkPhoto, judge } from './photoCheck.js'

// Synthetic grey photos, one value per pixel. Real photos were checked in Chrome, see the handoff.
afterEach(() => vi.unstubAllGlobals())

const W = 512
const H = 384
const paint = (pixel) => Float32Array.from({ length: W * H }, (_, i) => pixel(i % W, Math.floor(i / W)))
const wall = (x, y) => ((x >> 3) + (y >> 3)) % 2 ? 180 : 80 // hard edges every 8 pixels

test('accepts a sharp photo', () => {
  expect(judge(paint(wall), W, H)).toBe('ok')
})

test('accepts a sharp wall above smooth water', () => {
  expect(judge(paint((x, y) => (y < H / 4 ? wall(x, y) : 120)), W, H)).toBe('ok')
})

test('rejects a photo without any sharp edge', () => {
  expect(judge(paint((x, y) => 130 + 50 * Math.sin(x / 20) * Math.sin(y / 20)), W, H)).toBe('blurred')
})

test('rejects a blurred photo that has one sharp speck', () => {
  expect(judge(paint((x, y) => (x < 40 && y < 40 ? wall(x, y) : 130)), W, H)).toBe('blurred')
})

test('rejects a photo that is almost black', () => {
  expect(judge(paint((x, y) => wall(x, y) / 20), W, H)).toBe('dark')
})

test('accepts a dusk photo that still shows edges', () => {
  expect(judge(paint((x, y) => wall(x, y) / 3), W, H)).toBe('ok')
})

test('rejects a photo smeared sideways by a shaky hand', () => {
  expect(judge(paint((x, y) => ((y >> 3) % 2 ? 180 : 80)), W, H)).toBe('blurred')
})

test('says so when the file is not a photo', async () => {
  vi.stubGlobal('createImageBitmap', () => Promise.reject(new DOMException('', 'InvalidStateError')))
  expect(await checkPhoto(new File(['not a photo'], 'notes.jpg'))).toBe('unreadable')
})

// The first bytes of a file in the same container: box size, 'ftyp', main brand, version, other brands.
const container = (...brands) => {
  const [main, ...others] = brands
  const size = 16 + 4 * others.length
  return new File([new Uint8Array([0, 0, 0, size]), `ftyp${main}\0\0\0\0${others.join('')}`, 'heic'], 'photo')
}

test.each([[['heic', 'mif1', 'heic']], [['mif1', 'mif1', 'heic']], [['heix']], [['hevc', 'msf1']]])(
  'a HEIC photo is named as such, even if the browser could open it: %s',
  async (brands) => {
    const open = vi.fn()
    vi.stubGlobal('createImageBitmap', open)
    expect(await checkPhoto(container(...brands))).toBe('heic')
    expect(open).not.toHaveBeenCalled()
  },
)

test.each([
  ['AVIF', container('avif', 'mif1', 'miaf')],
  ['a JPEG with a HEIC name', new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe1]), 'heic'], 'a.heic', { type: 'image/heic' })],
  ['an empty file', new File([], 'a.heic')],
])('%s is not called HEIC', async (_, file) => {
  vi.stubGlobal('createImageBitmap', () => Promise.reject(new DOMException('', 'InvalidStateError')))
  expect(await checkPhoto(file)).toBe('unreadable')
})
