import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const CREDIT = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
const pair = ({ lat, lon }) => [lat, lon]

/** The street map. It never colours a road as good, only marks known drains. */
export default function RideMap({ route, drains, rider, heading, target, start, onPick }) {
  const box = useRef(null)
  const map = useRef(null)
  const pick = useRef(onPick)
  const dot = useRef(null)
  pick.current = onPick

  useEffect(() => {
    // No zoom animation, because one can outlive the map and fail.
    const view = L.map(box.current, { zoomControl: false, zoomAnimation: false }).setView(pair(start), 15)
    L.tileLayer(TILES, { attribution: CREDIT, maxZoom: 19 }).addTo(view)
    view.on('click', ({ latlng }) => pick.current?.({ lat: latlng.lat, lon: latlng.lng }))
    const resized = new ResizeObserver(() => view.invalidateSize())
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

  useEffect(() => {
    if (!route) return
    const line = route.points.map(pair)
    const layers = [
      L.polyline(line, { color: '#fff', weight: 11, interactive: false }).addTo(map.current),
      L.polyline(line, { color: '#1f5fd0', weight: 6, interactive: false }).addTo(map.current),
    ]
    if (!dot.current) map.current.fitBounds(layers[1].getBounds(), { padding: [30, 30], animate: false })
    return () => layers.forEach((layer) => layer.remove())
  }, [route])

  useEffect(() => {
    const layers = drains.map((drain) =>
      L.marker(pair(drain), {
        interactive: false,
        icon: L.divIcon({ className: `drain-pin ${drain.trust}`, html: drain.trust === 'reported' ? '?' : '!', iconSize: [28, 28] }),
      }).addTo(map.current),
    )
    return () => layers.forEach((layer) => layer.remove())
  }, [drains])

  useEffect(() => {
    if (!target) return
    const flag = L.marker(pair(target), {
      interactive: false,
      icon: L.divIcon({ className: 'target-pin', iconSize: [22, 22] }),
    }).addTo(map.current)
    if (!route) map.current.setView(pair(target))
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

  return <div ref={box} className="ride-map" role="application" aria-label="Street map" />
}
