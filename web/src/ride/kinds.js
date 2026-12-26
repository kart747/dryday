/**
 * What a report can be about: dangers that rain hides or makes. Lists from before 26 Dec have no
 * kind, then it is a drain. `advice` is said after "slow down". `sided` is false for a danger that
 * takes the whole road. A new kind also needs its words in words.js and in api/drains.py.
 */
export const KINDS = {
  drain: { button: 'Open drain or manhole', name: 'open drain', a: 'an open drain', many: 'open drains', gone: 'Covered now', sided: true },
  pothole: { button: 'Deep pothole', name: 'deep pothole', a: 'a deep pothole', many: 'deep potholes', gone: 'Filled now', sided: true },
  trench: { button: 'Open trench or dug-up road', name: 'open trench', a: 'an open trench', many: 'open trenches', gone: 'Filled now', sided: true },
  underpass: { button: 'Underpass that floods', name: 'underpass that floods', a: 'an underpass that floods', many: 'underpasses that flood', gone: 'Fixed now', sided: false, advice: 'Turn back if there is water.' },
  wire: { button: 'Live wire or open electric box', name: 'electric danger', a: 'an electric danger', many: 'electric dangers', gone: 'Fixed now', sided: true, advice: 'Stay away from water and poles there.' },
}
export const kindOf = ({ kind }) => KINDS[kind] ?? KINDS.drain

/** "open drain", "2 deep potholes", or "2 hazards" when the kinds differ. */
export function nameOf(drains) {
  const kinds = new Set(drains.map(kindOf))
  const [first] = kinds
  return kinds.size > 1 ? 'hazards' : drains.length > 1 ? first.many : first.name
}
