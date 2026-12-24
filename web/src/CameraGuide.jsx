import { startHere } from './focus.js'

// Never ask the person to go closer or to move to a better spot.
const RETAKE = "Stay where you are and take it again. Don't walk through the water."
const PROBLEMS = {
  blurred: `This photo is blurred. Hold the phone still. ${RETAKE}`,
  dark: `This photo is too dark. ${RETAKE}`,
  unreadable: `Can't read this photo. ${RETAKE}`,
  heic: `DryDay can't read HEIC photos. Set your camera app to save photos as JPEG. ${RETAKE}`,
}

export default function CameraGuide({ street, problem, onPhoto, onChangeStreet }) {
  function choose(event) {
    const [file] = event.target.files
    event.target.value = '' // so the same photo can be picked again
    if (file) onPhoto(file)
  }

  return (
    <>
      {problem && <p ref={startHere} tabIndex={-1} role="alert" className="warning">{PROBLEMS[problem]}</p>}
      <h2 ref={problem ? undefined : startHere} tabIndex={-1}>Take one photo of {street.id}</h2>
      <ul>
        <li>Stay on dry ground.</li>
        <li>Point along the lane, not straight at a wall.</li>
        <li>Include buildings and signs, not only water.</li>
        <li>Don't zoom.</li>
      </ul>
      {/* The phone's own camera app, for full-size photos. Some keep the focal length in the file.
          iPhones should send a new JPEG without it (WebKit's WKFileUploadPanel.mm). Then it is estimated. */}
      <label className="button primary">
        Take the photo
        <input type="file" accept="image/*" capture="environment" onChange={choose} />
      </label>
      <button onClick={onChangeStreet}>Change street</button>
    </>
  )
}
