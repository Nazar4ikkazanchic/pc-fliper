import React from 'react'
import {
  Cpu, CircuitBoard, MemoryStick, HardDrive, Zap, Box, Fan, Monitor, Package, Flame, X,
} from 'lucide-react'
import type { Listing } from './types'

export const CAT_ICON: Record<string, React.ComponentType<{ size?: number | string; className?: string }>> = {
  GPU: Monitor, CPU: Cpu, 'Материнські плати': CircuitBoard, RAM: MemoryStick,
  SSD: HardDrive, 'Блоки живлення': Zap, Корпуси: Box, Охолодження: Fan, Комплекти: Package,
}

export function ScoreBadge({ score, big }: { score: number; big?: boolean }) {
  const gold = score >= 9
  const good = score >= 7
  const mid = score >= 5
  const cls = gold
    ? 'bg-gold/15 text-gold border-gold/40 gold-glow'
    : good ? 'bg-mint/10 text-mint border-mint/30'
      : mid ? 'bg-amberx/10 text-amberx border-amberx/30'
        : 'bg-danger/10 text-danger border-danger/30'
  return (
    <span className={`inline-flex items-center gap-1 border rounded-lg font-bold font-mono ${cls} ${big ? 'px-2.5 py-1 text-base' : 'px-1.5 py-0.5 text-xs'}`}>
      {gold && <Flame size={big ? 16 : 12} />}
      {score.toFixed(1)}<span className="opacity-50 font-normal">/10</span>
    </span>
  )
}

export function Photo({ l, h = 'h-36' }: { l: Listing; h?: string }) {
  const Icon = CAT_ICON[l.category] || Package
  const real = l.photo && l.photo.startsWith('http')
  return (
    <div className={`${h} w-full rounded-lg overflow-hidden bg-panel2 border border-edge/60 flex items-center justify-center relative`}>
      {real ? (
        <img src={l.photo} alt={l.title} className="w-full h-full object-cover" loading="lazy"
          onError={e => { (e.target as HTMLImageElement).style.display = 'none' }} />
      ) : (
        <div className="flex flex-col items-center gap-1.5 text-muted">
          <Icon size={34} className={l.is_bundle ? 'text-amberx/70' : 'text-edge'} />
          <span className="text-[10px] uppercase tracking-widest">{l.category}</span>
        </div>
      )}
      {l.is_bundle && (
        <span className="absolute top-2 left-2 chip bg-amberx/15 text-amberx border border-amberx/40">
          <Flame size={11} /> КОМПЛЕКТ
        </span>
      )}
      {l.source === 'demo' && (
        <span className="absolute bottom-2 right-2 chip bg-edge/60 text-muted">демо</span>
      )}
    </div>
  )
}

export function Flags({ red, green, max = 4 }: { red: string[]; green: string[]; max?: number }) {
  return (
    <div className="flex flex-wrap gap-1">
      {green.slice(0, max).map((g, i) => (
        <span key={'g' + i} className="chip bg-mint/10 text-mint border border-mint/20">✓ {g}</span>
      ))}
      {red.slice(0, max).map((r, i) => (
        <span key={'r' + i} className="chip bg-danger/10 text-danger border border-danger/20">⚠ {r}</span>
      ))}
    </div>
  )
}

export function Stat({ label, value, sub, tone = 'default', icon }: {
  label: string; value: React.ReactNode; sub?: React.ReactNode
  tone?: 'default' | 'mint' | 'gold' | 'danger'; icon?: React.ReactNode
}) {
  const color = { default: 'text-gray-100', mint: 'text-mint', gold: 'text-gold', danger: 'text-danger' }[tone]
  return (
    <div className="card p-4">
      <div className="flex items-center justify-between text-xs text-soft mb-1.5">
        <span>{label}</span>{icon}
      </div>
      <div className={`text-xl sm:text-2xl font-bold font-mono ${color}`}>{value}</div>
      {sub && <div className="text-[11px] text-muted mt-1">{sub}</div>}
    </div>
  )
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label?: string }) {
  return (
    <button type="button" onClick={() => onChange(!checked)} className="flex items-center gap-2 cursor-pointer group">
      <span className={`w-9 h-5 rounded-full relative transition-colors ${checked ? 'bg-mint/70' : 'bg-edge'}`}>
        <span className={`absolute top-0.5 w-4 h-4 rounded-full bg-white transition-all ${checked ? 'left-[18px]' : 'left-0.5'}`} />
      </span>
      {label && <span className="text-sm text-soft group-hover:text-gray-200">{label}</span>}
    </button>
  )
}

export function Modal({ title, onClose, children, wide }: {
  title: string; onClose: () => void; children: React.ReactNode; wide?: boolean
}) {
  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-end sm:items-center justify-center p-0 sm:p-6" onClick={onClose}>
      <div className={`card w-full ${wide ? 'max-w-3xl' : 'max-w-lg'} max-h-[88vh] overflow-y-auto rounded-b-none sm:rounded-b-xl`}
        onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-4 py-3 border-b border-edge sticky top-0 bg-panel z-10">
          <h3 className="font-semibold text-sm">{title}</h3>
          <button className="btn-ghost !p-1.5" onClick={onClose}><X size={15} /></button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  )
}

export function Empty({ text }: { text: string }) {
  return <div className="card p-8 text-center text-muted text-sm">{text}</div>
}

export function Section({ title, right, children }: { title: React.ReactNode; right?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <h2 className="text-sm font-semibold text-gray-300 uppercase tracking-wider">{title}</h2>
        {right}
      </div>
      {children}
    </section>
  )
}

export function Progress({ value, max }: { value: number; max: number }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0
  return (
    <div className="h-1.5 bg-edge rounded-full overflow-hidden">
      <div className="h-full bg-mint transition-all duration-500" style={{ width: `${pct}%` }} />
    </div>
  )
}

export function Spinner({ size = 16 }: { size?: number }) {
  return (
    <svg className="animate-spin text-mint" width={size} height={size} viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" className="opacity-20" />
      <path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  )
}
