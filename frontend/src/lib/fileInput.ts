/**
 * Put a dropped file into the native file input, so the input and the
 * "Selected" text agree. Uses DataTransfer where the browser supports it and
 * checks that the input really holds the file; otherwise the input is cleared
 * (it cannot show a file it does not hold). Returns whether the input holds it.
 */
export function putFileInInput(input: HTMLInputElement | null, file: File): boolean {
  if (!input) return false
  try {
    const transfer = new DataTransfer()
    transfer.items.add(file)
    input.files = transfer.files
    if (input.files?.length === 1 && input.files[0] === file) return true
  } catch {
    // DataTransfer is not available (older browsers, test environments): fall back below.
  }
  input.value = ''
  return false
}
