import { useEffect, useState } from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell } from 'recharts'
import { Play, RefreshCw, ExternalLink, Timer, PackageCheck, Archive } from 'lucide-react'
import { api, errorMessage } from '../api'
import { useApp } from '../ctx'
import type { MarketAnalytics, PcListing } from '../types'
import { fmt, PC_STATUS } from '../types'
import { Stat, Section, Empty } from '../ui'
import ScanPanel from '../components/ScanPanel'

const tooltipStyle = { background: '#111827', border: '1px solid #1F2937', borderRadius: 8, fontSize: 12 }

export default function Market() {
  const { settings, refreshKey, toast, scan } = useApp()
  const [a, setA] = useState<MarketAnalytics | null>(null)
  const [rows, setRows] = useState<PcListing[]>([])
  const [pmin, setPmin] = useState(7000)
  const [pmax, setPmax] = useState(18000)
  const [depth, setDepth] = useState(100)
  const [statusFilter, setStatusFilter] = useState('all')
  const [demo,setDemo]=useState(true)

  useEffect(() => {
    if (settings) { setPmin(settings.market_price_min); setPmax(settings.market_price_max) }
  }, [settings])

  async function load() {
    const [an, ls] = await Promise.all([
      api.get<MarketAnalytics>(`/api/market/analytics?include_demo=${demo}`),
      api.get<PcListing[]>('/api/market/listings'),
    ])
    setA(an); setRows(ls)
  }
  useEffect(() => { load().catch(e => toast(errorMessage(e),'err')) }, [refreshKey,demo])

  async function start() {
    try {await api.post('/api/scan/market', { min_listings: depth, price_min: pmin, price_max: pmax });toast('Зліпок ринку готових ПК запущено')}
    catch(e){toast(errorMessage(e),'err')}
  }

  const filteredRows = statusFilter === 'all' ? rows : rows.filter(r => r.status === statusFilter)

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-lg font-bold">Парсер продажів ПК</h1>
          <p className="text-xs text-muted">Market Intelligence · зліпки ринку → хто купує, за скільки днів і за скільки</p>
        </div>
        <button className="btn-ghost !text-xs" onClick={async () => { await api.post('/api/market/refresh'); load() }}>
          <RefreshCw size={13} /> Оновити статуси
        </button>
      </div>

      <div className="card p-4 flex flex-wrap items-end gap-3">
        <div>
          <label className="lbl">Бюджет від, грн</label>
          <input className="inp !w-28" type="number" value={pmin} onChange={e => setPmin(+e.target.value)} />
        </div>
        <div>
          <label className="lbl">до, грн</label>
          <input className="inp !w-28" type="number" value={pmax} onChange={e => setPmax(+e.target.value)} />
        </div>
        <div>
          <label className="lbl">Оголошень у зліпку</label>
          <input className="inp !w-24" type="number" min={50} max={300} value={depth} onChange={e => setDepth(+e.target.value)} />
        </div>
        <button className="btn-primary" onClick={start} disabled={scan.market.running}>
          <Play size={14} /> {scan.market.running ? 'Сканування…' : 'Зробити зліпок ринку'}
        </button>
        <p className="text-[11px] text-muted basis-full">
          Зникло за 1–7 днів без знижок → «Ймовірно продано (швидко)». Висить 15+ днів або ціна падала двічі → «Неліквід».
        </p>
      </div>

      <div className="flex items-center justify-between gap-3"><p className="text-xs text-muted">«Продано» — лише оцінка за зникненням, не підтверджена угода.</p><label className="flex items-center gap-2 text-xs text-soft"><input type="checkbox" checked={demo} onChange={e=>setDemo(e.target.checked)}/>Показати демо-ринок</label></div>
      {demo && a && a.total>0 && <div className="text-xs text-amberx border border-amberx/20 bg-amberx/5 rounded-lg p-2">Демо-графіки навчальні. Для реальних висновків вимкніть демо; прогнози конструктора демо не використовують.</div>}
      <ScanPanel kind="market" />

      {a && (
        <>
          <div className="grid grid-cols-3 gap-3">
            <Stat label="Відстежується ПК" value={a.total} icon={<Archive size={14} className="text-soft" />} />
            <Stat label="Ймовірно продано" value={a.sold} tone="mint" icon={<PackageCheck size={14} className="text-mint" />} />
            <Stat label="Неліквід / зависло" value={a.stale} tone="danger" icon={<Timer size={14} className="text-danger" />} />
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <Section title="Топ-10 конфігурацій, що зникають найшвидше">
              {a.top_combos.length === 0 ? <Empty text="Немає даних — зроби зліпок ринку" /> : (
                <div className="card overflow-x-auto">
                  <table className="w-full min-w-[430px]">
                    <thead><tr className="bg-panel2"><th className="th">#</th><th className="th">CPU + GPU</th><th className="th">Сер. днів</th><th className="th">Сер. ціна</th><th className="th">Продажів</th></tr></thead>
                    <tbody>
                      {a.top_combos.map((c, i) => (
                        <tr key={c.combo} className="hover:bg-edge/20">
                          <td className="td font-mono text-gold">{i + 1}</td>
                          <td className="td font-medium">{c.combo}</td>
                          <td className="td"><span className={`chip border ${c.avg_days <= 4 ? 'bg-mint/10 text-mint border-mint/30' : 'bg-amberx/10 text-amberx border-amberx/30'}`}>{c.avg_days} дн.</span></td>
                          <td className="td font-mono">{fmt(c.avg_price)} ₴</td>
                          <td className="td font-mono text-muted">{c.count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Section>

            <Section title="Ціновий сегмент vs швидкість продажу">
              <div className="card p-3 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={a.segments} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid stroke="#1F2937" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="segment" tick={{ fill: '#6B7280', fontSize: 10 }} tickLine={false} axisLine={false} />
                    <YAxis tick={{ fill: '#6B7280', fontSize: 10 }} tickLine={false} axisLine={false} />
                    <Tooltip contentStyle={tooltipStyle} formatter={(v: number, n: string) => [n === 'avg_days' ? `${v} дн.` : v, n === 'avg_days' ? 'Сер. час продажу' : 'Продано']} cursor={{ fill: '#1F293744' }} />
                    <Bar dataKey="avg_days" radius={[5, 5, 0, 0]}>
                      {a.segments.map((s, i) => (
                        <Cell key={i} fill={s.avg_days && s.avg_days <= 4 ? '#10B981' : s.avg_days <= 8 ? '#F59E0B' : '#EF4444'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Section>

            <Section title="Попит: AM4 vs Xeon vs Intel">
              <div className="card p-3 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={a.platforms} layout="vertical" margin={{ top: 4, right: 12, left: 8, bottom: 0 }}>
                    <CartesianGrid stroke="#1F2937" strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" tick={{ fill: '#6B7280', fontSize: 10 }} tickLine={false} axisLine={false} />
                    <YAxis type="category" dataKey="platform" tick={{ fill: '#9CA3AF', fontSize: 11 }} width={54} tickLine={false} axisLine={false} />
                    <Tooltip contentStyle={tooltipStyle} cursor={{ fill: '#1F293744' }} />
                    <Bar dataKey="sold" name="Продано" fill="#10B981" radius={[0, 5, 5, 0]} />
                    <Bar dataKey="active" name="Активні" fill="#374151" radius={[0, 5, 5, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Section>

            <Section title="Попит на відеокарти (продано / сер. днів)">
              <div className="card divide-y divide-edge/60">
                {a.gpus.map(g => (
                  <div key={g.gpu} className="flex items-center justify-between px-3.5 py-2">
                    <span className="text-sm font-medium">{g.gpu}</span>
                    <span className="text-xs font-mono text-muted">{g.sold} продано · <span className="text-mint">{g.avg_days} дн.</span></span>
                  </div>
                ))}
                {a.gpus.length === 0 && <div className="p-4 text-sm text-muted">Немає даних</div>}
              </div>
            </Section>
          </div>

          <Section title="Всі відстежувані ПК" right={
            <select className="inp !w-auto !text-xs" value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
              <option value="all">Всі статуси</option>
              {Object.entries(PC_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>}>
            <div className="card overflow-x-auto">
              <table className="w-full min-w-[760px]">
                <thead><tr className="bg-panel2">
                  <th className="th">Конфігурація</th><th className="th">Ціна</th><th className="th">Статус</th>
                  <th className="th">Днів на ринку</th><th className="th">Знижок</th><th className="th">RAM / SSD</th><th className="th"></th>
                </tr></thead>
                <tbody>
                  {filteredRows.map(r => (
                    <tr key={r.id} className="hover:bg-edge/20">
                      <td className="td">
                        <div className="font-medium max-w-[280px] truncate">{r.cpu && r.gpu ? `${r.cpu} + ${r.gpu}` : r.title}</div>
                        <div className="text-[10px] text-muted">{r.platform}{r.rgb_case ? ' · скло/RGB' : ''} · {r.city}</div>
                      </td>
                      <td className="td font-mono">{fmt(r.price)} ₴</td>
                      <td className="td"><span className={`chip ${PC_STATUS[r.status]?.cls || ''}`}>{PC_STATUS[r.status]?.label || r.status}</span></td>
                      <td className="td font-mono">{r.status.startsWith('sold') ? `${r.days_to_sell} (продаж)` : r.days_on_market}</td>
                      <td className="td font-mono text-amberx">{r.price_drops || '—'}</td>
                      <td className="td text-xs text-muted">{r.ram} / {r.ssd}</td>
                      <td className="td">{r.url && <a href={r.url} target="_blank" rel="noreferrer" className="text-muted hover:text-mint"><ExternalLink size={13} /></a>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>
        </>
      )}
    </div>
  )
}
