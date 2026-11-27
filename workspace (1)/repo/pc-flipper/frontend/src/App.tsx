import React, { useEffect, useState } from 'react'
import { LayoutDashboard, Radar, LineChart, Wrench, Wallet, Settings as SettingsIcon, Activity } from 'lucide-react'
import { AppProvider, useApp, type PageId } from './ctx'
import Dashboard from './pages/Dashboard'
import Sniper from './pages/Sniper'
import Market from './pages/Market'
import Builder from './pages/Builder'
import Finance from './pages/Finance'
import SettingsPage from './pages/Settings'
import Login from './Login'
import { api } from './api'

const NAV: { id: PageId; label: string; short: string; icon: React.ComponentType<{ size?: number | string }> }[] = [
  { id: 'dashboard', label: 'Дашборд', short: 'Головна', icon: LayoutDashboard },
  { id: 'sniper', label: 'Парсер комплектуючих', short: 'Снайпер', icon: Radar },
  { id: 'market', label: 'Парсер продажів ПК', short: 'Ринок', icon: LineChart },
  { id: 'builder', label: 'Конструктор ПК', short: 'Збірка', icon: Wrench },
  { id: 'finance', label: 'Мої збірки та фінанси', short: 'Фінанси', icon: Wallet },
  { id: 'settings', label: 'Налаштування', short: 'Опції', icon: SettingsIcon },
]

function Toasts() {
  const { toasts } = useApp()
  const cls = {
    ok: 'border-mint/40 text-mint', warn: 'border-amberx/40 text-amberx',
    gold: 'border-gold/50 text-gold gold-glow', err: 'border-danger/40 text-danger',
  }
  return (
    <div className="fixed bottom-20 md:bottom-5 right-4 z-[60] space-y-2 max-w-[92vw] sm:max-w-sm">
      {toasts.map(t => (
        <div key={t.id} className={`toast-in card ${cls[t.kind]} px-4 py-2.5 text-sm bg-panel/95 backdrop-blur`}>
          {t.msg}
        </div>
      ))}
    </div>
  )
}

function Shell() {
  const { page, go, scan } = useApp()
  const running = scan.components.running || scan.market.running
  const Page = { dashboard: Dashboard, sniper: Sniper, market: Market, builder: Builder, finance: Finance, settings: SettingsPage }[page]
  return (
    <div className="min-h-screen">
      {/* Sidebar desktop */}
      <aside className="hidden md:flex fixed left-0 top-0 bottom-0 w-60 flex-col border-r border-edge bg-panel2/60 z-40">
        <div className="px-5 py-5 border-b border-edge">
          <div className="flex items-center gap-2">
            <svg width="26" height="26" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#0B0F19" stroke="#1F2937"/><path d="M8 20l5-6 4 3 7-9" stroke="#10B981" strokeWidth="2.5" fill="none" strokeLinecap="round" strokeLinejoin="round"/></svg>
            <div>
              <div className="font-bold text-sm leading-tight">PC FLIPPER</div>
              <div className="text-[10px] text-muted tracking-widest uppercase">CRM · AI Sniper</div>
            </div>
          </div>
        </div>
        <nav className="flex-1 py-3 px-3 space-y-1">
          {NAV.map(n => (
            <button key={n.id} onClick={() => go(n.id)}
              className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm transition-colors ${
                page === n.id ? 'bg-mint/10 text-mint border border-mint/20' : 'text-soft hover:text-gray-200 hover:bg-edge/30 border border-transparent'}`}>
              <n.icon size={17} />
              <span className="text-left leading-tight">{n.label}</span>
            </button>
          ))}
        </nav>
        <div className="px-5 py-4 border-t border-edge text-[11px] text-muted flex items-center gap-2">
          <Activity size={13} className={running ? 'text-mint animate-pulse' : ''} />
          {running ? 'Парсер працює…' : 'Парсери в режимі очікування'}
        </div>
      </aside>

      {/* Mobile header */}
      <header className="md:hidden sticky top-0 z-40 bg-ink/90 backdrop-blur border-b border-edge px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <svg width="22" height="22" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#0B0F19" stroke="#1F2937"/><path d="M8 20l5-6 4 3 7-9" stroke="#10B981" strokeWidth="2.5" fill="none" strokeLinecap="round" strokeLinejoin="round"/></svg>
          <span className="font-bold text-sm">PC FLIPPER</span>
        </div>
        <span className="text-xs text-muted">{NAV.find(n => n.id === page)?.label}</span>
      </header>

      <main className="md:ml-60 px-4 sm:px-6 py-5 pb-24 md:pb-8 max-w-[1500px]">
        <Page />
      </main>

      {/* Mobile bottom nav */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-panel/95 backdrop-blur border-t border-edge grid grid-cols-6">
        {NAV.map(n => (
          <button key={n.id} onClick={() => go(n.id)}
            className={`flex flex-col items-center gap-0.5 py-2 text-[9px] ${page === n.id ? 'text-mint' : 'text-muted'}`}>
            <n.icon size={18} />
            {n.short}
          </button>
        ))}
      </nav>
      <Toasts />
    </div>
  )
}

function AuthGate() {
  const [auth,setAuth]=useState<boolean|null>(null)
  const check=()=>api.get('/api/settings').then(()=>setAuth(true)).catch(e=>setAuth(e.status===401?false:null))
  useEffect(()=>{void check()},[])
  if(auth===null)return <div className="min-h-screen flex items-center justify-center text-soft">Перевірка локального сервера… <button className="btn-ghost ml-3" onClick={check}>Повторити</button></div>
  if(!auth)return <Login onSuccess={()=>setAuth(true)}/>
  return <AppProvider><Shell/></AppProvider>
}
export default function App() { return <AuthGate/> }
