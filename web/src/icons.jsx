/** Line icons, drawn for this app. */
const SHAPES = {
  ride: <><circle cx="5.5" cy="17" r="3" /><circle cx="18.5" cy="17" r="3" /><path d="M8.5 17h5.5l2.5-7M13.5 5H16l2.5 12M3.5 12H9l2 5" /></>,
  report: <><path d="M3 8h4l1.5-3h7L17 8h4v11H3Z" /><circle cx="12" cy="13" r="3.5" /></>,
  map: <><path d="M12 21s6.5-6 6.5-11a6.5 6.5 0 0 0-13 0c0 5 6.5 11 6.5 11Z" /><circle cx="12" cy="10" r="2.3" /></>,
  water: <><path d="M3 15q2.25-2.4 4.5 0t4.5 0 4.5 0 4.5 0M3 20q2.25-2.4 4.5 0t4.5 0 4.5 0 4.5 0" /><path d="M12 3v7M8.8 7.2 12 10.4l3.2-3.2" /></>,
}
export default function Icon({ name }) {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">{SHAPES[name]}</svg>
}
