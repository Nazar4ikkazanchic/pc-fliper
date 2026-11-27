import { useEffect, useMemo, useState } from 'react'
import { Play, LayoutGrid, List, Search, SlidersHorizontal, ChevronDown, ChevronUp } from 'lucide-react'
import { api, errorMessage } from '../api'
import { useApp } from '../ctx'
import type { Listing } from '../types'
import { CATEGORIES, SCAN_CATEGORIES } from '../types'
import { Section, Toggle, Empty } from '../ui'
import ListingCard from '../components/ListingCard'
import ScanPanel from '../components/ScanPanel'

const SORTS = [
  { id: 'score', label: 'За оцінкою 10 → 0' },
  { id: 'discount', label: 'За вигодою %' },
  { id: 'new', label: 'За новизною' },
  { id: 'price_asc', label: 'Ціна ↑' },
  { id: 'price_desc', label: 'Ціна ↓' },
]

const BOARD_GROUPS = ['Комплекти', 'GPU', 'CPU', 'Материнські плати', 'RAM', 'SSD', 'Блоки живлення', 'Корпуси', 'Охолодження']

export default function Sniper() {
  const { settings, refreshKey, toast, scan } = useApp()
  const [listings, setListings] = useState<Listing[]>([])
  const [view, setView] = useState<'board' | 'list'>('list')
  const [tab, setTab] = useState('Усі')
  const [sort, setSort] = useState('score')
  const [hideRisky, setHideRisky] = useState(false)
  const [q, setQ] = useState('')
  const [cfgOpen, setCfgOpen] = useState(true)

  // scan config
  const [cats, setCats] = useState<string[]>(['GPU', 'CPU', 'Комплекти'])
  const [queries, setQueries] = useState('')
  const [pmin, setPmin] = useState(300)
  const [pmax, setPmax] = useState(6000)
  const [depth, setDepth] = useState(120)
  const [deliveryOnly, setDeliveryOnly] = useState(false)
  const [profile, setProfile] = useState('balanced')
  const [region,setRegion]=useState('')

  useEffect(() => {
    if (settings) {
      setPmin(settings.scan_price_min); setPmax(settings.scan_price_max)
      setDepth(settings.scan_min_listings); setDeliveryOnly(settings.scan_delivery_only)
      setProfile(settings.scan_profile); setHideRisky(settings.hide_risky);setRegion(settings.scan_region||'')
    }
  }, [settings])

  async function load() {
    const data = await api.get<Listing[]>('/api/listings?limit=500')
    setListings(data)
  }
  useEffect(() => { load().catch(e => toast(errorMessage(e),'err')) }, [refreshKey])

  async function startScan() {
    try { await api.put('/api/settings', { data: { scan_profile: profile, scan_min_listings: depth, scan_region: region } })
    await api.post('/api/scan/components', {
      categories: cats,
      queries: queries.split(',').map(s => s.trim()).filter(Boolean),
      price_min: pmin, price_max: pmax, delivery_only: deliveryOnly, region,
      min_listings: depth,
    })
    toast('Глибоке сканування запущено', 'ok');setCfgOpen(false)
    }catch(e){toast(errorMessage(e),'err')}
  }

  const filtered = useMemo(() => {
    let arr = listings
    if (hideRisky) arr = arr.filter(l => l.score >= 5)
    if (q) arr = arr.filter(l => (l.title + l.normalized_model).toLowerCase().includes(q.toLowerCase()))
    if (tab !== 'Усі') arr = arr.filter(l => tab === 'Комплекти' ? l.is_bundle : (l.category === tab && !l.is_bundle))
    const sorters: Record<string, (a: Listing, b: Listing) => number> = {
      score: (a, b) => b.score - a.score,
      discount: (a, b) => b.discount_pct - a.discount_pct,
      new: (a, b) => (b.posted_at || '').localeCompare(a.posted_at || ''),
      price_asc: (a, b) => a.price - b.price,
      price_desc: (a, b) => b.price - a.price,
    }
    return [...arr].sort(sorters[sort])
  }, [listings, tab, sort, hideRisky, q])

  const running = scan.components.running

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-lg font-bold">Парсер комплектуючих</h1>
          <p className="text-xs text-muted">Deep Component Sniper · магазини → OLX → ШІ-оцінка 0–10</p>
        </div>
        <div className="flex rounded-lg border border-edge overflow-hidden">
          <button className={`btn !rounded-none ${view === 'board' ? 'bg-mint/15 text-mint' : 'text-soft'}`} onClick={() => setView('board')}>
            <LayoutGrid size={14} /> Overview Board
          </button>
          <button className={`btn !rounded-none ${view === 'list' ? 'bg-mint/15 text-mint' : 'text-soft'}`} onClick={() => setView('list')}>
            <List size={14} /> Детальний список
          </button>
        </div>
      </div>

      {/* Конфіг скану */}
      <div className="card">
        <button className="w-full flex items-center justify-between px-4 py-3" onClick={() => setCfgOpen(o => !o)}>
          <span className="flex items-center gap-2 text-sm font-semibold"><SlidersHorizontal size={15} className="text-mint" /> Глибоке налаштування сканування</span>
          {cfgOpen ? <ChevronUp size={15} className="text-muted" /> : <ChevronDown size={15} className="text-muted" />}
        </button>
        {cfgOpen && (
          <div className="px-4 pb-4 space-y-4 border-t border-edge pt-4">
            <div>
              <label className="lbl">Категорії (клік — вкл/викл, порожньо = всі)</label>
              <div className="flex flex-wrap gap-1.5">
                {SCAN_CATEGORIES.map(c => (
                  <button key={c} onClick={() => setCats(s => s.includes(c) ? s.filter(x => x !== c) : [...s, c])}
                    className={`chip border !text-xs !px-2.5 !py-1 ${cats.includes(c) ? 'bg-mint/15 text-mint border-mint/40' : 'bg-panel2 text-soft border-edge hover:border-mint/30'}`}>
                    {c === 'Комплекти' ? '🔥 Комплекти (MB+CPU+RAM)' : c}
                  </button>
                ))}
              </div>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="lg:col-span-2">
                <label className="lbl">Пошукові запити / цільові моделі (через кому, порожньо = авто по категоріях)</label>
                <input className="inp" placeholder="RX 580, GTX 1060, Ryzen 5 2600, AM4 комплект" value={queries} onChange={e => setQueries(e.target.value)} />
              </div>
              <div>
                <label className="lbl">Ціна від, грн</label>
                <input className="inp" type="number" value={pmin} onChange={e => setPmin(+e.target.value)} />
              </div>
              <div>
                <label className="lbl">Ціна до, грн</label>
                <input className="inp" type="number" value={pmax} onChange={e => setPmax(+e.target.value)} />
              </div>
            </div>
            <div className="grid sm:grid-cols-3 gap-3 items-end">
              <div>
                <label className="lbl">Глибина: мінімум оголошень — <b className="text-mint">{depth}</b></label>
                <input type="range" min={50} max={300} step={10} value={depth} onChange={e => setDepth(+e.target.value)} className="w-full accent-emerald-500" />
              </div>
              <div>
                <label className="lbl">Швидкість / антибан-профіль</label>
                <select className="inp" value={profile} onChange={e => setProfile(e.target.value)}>
                  <option value="careful">Обережний (~8–12 хв / 100+)</option>
                  <option value="balanced">Збалансований (~5–8 хв)</option>
                  <option value="fast">Швидкий (ризикованіше)</option>
                </select>
              </div>
              <div className="flex items-center gap-4 pb-1">
                <Toggle checked={deliveryOnly} onChange={setDeliveryOnly} label="Лише з OLX Доставкою" />
              </div>
            </div>
            <div><label className="lbl">Місто / регіон (збіг із текстом локації; порожньо = вся Україна)</label><input className="inp max-w-md" value={region} onChange={e=>setRegion(e.target.value)} placeholder="Київ, Львівська область…"/></div>
            <button className="btn-primary" onClick={startScan} disabled={running}>
              <Play size={15} /> {running ? 'Скан уже виконується…' : `Запустити глибоке сканування (${depth}+ оголошень)`}
            </button>
          </div>
        )}
      </div>

      <ScanPanel kind="components" />

      {/* Фільтри */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[180px] max-w-xs">
          <Search size={14} className="absolute left-2.5 top-2.5 text-muted" />
          <input className="inp !pl-8" placeholder="Пошук по назві/моделі…" value={q} onChange={e => setQ(e.target.value)} />
        </div>
        <select className="inp !w-auto" value={sort} onChange={e => setSort(e.target.value)}>
          {SORTS.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}
        </select>
        <Toggle checked={hideRisky} onChange={setHideRisky} label="Приховати ризикові (<5.0)" />
        <span className="text-xs text-muted ml-auto font-mono">{filtered.length} лотів</span>
      </div>

      {view === 'list' ? (
        <>
          <div className="flex gap-1.5 overflow-x-auto pb-1 -mx-1 px-1">
            {CATEGORIES.map(c => (
              <button key={c} onClick={() => setTab(c)}
                className={`chip border whitespace-nowrap !text-xs !px-3 !py-1.5 ${tab === c ? 'bg-mint/15 text-mint border-mint/40' : 'bg-panel text-soft border-edge hover:text-gray-200'}`}>
                {c === 'Комплекти' ? '🔥 Комплекти' : c}
                <span className="opacity-50 ml-1">
                  {c === 'Усі' ? listings.length : listings.filter(l => c === 'Комплекти' ? l.is_bundle : l.category === c && !l.is_bundle).length}
                </span>
              </button>
            ))}
          </div>
          {filtered.length === 0 ? <Empty text="Нічого не знайдено. Запусти скан або завантаж демо-дані в Налаштуваннях." /> : (
            <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
              {filtered.map(l => <ListingCard key={l.id} l={l} onChanged={load} />)}
            </div>
          )}
        </>
      ) : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {BOARD_GROUPS.map(g => {
            const items = filtered.filter(l => g === 'Комплекти' ? l.is_bundle : l.category === g && !l.is_bundle).slice(0, 3)
            if (items.length === 0) return null
            const total = listings.filter(l => g === 'Комплекти' ? l.is_bundle : l.category === g && !l.is_bundle).length
            return (
              <Section key={g}
                title={<span>{g === 'Комплекти' ? '🔥 Спецпропозиції / Комплекти' : g} <span className="text-muted font-normal">({total})</span></span>}
                right={<button className="btn-ghost !text-[11px]" onClick={() => { setTab(g); setView('list') }}>Всі →</button>}>
                <div className="space-y-2.5">
                  {items.map(l => <ListingCard key={l.id} l={l} compact onChanged={load} />)}
                </div>
              </Section>
            )
          })}
        </div>
      )}
    </div>
  )
}
