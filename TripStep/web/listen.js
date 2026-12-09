// Voice input that works in mainland China. The browser's own speech recognition sends audio to Google (blocked there),
// so we record on the phone, turn it into a small 16 kHz mono WAV here, and /api/stt has an audio model write it down.
// The microphone needs a secure page: https (run.py --lan) or localhost.

const RATE = 16000

export function canListen() {
  return !!(window.isSecureContext && navigator.mediaDevices?.getUserMedia && window.MediaRecorder && (window.AudioContext || window.webkitAudioContext))
}

// Why voice input cannot start here, as [en, zh], or null when it can.
export function listenProblem() {
  if (canListen()) return null
  if (!window.isSecureContext) return ['Voice input needs the secure (https) address of this app.', '语音输入需要使用本应用的 https 安全地址。']
  return ['This browser cannot record audio. Please type instead.', '此浏览器无法录音，请直接打字。']
}

// Starts recording once the microphone is allowed. Returns {stop, cancel, result}:
//   stop()   ends the recording; result then resolves with the transcript ('' when nothing was said)
//   cancel() ends it and throws the recording away (result resolves with '')
// onTranscribing() is called when the recording has ended and is being written down.
export async function listen({ maxSeconds = 45, onTranscribing } = {}) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } })
  const recorder = new MediaRecorder(stream)
  const chunks = []
  let cancelled = false
  let timer = null
  recorder.ondataavailable = e => { if (e.data?.size) chunks.push(e.data) }
  const stopped = new Promise(resolve => { recorder.onstop = resolve })
  const result = (async () => {
    await stopped
    clearTimeout(timer)
    stream.getTracks().forEach(t => t.stop())
    if (cancelled || !chunks.length) return ''
    onTranscribing?.()
    const wav = await toWav(new Blob(chunks, { type: recorder.mimeType || chunks[0].type }))
    const response = await fetch('/api/stt', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ audio: wav }) })
    const data = await response.json().catch(() => ({}))
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Voice recognition failed')
    return (data.text || '').trim()
  })()
  recorder.start(250)
  timer = setTimeout(() => { if (recorder.state !== 'inactive') recorder.stop() }, maxSeconds * 1000)
  const stop = () => { if (recorder.state !== 'inactive') recorder.stop() }
  return { stop, cancel() { cancelled = true; stop() }, result }
}

// Any recording the browser can decode (webm/opus on Android, mp4/aac on iPhone) → data:audio/wav at 16 kHz mono.
async function toWav(blob) {
  const Context = window.AudioContext || window.webkitAudioContext
  const context = new Context()
  let decoded
  try { decoded = await context.decodeAudioData(await blob.arrayBuffer()) } finally { context.close?.() }
  const frames = Math.max(1, Math.ceil(decoded.duration * RATE))
  const offline = new OfflineAudioContext(1, frames, RATE)
  const source = offline.createBufferSource()
  source.buffer = decoded
  source.connect(offline.destination)
  source.start()
  const samples = (await offline.startRendering()).getChannelData(0)
  return 'data:audio/wav;base64,' + base64(encodeWav(samples))
}

export function encodeWav(samples, rate = RATE) {
  const buffer = new ArrayBuffer(44 + samples.length * 2)
  const view = new DataView(buffer)
  const text = (at, s) => { for (let i = 0; i < s.length; i++) view.setUint8(at + i, s.charCodeAt(i)) }
  text(0, 'RIFF'); view.setUint32(4, 36 + samples.length * 2, true); text(8, 'WAVE')
  text(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true)
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true)
  text(36, 'data'); view.setUint32(40, samples.length * 2, true)
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  }
  return new Uint8Array(buffer)
}

function base64(bytes) {
  let out = ''
  for (let i = 0; i < bytes.length; i += 0x8000) out += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000))
  return btoa(out)
}
