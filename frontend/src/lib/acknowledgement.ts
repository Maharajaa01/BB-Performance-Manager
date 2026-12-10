/** What the staff member says in the acknowledgement recording (same text as ACK_STATEMENT on the server). */
export const ACK_STATEMENT = "I have accepted the mistake. I will not repeat the mistake again."

/** Recording length limits, in seconds. */
export const EXPLANATION_MAX_SECONDS = 180
export const ACK_MAX_SECONDS = 60

export const AUDIO_MAX_BYTES = 5 * 1024 * 1024
const AUDIO_EXTENSIONS = ["webm", "ogg", "oga", "opus", "m4a", "mp4", "aac", "mp3", "wav"]

/** An error message when the recording cannot be uploaded, otherwise "". Mirrors the server check. */
export function audioProblem(f: File): string {
	const ext = (f.name.split(".").pop() || "").toLowerCase()
	if (!AUDIO_EXTENSIONS.includes(ext)) return "Record the audio as WebM, OGG, M4A, MP3 or WAV."
	if (!f.size) return "The recording is empty."
	if (f.size > AUDIO_MAX_BYTES) return "The recording is larger than 5 MB."
	return ""
}
