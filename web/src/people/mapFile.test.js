import { expect, test } from 'vitest'
import { mapFile } from './mapFile.js'

const drain = { id: 'd-1', kind: 'trench', lat: 12.93, lon: 77.58, trust: 'reported', people: 2, covered: 1, side: 'left', heading: 90, last_seen: '2026-12-25T10:00:00+00:00' }

test('each place is a GeoJSON point, longitude first, that says if it is confirmed', () => {
  const { type, features } = JSON.parse(mapFile([drain, { ...drain, id: 'd-2', trust: 'confirmed', kind: undefined }]))
  expect(type).toBe('FeatureCollection')
  expect(features.map(({ id }) => id)).toEqual(['d-1', 'd-2'])
  expect(features[0].geometry).toEqual({ type: 'Point', coordinates: [77.58, 12.93] })
  expect(features[0].properties).toMatchObject({ name: 'Open trench (reported, not confirmed)', kind: 'trench', confirmed: false, reported_by_phones: 2, gone_by_phones: 1, last_reported: drain.last_seen })
  expect(features[1].properties).toMatchObject({ name: 'Open drain (confirmed)', kind: 'drain', confirmed: true })
})

test('every place carries the warning that other places are not known to be safe', () => {
  const { features } = JSON.parse(mapFile([drain]))
  expect(features[0].properties.note).toBe('Reported by people. A street without a mark is not known to be safe.')
})
