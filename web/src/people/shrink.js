const SIDE_PX = 1600 // what the server keeps

/**
 * A smaller copy for a slow mobile network. Drawing it again also leaves the hidden location data
 * on the phone. Gives the original back if the browser can't do it, then the server cleans it.
 */
export async function shrink(file) {
  let bitmap
  try {
    bitmap = await createImageBitmap(file)
    const scale = Math.min(1, SIDE_PX / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    const context = canvas.getContext('2d')
    context.imageSmoothingQuality = 'high'
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.85))
    return blob ? new File([blob], 'drain.jpg', { type: 'image/jpeg' }) : file
  } catch {
    return file
  } finally {
    bitmap?.close()
  }
}
