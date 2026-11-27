import { useState } from 'react'
import { ExternalLink, Copy, Ban, Plus, MessageSquareText, ChevronDown, ChevronUp, Truck, Star, MapPin } from 'lucide-react'
import type { Listing, Part } from '../types'
import { fmt } from '../types'
import { api, copyText, errorMessage } from '../api'
import { useApp } from '../ctx'
import { Photo, ScoreBadge, Flags } from '../ui'

const SLOT_BY_CAT: Record<string, string> = {
  GPU: 'GPU', CPU: 'CPU', 'Материнські плати': 'Материнська плата', RAM: 'RAM',
  SSD: 'SSD', 'Блоки живлення': 'Блок живлення', Корпуси: 'Корпус', Охолодження: 'Охолодження',
  Комплекти: 'Комплект',
}

const KILLERS = [
  { kind: 'aggressive', label: '💸 Агресивний торг' },
  { kind: 'tests', label: '🧪 Запит тестів' },
  { kind: 'fast', label: '⚡ Швидкий викуп сьогодні' },
  { kind: 'ai', label: '🤖 ШІ-повідомлення' },
]

export default function ListingCard({ l, onChanged, compact }: { l: Listing; onChanged?: () => void; compact?: boolean }) {
  const { toast, addToBuilder } = useApp()
  const [killerOpen, setKillerOpen] = useState(false)
  const [text, setText] = useState('')
  const [loadingKind, setLoadingKind] = useState('')
  const [showDesc, setShowDesc] = useState(false)
  const [blOpen, setBlOpen] = useState(false)

  const savings = l.is_bundle && l.bundle_separate_value > l.price ? l.bundle_separate_value - l.price : 0

  async function killer(kind: string) {
    setLoadingKind(kind)
    setKillerOpen(true)
    try {
      const r = await api.get<{ text: string }>(`/api/listings/${l.id}/killer?kind=${kind}`)
      setText(r.text)
      if (l.url && l.source==='olx') window.open(l.url, '_blank', 'noopener,noreferrer')
      const ok = await copyText(r.text)
      toast(ok ? 'Скопійовано! Вставляй продавцю в чат OLX' : 'Текст готовий — скопіюй вручну', ok ? 'ok' : 'warn')
    } catch(e) {
      toast(errorMessage(e), 'err')
    } finally {
      setLoadingKind('')
    }
  }

  function addPart() {
    const part: Part = {
      slot: l.is_bundle ? 'Комплект' : SLOT_BY_CAT[l.category] || 'Інше',
      name: l.normalized_model || l.title,
      price: l.price,
      seller: l.seller_name || `Продавець ${l.olx_id}`,
      listing_id: l.id, url: l.url,
      bundle_items: l.bundle_items, score: l.score,
    }
    addToBuilder(part)
    toast('Додано в Конструктор ПК')
  }

  async function blacklist(mode: 'listing' | 'seller') {
    try {await api.post(`/api/listings/${l.id}/blacklist`, { mode })
    toast(mode === 'seller' ? `Продавця ${l.seller_name} внесено в чорний список` : 'Лот приховано назавжди', 'warn')
    setBlOpen(false)
    onChanged?.()
    }catch(e){toast(errorMessage(e),'err')}
  }

  const bd = l.score_breakdown || {}
  return (
    <div className={`card p-3.5 flex flex-col gap-2.5 ${l.score >= 9 ? 'border-gold/30' : ''}`}>
      {!compact && <Photo l={l} />}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-sm font-semibold leading-snug line-clamp-2">{l.title}</div>
          <div className="text-[11px] text-muted mt-0.5">{l.normalized_model}{l.city ? ` · ${l.city}` : ''}</div>
        </div>
        <ScoreBadge score={l.score} big={!compact} />
      </div>

      <div className="flex items-baseline gap-2">
        <span className="text-lg font-bold font-mono text-gray-100">{fmt(l.price)} грн</span>
        {l.discount_pct > 0 && <span className="chip bg-mint/10 text-mint border border-mint/20">−{l.discount_pct.toFixed(0)}% до медіани</span>}
        {l.has_delivery && <span className="chip bg-sky-500/10 text-sky-400 border border-sky-500/20"><Truck size={11} /> OLX Доставка</span>}
      </div>

      {l.is_bundle && (
        <div className="rounded-lg bg-amberx/5 border border-amberx/20 px-2.5 py-2 text-[12px]">
          <div className="text-amberx font-medium mb-0.5">🔥 У комплекті: {l.bundle_items.join(' + ')}</div>
          {savings > 0 && <div className="text-soft">Окремо ~{fmt(l.bundle_separate_value)} грн → економія <span className="text-mint font-semibold">{fmt(savings)} грн</span></div>}
        </div>
      )}

      <div className="grid grid-cols-3 gap-1.5 text-center">
        <div className="rounded-lg bg-panel2 border border-edge/60 py-1.5">
          <div className="text-[9px] uppercase tracking-wider text-muted">Медіана OLX</div>
          <div className="text-xs font-mono font-semibold">{l.market_median ? fmt(l.market_median) : '—'}</div>
        </div>
        <div className="rounded-lg bg-panel2 border border-edge/60 py-1.5">
          <div className="text-[9px] uppercase tracking-wider text-muted">Топ-аналоги</div>
          <div className="text-xs font-mono font-semibold">{l.market_top_avg ? fmt(l.market_top_avg) : '—'}</div>
        </div>
        <div className="rounded-lg bg-panel2 border border-edge/60 py-1.5">
          <div className="text-[9px] uppercase tracking-wider text-muted">Новий у магазині</div>
          <div className="text-xs font-mono font-semibold">{l.store_price ? fmt(l.store_price) : '—'}</div>
        </div>
      </div>

      <div className="text-[9px] uppercase tracking-wider text-muted">{l.analysis_mode==='ai'?'ШІ-аналіз':'Локальна евристика · без ШІ'}</div>
      <p className="text-[12px] text-soft leading-relaxed">{l.ai_summary}</p>
      <Flags red={l.red_flags} green={l.green_flags} />

      {!compact && (
        <div className="flex items-center gap-2 text-[11px] text-muted">
          <Star size={11} className="text-gold/70" />
          <span>{l.seller_name || 'Продавець'}</span>
          {l.seller_since && <span>· на OLX з {l.seller_since}</span>}
          {l.seller_rating > 0 && <span>· ★{l.seller_rating}</span>}
          <span className="ml-auto flex items-center gap-1"><MapPin size={10} />{l.city}</span>
        </div>
      )}

      {/* score breakdown */}
      <div className="flex gap-1 items-center" title={`Ціна ${bd.price ?? 0}/4 · Стан ${bd.condition ?? 0}/2.5 · Продавець ${bd.seller ?? 0}/2 · Ліквідність ${bd.liquidity ?? 0}/1.5`}>
        {[['Ціна', bd.price ?? 0, 4], ['Стан', bd.condition ?? 0, 2.5], ['Продавець', bd.seller ?? 0, 2], ['Ліквід.', bd.liquidity ?? 0, 1.5]].map(([name, v, max]) => (
          <div key={name as string} className="flex-1">
            <div className="h-1 bg-edge rounded-full overflow-hidden">
              <div className="h-full bg-mint/70" style={{ width: `${((v as number) / (max as number)) * 100}%` }} />
            </div>
            <div className="text-[8px] text-muted mt-0.5 text-center">{name as string} {v}/{max}</div>
          </div>
        ))}
      </div>

      <div className="flex gap-1.5 flex-wrap">
        <button className="btn-primary flex-1 justify-center" onClick={addPart}><Plus size={14} /> В Конструктор</button>
        <button className="btn-ghost" onClick={() => setKillerOpen(o => !o)}>
          <MessageSquareText size={14} /> Кіл-фрази {killerOpen ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
        </button>
        <div className="relative">
          <button className="btn-danger" onClick={() => setBlOpen(o => !o)} title="Чорний список"><Ban size={14} /></button>
          {blOpen && (
            <div className="absolute right-0 bottom-9 z-20 card p-1.5 w-44 space-y-1 bg-panel shadow-xl">
              <button className="btn-ghost w-full justify-start !text-xs" onClick={() => blacklist('listing')}>Сховати цей лот</button>
              <button className="btn-danger w-full justify-start !text-xs" onClick={() => blacklist('seller')}>Продавця в ЧС</button>
            </div>
          )}
        </div>
        {l.url && <a className="btn-ghost" href={l.url} target="_blank" rel="noreferrer" title="Відкрити OLX"><ExternalLink size={14} /></a>}
      </div>

      {killerOpen && (
        <div className="rounded-lg border border-edge bg-panel2 p-2.5 space-y-2">
          <div className="grid grid-cols-2 gap-1.5">
            {KILLERS.map(k => (
              <button key={k.kind} className="btn-ghost !text-[11px] justify-center" disabled={!!loadingKind}
                onClick={() => killer(k.kind)}>
                {loadingKind === k.kind ? 'Генерую…' : k.label}
              </button>
            ))}
          </div>
          {text && (
            <>
              <textarea className="inp !text-[12px] min-h-[90px]" value={text} onChange={e => setText(e.target.value)} />
              <div className="flex gap-1.5">
                <button className="btn-primary flex-1 justify-center !text-xs"
                  onClick={async () => { const ok=await copyText(text);toast(ok?'Скопійовано!':'Виділіть текст і скопіюйте вручну',ok?'ok':'warn') }}>
                  <Copy size={13} /> Скопіювати текст
                </button>
                {l.url && l.source==='olx' && (
                  <a className="btn-ghost !text-xs" href={l.url} target="_blank" rel="noreferrer"><ExternalLink size={13} /> OLX</a>
                )}
              </div>
            </>
          )}
          <button className="text-[11px] text-muted hover:text-soft" onClick={() => setShowDesc(s => !s)}>
            {showDesc ? 'Сховати опис' : 'Показати повний опис'}
          </button>
          {showDesc && <p className="text-[11px] text-muted whitespace-pre-wrap max-h-40 overflow-y-auto">{l.description || 'Опис відсутній'}</p>}
        </div>
      )}
    </div>
  )
}
