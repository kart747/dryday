/** The demo: one made-up street, and the ride on it. The drawing and the ride screen both read this. */
import { closest, measure } from '../ride/geo.js'
import sample from '../ride/sample.json'
import { WALKING_SPEED, danger, part } from '../ride/scenarios.js'

const street = part(sample.route, 330, 755) // straight, so the drawing needs no corner
export const line = measure(street.points)

/** Made once: a new object here would start the ride again. */
const way = part(street, 0, 210) // it ends soon after the drain, or the video gets longer than 3 minutes
export const RIDE = {
  route: way,
  target: way.points.at(-1),
  drains: [danger(street, 165, 'drain', 'left'), danger(street, 325, 'wire', 'right')],
  simulated: { title: 'demo', path: way },
}

/** The dangers as the drawing needs them: metres along the street and which side. */
export const PLACES = RIDE.drains.map((drain) => ({ kind: drain.kind, side: drain.side, z: closest(line, drain).along }))
export const DRAIN = PLACES[0]

/** The same drain, met on foot. It starts far enough away for GPS to learn the direction. */
export const WALK_FROM = DRAIN.z - 44
const pavement = part(street, WALK_FROM, DRAIN.z + 6)
export const WALK = {
  route: null,
  target: pavement.points.at(-1),
  drains: RIDE.drains,
  walking: true,
  simulated: { title: 'demo', path: pavement, speed: WALKING_SPEED },
}

/** What the people who repair the road get. Made up, like everything here. */
const reported = (kind, along, side, trust, people, day) => danger(street, along, kind, side, { trust, people, covered: 0, last_seen: `2026-12-${day}T10:00:00+05:30` })
export const PLACES_TO_REPAIR = [
  reported('drain', 165, 'left', 'confirmed', 4, 21),
  reported('wire', 325, 'right', 'confirmed', 3, 24),
  reported('trench', 90, 'left', 'confirmed', 2, 23),
  reported('pothole', 240, 'right', 'reported', 2, 25),
  reported('underpass', 400, null, 'reported', 1, 26),
]

/** Seconds: how long a chapter stays, and when its parts begin. The ride and the walk end when their way does. */
export const CHAPTERS = [
  { id: 'dry', name: 'Dry day', seconds: 16, beats: [5, 10] },
  { id: 'rain', name: 'Rain', seconds: 10, beats: [6] },
  { id: 'ride', name: 'Ride', beats: [] },
  { id: 'reveal', name: 'Under the water', seconds: 11, beats: [5] },
  { id: 'walk', name: 'On foot', beats: [] },
  { id: 'photo', name: 'Photo check', seconds: 20, beats: [6, 12] },
  { id: 'how', name: 'AI', seconds: 12, beats: [], slide: true },
  { id: 'results', name: 'Results', seconds: 12, beats: [], slide: true },
  { id: 'city', name: 'Repair list', seconds: 14, beats: [8] },
  { id: 'limits', name: 'Limits', beats: [] },
]

export const CAPTIONS = {
  dry: ['On a dry day everyone can see this open drain.', 'Someone who passes it reports it once.', 'A reviewer confirms it.'],
  rain: ['Then it rains.', 'The drain is still there. Nobody can see it.'],
  ride: {
    before: 'A rider comes. The app is on, the eyes stay on the road.',
    drain: 'The phone can’t see the drain either. It knows it from the report.',
    between: 'The same voice warns about live wires, potholes, trenches and underpasses that flood.',
  },
  reveal: ['Back to where the voice warned about a drain on the left.', 'Take the water away: there it is.'],
  walk: {
    before: 'Not only riders. Someone walks home through the same water.',
    drain: 'On foot it speaks later, from about 25 metres.',
    between: 'The same report warned both of them.',
  },
  photo: [
    'Still not sure where it is? One photo from dry ground, and the app marks the drain.',
    'The same view without water. The drain is inside the mark.',
    'A street it does not know. It refuses, because a wrong mark is worse than none.',
  ],
  city: ['A ward office can get the same reports as a repair list, and close the drain.', 'A delivery or map company could load the same places as a map file.'],
  limits: ['This was a simulation.'],
}
