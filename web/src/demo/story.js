/** The demo: one made-up street, and the ride on it. The drawing and the ride screen both read this. */
import { closest, measure } from '../ride/geo.js'
import sample from '../ride/sample.json'
import { danger, part } from '../ride/scenarios.js'

const street = part(sample.route, 330, 755) // straight, so the drawing needs no corner
export const line = measure(street.points)

/** Made once: a new object here would start the ride again. */
export const RIDE = {
  route: street,
  target: street.points.at(-1),
  drains: [danger(street, 165, 'drain', 'left'), danger(street, 325, 'wire', 'right')],
  simulated: { title: 'demo', path: street },
}

/** The dangers as the drawing needs them: metres along the street and which side. */
export const PLACES = RIDE.drains.map((drain) => ({ kind: drain.kind, side: drain.side, z: closest(line, drain).along }))
export const DRAIN = PLACES[0]

/** Seconds: how long a chapter stays, and when its parts begin. The ride ends when the rider arrives. */
export const CHAPTERS = [
  { id: 'dry', name: 'Dry day', seconds: 16, beats: [5, 10] },
  { id: 'rain', name: 'Rain', seconds: 10, beats: [6] },
  { id: 'ride', name: 'Ride', beats: [] },
  { id: 'reveal', name: 'Under the water', seconds: 11, beats: [5] },
  { id: 'photo', name: 'Photo check', seconds: 20, beats: [6, 12] },
  { id: 'limits', name: 'Limits', beats: [] },
]

export const CAPTIONS = {
  dry: ['On a dry day everyone can see this open drain.', 'Someone who passes it reports it once.', 'A reviewer confirms it.'],
  rain: ['Then it rains.', 'The drain is still there. Nobody can see it.'],
  ride: {
    before: 'A rider comes. The app is on, the eyes stay on the road.',
    drain: 'The phone can’t see the drain either. It knows it from the report.',
    between: 'Passed, on the far side of the lane.',
    wire: 'It also knows live wires, potholes, trenches and underpasses that flood.',
    after: 'Nothing had to be read or tapped.',
  },
  reveal: ['Back to where the voice warned about a drain on the left.', 'Take the water away: there it is.'],
  photo: [
    'On foot: one photo of the flooded street, and the app marks the drain.',
    'The same view without water. The drain is inside the mark.',
    'A street it does not know. It refuses, because a wrong mark is worse than none.',
  ],
  limits: ['This was a simulation.'],
}
