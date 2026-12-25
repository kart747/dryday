import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const CREDIT = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
const pair = ({ lat, lon }) => [lat, lon]

/** The street map. It never colours a road as good, only marks known drains. */
export default function RideMap({ route, drains, rider, heading, target, start, zoom = 15, onPick, onCentre, onDrain, selected }) {
  const box = useRef(null)
  const map = useRef(null)
  const pick = useRef(onPick)
  const dot = useRef(null)
  const centred = useRef(onCentre)
  const chosen = useRef(onDrain)
  const byCode = useRef(false)
  pick.current = onPick
  centred.current = onCentre
  chosen.current = onDrain

  /** Moves the map from code. Only a move by a person may place a report. */
  function move(change) {
    byCode.current = true
    change(map.current)
    byCode.current = false
  }

  useEffect(() => {
    // No zoom animation, because one can outlive the map and fail.
    const view = L.map(box.current, { zoomControl: false, zoomAnimation: false }).setView(pair(start), zoom)
    L.tileLayer(TILES, { attribution: CREDIT, maxZoom: 19 }).addTo(view)
    view.on('click', ({ latlng }) => pick.current?.({ lat: latlng.lat, lon: latlng.lng }))
    // After every drag, flick, pinch, wheel or key. "dragend" would miss the flick and the zoom.
    view.on('moveend', () => {
      if (byCode.current) return
      const { lat, lng } = view.getCenter()
      centred.current?.({ lat, lon: lng })
    })
    const resized = new ResizeObserver(() => move(() => view.invalidateSize({ animate: false })))
    resized.observe(box.current)
    map.current = view
    return () => {
      resized.disconnect()
      view.remove()
      dot.current = null
    }
    // The start only places the first view.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // A new start moves the map, for example when GPS answers.
  useEffect(() => {
    if (!dot.current) move((view) => view.setView(pair(start), zoom, { animate: false }))
  }, [start, zoom])

  useEffect(() => {
    if (!route) return
    const line = route.points.map(pair)
    const layers = [
      L.polyline(line, { color: '#fff', weight: 11, interactive: false }).addTo(map.current),
      L.polyline(line, { color: '#1f5fd0', weight: 6, interactive: false }).addTo(map.current),
    ]
    if (!dot.current) move((view) => view.fitBounds(layers[1].getBounds(), { padding: [30, 30], animate: false }))
    return () => layers.forEach((layer) => layer.remove())
  }, [route])

  useEffect(() => {
    const layers = drains.map((drain) => {
      const name = drain.trust === 'reported' ? 'Reported drain, not confirmed' : 'Known drain'
      const pin = L.marker(pair(drain), {
        interactive: Boolean(chosen.current),
        keyboard: Boolean(chosen.current),
        title: name,
        alt: name,
        icon: L.divIcon({
          className: `drain-pin ${drain.trust}${drain.id === selected ? ' selected' : ''}`,
          html: drain.trust === 'reported' ? '?' : '!',
          iconSize: chosen.current ? [36, 36] : [28, 28],
        }),
      })
      return pin.on('click', () => chosen.current?.(drain.id)).addTo(map.current)
    })
    return () => layers.forEach((layer) => layer.remove())
  }, [drains, selected])

  useEffect(() => {
    if (!target) return
    const flag = L.marker(pair(target), {
      interactive: false,
      icon: L.divIcon({ className: 'target-pin', iconSize: [22, 22] }),
    }).addTo(map.current)
    if (!route) move((view) => view.setView(pair(target), view.getZoom(), { animate: false }))
    return () => flag.remove()
  }, [target, route])

  useEffect(() => {
    if (!rider) return
    if (!dot.current) {
      dot.current = L.marker(pair(rider), {
        interactive: false,
        zIndexOffset: 1000,
        icon: L.divIcon({ className: 'rider-pin', html: '<i></i>', iconSize: [34, 34] }),
      }).addTo(map.current)
      map.current.setView(pair(rider), 17)
    }
    dot.current.setLatLng(pair(rider))
    const arrow = dot.current.getElement().firstChild
    arrow.style.transform = `rotate(${heading ?? 0}deg)`
    arrow.hidden = heading == null
    map.current.panTo(pair(rider), { animate: false })
  }, [rider, heading])

  return (
    <div className="ride-map">
      <div ref={box} className="ride-tiles" role="application" aria-label="Street map" />
      {onCentre && <span className="cross" aria-hidden="true" />}
    </div>
  )
}
