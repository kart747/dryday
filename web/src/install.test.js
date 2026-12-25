// What a phone needs to put DryDay on the home screen.
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, test } from 'vitest'

const web = resolve(import.meta.dirname, '..')
const file = (path) => resolve(web, 'public', path)
const page = new DOMParser().parseFromString(readFileSync(resolve(web, 'index.html'), 'utf8'), 'text/html')
const link = (rel) => page.querySelector(`link[rel="${rel}"]`)?.getAttribute('href')
const manifest = () => JSON.parse(readFileSync(file('manifest.webmanifest'), 'utf8'))

/** Size and colour type from the PNG header. Colour type 2 is RGB without transparency. */
function png(path) {
  const bytes = readFileSync(file(path))
  return { size: `${bytes.readUInt32BE(16)}x${bytes.readUInt32BE(20)}`, colour: bytes[25] }
}

test('the page links to its manifest and icons', () => {
  // Vite turns the leading "/" into "./" in the build.
  for (const rel of ['manifest', 'icon', 'apple-touch-icon']) {
    expect(link(rel), rel).toMatch(/^\//)
    expect(existsSync(file(link(rel).slice(1))), rel).toBe(true)
  }
})

test('it opens full screen, from whatever folder it was installed from', () => {
  const { name, short_name, display, start_url, scope, icons } = manifest()
  expect([name, short_name, display]).toEqual(['DryDay', 'DryDay', 'standalone'])
  expect([start_url, scope]).toEqual(['./', './'])
  for (const { src } of icons) expect(src).not.toMatch(/^\/|:/)
})

test('the icons have the sizes the manifest promises', () => {
  const { icons } = manifest()
  for (const { src, sizes } of icons) expect(png(src).size).toBe(sizes)
  const sizes = (purpose) => icons.filter((icon) => icon.purpose === purpose).map((icon) => icon.sizes)
  expect(sizes('any')).toEqual(['192x192', '512x512'])
  expect(sizes('maskable')).toEqual(['512x512'])
})

test('the iPhone icon is 180 px and not transparent, because iOS fills holes with black', () => {
  expect(png(link('apple-touch-icon').slice(1))).toEqual({ size: '180x180', colour: 2 })
})
