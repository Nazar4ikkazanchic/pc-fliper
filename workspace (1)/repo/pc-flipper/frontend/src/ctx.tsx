import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { api, errorMessage, playGoldSound, wsUrl } from './api'
import type { Part, ScanState, Settings } from './types'

export type PageId = 'dashboard' | 'sniper' | 'market' | 'builder' | 'finance' | 'settings'

interface Toast { id: number; msg: string; kind: 'ok' | 'warn' | 'gold' | 'err' }
export interface LogLine { ts?: string; msg: string; level?: string }

interface Ctx {
  page: PageId
  go: (p: PageId) => void
  settings: Settings | null
  reloadSettings: () => Promise<void>
  saveSettings: (patch: Partial<Settings>) => Promise<void>
  toast: (msg: string, kind?: Toast['kind']) => void
  toasts: Toast[]
  logs: LogLine[]
  scan: { components: ScanState; market: ScanState }
  refreshKey: number
  bump: () => void
  builderPick: Part | null
  addToBuilder: (p: Part) => void
  consumePick: () => Part | null
}

const AppCtx = createContext<Ctx>(null as unknown as Ctx)
export const useApp = () => useContext(AppCtx)

const emptyScan: ScanState = { running: false, stage: '', processed: 0, total: 0, found: 0, started_at: null }

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [page, setPage] = useState<PageId>('dashboard')
  const [settings, setSettings] = useState<Settings | null>(null)
  const [toasts, setToasts] = useState<Toast[]>([])
  const [logs, setLogs] = useState<LogLine[]>([])
  const [scan, setScan] = useState({ components: emptyScan, market: emptyScan })
  const [refreshKey, setRefreshKey] = useState(0)
  const pickRef = useRef<Part | null>(null)
  const [builderPick, setBuilderPick] = useState<Part | null>(null)
  const soundRef = useRef(true)

  const toast = useCallback((msg: string, kind: Toast['kind'] = 'ok') => {
    const id = Date.now() + Math.random()
    setToasts(t => [...t.slice(-4), { id, msg, kind }])
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), 4000)
  }, [])

  const reloadSettings = useCallback(async () => {
    const s = await api.get<Settings>('/api/settings')
    setSettings(s)
    soundRef.current = s.sound_enabled
  }, [])

  const saveSettings = useCallback(async (patch: Partial<Settings>) => {
    const current = settings || await api.get<Settings>('/api/settings')
    const s = await api.put<Settings>('/api/settings', { data: { ...current, ...patch } })
    setSettings(s)
    soundRef.current = s.sound_enabled
  }, [settings])

  useEffect(() => {
    reloadSettings().catch(() => toast('Бекенд недоступний', 'err'))
    api.get<typeof scan>('/api/scan/status').then(setScan).catch(() => {})
    const poll=setInterval(()=>api.get<typeof scan>('/api/scan/status').then(setScan).catch(()=>{}),15000)
    let ws: WebSocket | null = null
    let closed = false
    let retry: ReturnType<typeof setTimeout>
    const connect = () => {
      ws = new WebSocket(wsUrl())
      ws.onmessage = e => {
        try {
          const ev = JSON.parse(e.data)
          if (ev.type === 'log') setLogs(l => [...l.slice(-199), ev])
          else if (ev.type === 'history') setLogs(ev.logs || [])
          else if (ev.type === 'scan_progress') setScan(s => ({ ...s, [ev.kind]: { ...ev } }))
          else if (ev.type === 'scan_done') setRefreshKey(k => k + 1)
          else if (ev.type === 'alert') {
            toast(ev.msg, 'gold')
            if (soundRef.current) playGoldSound()
          }
        } catch { /* ignore */ }
      }
      ws.onclose = () => { if (!closed) retry = setTimeout(connect, 3000) }
      ws.onerror = () => ws?.close()
    }
    connect()
    return () => { closed = true; clearTimeout(retry); clearInterval(poll); ws?.close() }
  }, [reloadSettings, toast])

  const addToBuilder = useCallback((p: Part) => {
    pickRef.current = p
    setBuilderPick(p)
    setPage('builder')
  }, [])

  const consumePick = useCallback(() => {
    const p = pickRef.current
    pickRef.current = null
    setBuilderPick(null)
    return p
  }, [])

  return (
    <AppCtx.Provider value={{
      page, go: setPage, settings, reloadSettings, saveSettings, toast, toasts, logs, scan,
      refreshKey, bump: () => setRefreshKey(k => k + 1), builderPick, addToBuilder, consumePick,
    }}>
      {children}
    </AppCtx.Provider>
  )
}
