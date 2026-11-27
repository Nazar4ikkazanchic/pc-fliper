export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}
async function req<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  try { r = await fetch(path, { method, headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined }) }
  catch { throw new ApiError(0, 'Сервер недоступний. Перевірте, чи запущено PC Flipper.') }
  if (!r.ok) {
    let message = `HTTP ${r.status}`
    try { const data = await r.json(); message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data) } catch {}
    throw new ApiError(r.status, message)
  }
  return r.json()
}
export const errorMessage = (e: unknown) => e instanceof Error ? e.message : 'Невідома помилка'
export const api = {
  get: <T>(p: string) => req<T>(p), post: <T>(p: string, b?: unknown) => req<T>(p,'POST',b ?? {}),
  put: <T>(p: string,b: unknown) => req<T>(p,'PUT',b), del: <T>(p: string) => req<T>(p,'DELETE'),
}
export function wsUrl() { return `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws` }
let audio: AudioContext | null = null
export function playGoldSound() {
  try {
    const Ctx = window.AudioContext || (window as any).webkitAudioContext
    if (!audio || audio.state === 'closed') audio = new Ctx()
    const ctx = audio!
    void ctx.resume()
    const now = ctx.currentTime
    ;[880,1108.7,1318.5].forEach((f,i) => {
      const o=ctx.createOscillator(),g=ctx.createGain(); o.type='sine';o.frequency.value=f
      g.gain.setValueAtTime(.0001,now+i*.12);g.gain.exponentialRampToValueAtTime(.15,now+i*.12+.02)
      g.gain.exponentialRampToValueAtTime(.0001,now+i*.12+.35)
      o.connect(g).connect(ctx.destination);o.start(now+i*.12);o.stop(now+i*.12+.4)
      o.onended=()=>{o.disconnect();g.disconnect()}
    })
  } catch {}
}
export async function copyText(text: string) {
  try { await navigator.clipboard.writeText(text); return true }
  catch {
    const ta=document.createElement('textarea');ta.value=text;ta.style.position='fixed';ta.style.opacity='0'
    document.body.appendChild(ta);ta.select()
    try { return document.execCommand('copy') } catch { return false } finally { ta.remove() }
  }
}
