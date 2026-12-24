// Never ask the person to go closer or to move to a better spot.
const PROBLEMS = {
  blurred: 'This photo is blurred. Stay where you are, hold the phone still and take it again.',
  dark: "This photo is too dark. Stay where you are and take it again. If it stays too dark, don't walk through the water.",
  unreadable: "Can't read this photo. Stay where you are and take it again.",
}

export default function CameraGuide({ street, problem, onPhoto, onChangeStreet }) {
  function choose(event) {
    const [file] = event.target.files
    event.target.value = '' // so the same photo can be picked again
    if (file) onPhoto(file)
  }

  return (
    <>
      {problem && <p role="alert" className="warning">{PROBLEMS[problem]}</p>}
      <h2>Take one photo</h2>
      <ul>
        <li>Stay on dry ground.</li>
        <li>Point along the lane, not straight at a wall.</li>
        <li>Include buildings and signs, not only water.</li>
        <li>Don't zoom.</li>
      </ul>
      {/* The phone's own camera app, because a frame from a web page has no focal length. */}
      <label className="button primary">
        Take the photo
        <input type="file" accept="image/*" capture="environment" onChange={choose} />
      </label>
      <button onClick={onChangeStreet}>Change street ({street.id})</button>
    </>
  )
}
