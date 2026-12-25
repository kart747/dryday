/** What a report can be about. Lists from before 26 Dec have no kind, then it is a drain. */
const KINDS = {
  drain: { name: 'open drain', many: 'open drains', gone: 'Covered now' },
  pothole: { name: 'deep pothole', many: 'deep potholes', gone: 'Filled now' },
}
export const kindOf = ({ kind }) => KINDS[kind] ?? KINDS.drain

/** "open drain", "2 deep potholes", or "2 hazards" when the kinds differ. */
export function nameOf(drains) {
  const kinds = new Set(drains.map(kindOf))
  const [first] = kinds
  return kinds.size > 1 ? 'hazards' : drains.length > 1 ? first.many : first.name
}
