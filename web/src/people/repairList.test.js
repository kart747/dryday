import { expect, test } from 'vitest'
import { repairList } from './repairList.js'

const drain = (more) => ({ id: 'd-1', lat: 12.93, lon: 77.58, trust: 'reported', people: 1, covered: 0, last_seen: '2026-12-25T10:00:00+00:00', ...more })
const rows = (drains) => repairList(drains).split('\r\n').slice(1)

test('confirmed ones come first, then what most phones reported', () => {
  const list = rows([drain({ id: 'one' }), drain({ id: 'many', people: 4 }), drain({ id: 'sure', trust: 'confirmed', kind: 'wire' })])
  expect(list.map((row) => row.split(',').at(-1))).toEqual(['"sure"', '"many"', '"one"'])
  expect(list[0]).toMatch(/^"electric danger","yes"/)
})

test('a place south and west of zero stays a number, and text can not run as a formula', () => {
  expect(rows([drain({ lat: -12.5 })])[0]).toContain('"-12.5"')
  expect(rows([drain({ id: '=1+1"' })])[0]).toMatch(/"'=1\+1"""$/)
})

test('a report from just after midnight has the day of the person who saves the list, not of London', () => {
  const zone = process.env.TZ
  process.env.TZ = 'Asia/Kolkata'
  try {
    expect(rows([drain({ last_seen: '2026-12-25T20:00:00+00:00' })])[0]).toContain('"2026-12-26"') // 01:30 in India
    expect(rows([drain({ last_seen: null })])[0]).toContain('"0","",')
  } finally {
    if (zone === undefined) delete process.env.TZ
    else process.env.TZ = zone
  }
})
