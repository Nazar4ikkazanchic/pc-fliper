import { useEffect, useState } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine, CartesianGrid } from 'recharts'
import { Plus, Trash2, Receipt, ChevronDown, ChevronUp, Wallet, PiggyBank, Package } from 'lucide-react'
import { api, errorMessage } from '../api'
import { useApp } from '../ctx'
import type { Build, Dashboard } from '../types'
import { fmt, BUILD_STATUS } from '../types'
import { Stat, Section, Modal, ScoreBadge, Empty } from '../ui'

const tooltipStyle = { background: '#111827', border: '1px solid #1F2937', borderRadius: 8, fontSize: 12 }
const STATUS_FLOW = ['purchasing', 'assembling', 'on_sale', 'shipping', 'sold']
const STATUS_CLS: Record<string, string> = {
  draft: 'bg-edge/40 text-soft border-edge',
  purchasing: 'bg-sky-500/10 text-sky-400 border-sky-500/30',
  assembling: 'bg-amberx/10 text-amberx border-amberx/30',
  on_sale: 'bg-gold/10 text-gold border-gold/30',
  shipping: 'bg-violet-500/10 text-violet-400 border-violet-500/30',
  sold: 'bg-mint/10 text-mint border-mint/30',
}

export default function Finance() {
  const { refreshKey, toast, bump } = useApp()
  const [builds, setBuilds] = useState<Build[]>([])
  const [dash, setDash] = useState<Dashboard | null>(null)
  const [editor, setEditor] = useState<Build | null>(null)

  async function load() {
    const [b, d] = await Promise.all([api.get<Build[]>('/api/builds'), api.get<Dashboard>('/api/dashboard')])
    setBuilds(b); setDash(d)
  }
  useEffect(() => { load().catch(() => {}) }, [refreshKey])

  async function patch(b: Build, data: Partial<Build>) {
    if(data.status==='sold' && b.actual_sale<=0){setEditor(b);toast('Вкажіть фактичну ціну продажу та чеки, потім змініть статус на «Продано»','warn');return}
    try {await api.put(`/api/builds/${b.id}`, { ...b, ...data });await load();bump()}
    catch(e){toast(errorMessage(e),'err')}
  }

  const realized = builds.filter(b => b.status === 'sold' && b.actual_sale)
  const totalReal = realized.reduce((s, b) => s + b.actual_sale - b.actual_costs.reduce((x, c) => x + c.amount, 0), 0)

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-bold">Мої збірки та фінанси</h1>
        <p className="text-xs text-muted">Flip Tracker · реальні чеки, доставки, комісії та чистий прибуток</p>
      </div>

      {dash && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Stat label="Стартовий капітал" value={`${fmt(dash.capital_start)} ₴`} icon={<PiggyBank size={14} className="text-soft" />} />
          <Stat label="Вільний залишок" value={`${fmt(dash.free_cash)} ₴`} tone="mint" icon={<Wallet size={14} className="text-mint" />} />
          <Stat label="Гроші в товарі" value={`${fmt(dash.in_builds)} ₴`} icon={<Package size={14} className="text-amberx" />} />
          <Stat label="Реалізований прибуток" value={`${totalReal >= 0 ? '+' : ''}${fmt(totalReal)} ₴`} tone={totalReal >= 0 ? 'mint' : 'danger'}
            sub={`ціль: ${fmt(dash.capital_goal)} ₴`} />
        </div>
      )}

      {dash && (
        <Section title="Крива капіталу до цілі">
          <div className="card p-3 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={dash.capital_history} margin={{ top: 8, right: 10, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1F2937" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tick={{ fill: '#6B7280', fontSize: 10 }} tickLine={false} axisLine={false} />
                <YAxis tick={{ fill: '#6B7280', fontSize: 10 }} tickLine={false} axisLine={false} width={52}
                  tickFormatter={v => `${(v / 1000).toFixed(0)}k`} domain={['dataMin - 1000', 'dataMax + 1000']} />
                <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => [`${fmt(v)} грн`, 'Капітал']} />
                <ReferenceLine y={dash.capital_goal} stroke="#F5C044" strokeDasharray="4 4"
                  label={{ value: `ціль ${fmt(dash.capital_goal)} ₴`, fill: '#F5C044', fontSize: 10, position: 'insideTopRight' }} />
                <Line type="monotone" dataKey="capital" stroke="#10B981" strokeWidth={2.5} dot={{ fill: '#10B981', r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Section>
      )}

      <Section title={`Збірки (${builds.length})`}>
        {builds.length === 0 ? <Empty text="Поки немає збірок — складіть ПК у Конструкторі" /> : (
          <div className="grid md:grid-cols-2 gap-3">
            {builds.map(b => <BuildCard key={b.id} b={b} onPatch={patch} onEdit={() => setEditor(b)}
              onDelete={async () => { await api.del(`/api/builds/${b.id}`); toast('Збірку видалено', 'warn'); load(); bump() }} />)}
          </div>
        )}
      </Section>

      {editor && <CostEditor b={editor} onClose={() => setEditor(null)} onSaved={async () => { setEditor(null); await load(); bump() }} />}
    </div>
  )
}

function BuildCard({ b, onPatch, onEdit, onDelete }: {
  b: Build; onPatch: (b: Build, d: Partial<Build>) => Promise<void>; onEdit: () => void; onDelete: () => void
}) {
  const [open, setOpen] = useState(false)
  const partsSum = b.parts.reduce((s, p) => s + (p.price || 0), 0)
  const realCost = b.actual_costs.reduce((s, c) => s + c.amount, 0)
  const realProfit = b.actual_sale ? b.actual_sale - realCost : null
  return (
    <div className="card p-4 space-y-2.5">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="font-semibold text-sm">{b.name}</div>
          <div className="text-[11px] text-muted">{b.created_at ? new Date(b.created_at).toLocaleDateString('uk-UA') : ''} · {b.parts.length} позицій</div>
        </div>
        <ScoreBadge score={b.score} />
      </div>
      <select className={`inp !w-auto !text-xs !py-1 border ${STATUS_CLS[b.status] || ''}`} value={b.status}
        onChange={e => onPatch(b, { status: e.target.value })}>
        {Object.entries(BUILD_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <div className="flex gap-1 flex-wrap text-[10px]">
        {STATUS_FLOW.map(s => (
          <span key={s} className={`chip border ${STATUS_FLOW.indexOf(b.status) >= STATUS_FLOW.indexOf(s) && b.status !== 'draft' ? STATUS_CLS[s] : 'bg-panel2 text-muted border-edge'}`}>
            {BUILD_STATUS[s]}
          </span>
        ))}
      </div>
      <div className="grid grid-cols-3 gap-2 text-center">
        <div className="rounded-lg bg-panel2 border border-edge/60 py-1.5">
          <div className="text-[9px] uppercase text-muted">Собівартість</div>
          <div className="text-xs font-mono font-semibold">{fmt(partsSum + b.delivery_cost + b.consumables + b.promo)} ₴</div>
        </div>
        <div className="rounded-lg bg-panel2 border border-edge/60 py-1.5">
          <div className="text-[9px] uppercase text-muted">Продаж (прогноз)</div>
          <div className="text-xs font-mono font-semibold">{fmt(b.sale_price_est)} ₴</div>
        </div>
        <div className="rounded-lg bg-panel2 border border-edge/60 py-1.5">
          <div className="text-[9px] uppercase text-muted">Прибуток</div>
          <div className={`text-xs font-mono font-semibold ${(realProfit ?? b.net_profit) >= 0 ? 'text-mint' : 'text-danger'}`}>
            {realProfit !== null ? `${fmt(realProfit)} ₴ факт` : `~${fmt(b.net_profit)} ₴`}
          </div>
        </div>
      </div>
      {b.status === 'sold' && b.actual_sale > 0 && (
        <div className="text-[12px] text-mint">✓ Продано за {fmt(b.actual_sale)} ₴ · ROI {realCost ? ((realProfit! / realCost) * 100).toFixed(1) : 0}%</div>
      )}
      <div className="flex gap-1.5">
        <button className="btn-ghost flex-1 justify-center !text-xs" onClick={onEdit}><Receipt size={13} /> Фактичні чеки</button>
        <button className="btn-ghost !text-xs" onClick={() => setOpen(o => !o)}>{open ? <ChevronUp size={13} /> : <ChevronDown size={13} />} Деталі</button>
        <button className="btn-danger !p-1.5" onClick={onDelete}><Trash2 size={13} /></button>
      </div>
      {open && (
        <div className="rounded-lg bg-panel2 border border-edge/60 p-2.5 space-y-1 text-[12px]">
          {b.parts.map((p, i) => (
            <div key={i} className="flex justify-between gap-2">
              <span className="text-soft truncate">{p.slot}: {p.name}</span>
              <span className="font-mono shrink-0">{fmt(p.price)} ₴</span>
            </div>
          ))}
          <div className="border-t border-edge pt-1 flex justify-between text-muted">
            <span>Доставка {fmt(b.delivery_cost)} · розхідники {fmt(b.consumables)} · промо {fmt(b.promo)}</span>
            <span>~{b.sale_days_est} дн. продаж</span>
          </div>
        </div>
      )}
    </div>
  )
}

function CostEditor({ b, onClose, onSaved }: { b: Build; onClose: () => void; onSaved: () => void }) {
  const [costs, setCosts] = useState(b.actual_costs.length ? b.actual_costs : b.parts.map(p => ({ name: `${p.slot}: ${p.name}`, amount: p.price, kind: 'part' })))
  const [sale, setSale] = useState(b.actual_sale || 0)
  const [nName, setNName] = useState('')
  const [nAmount, setNAmount] = useState(0)
  const [nKind, setNKind] = useState('delivery')
  const total = costs.reduce((s, c) => s + c.amount, 0)

  async function save() {
    if(sale<=0){alert('Ціна продажу має бути більшою за нуль');return}
    try {await api.put(`/api/builds/${b.id}`, { ...b, actual_costs: costs, actual_sale: sale });onSaved()}
    catch(e){alert(errorMessage(e))}
  }

  return (
    <Modal title={`Фактичні чеки — ${b.name}`} onClose={onClose} wide>
      <div className="space-y-3">
        <div className="space-y-1.5 max-h-[40vh] overflow-y-auto">
          {costs.map((c, i) => (
            <div key={i} className="flex gap-2 items-center">
              <input className="inp flex-1" value={c.name} onChange={e => setCosts(cs => cs.map((x, j) => j === i ? { ...x, name: e.target.value } : x))} />
              <input className="inp !w-28 text-right" type="number" value={c.amount}
                onChange={e => setCosts(cs => cs.map((x, j) => j === i ? { ...x, amount: +e.target.value } : x))} />
              <button className="btn-danger !p-1.5" onClick={() => setCosts(cs => cs.filter((_, j) => j !== i))}><Trash2 size={13} /></button>
            </div>
          ))}
        </div>
        <div className="flex gap-2 items-end flex-wrap border-t border-edge pt-3">
          <div className="flex-1 min-w-[140px]">
            <label className="lbl">Нова витрата</label>
            <input className="inp" placeholder="Доставка НП / термопаста / комісія…" value={nName} onChange={e => setNName(e.target.value)} />
          </div>
          <div>
            <label className="lbl">Сума</label>
            <input className="inp !w-24" type="number" value={nAmount || ''} onChange={e => setNAmount(+e.target.value)} />
          </div>
          <div>
            <label className="lbl">Тип</label>
            <select className="inp !w-28" value={nKind} onChange={e => setNKind(e.target.value)}>
              <option value="part">Деталь</option><option value="delivery">Доставка</option>
              <option value="fee">Комісія</option><option value="misc">Інше</option>
            </select>
          </div>
          <button className="btn-ghost" onClick={() => {
            if (!nName || !nAmount) return
            setCosts(cs => [...cs, { name: nName, amount: nAmount, kind: nKind }])
            setNName(''); setNAmount(0)
          }}><Plus size={14} /></button>
        </div>
        <div className="grid sm:grid-cols-3 gap-3 border-t border-edge pt-3 items-end">
          <div>
            <label className="lbl">Фінальна ціна продажу, грн</label>
            <input className="inp" type="number" value={sale || ''} onChange={e => setSale(+e.target.value)} />
          </div>
          <div className="text-sm">
            <div className="text-muted text-xs">Витрати: <span className="font-mono text-gray-200">{fmt(total)} ₴</span></div>
            <div className={`font-bold font-mono ${sale - total >= 0 ? 'text-mint' : 'text-danger'}`}>
              Чистий: {sale - total >= 0 ? '+' : ''}{fmt(sale - total)} ₴
            </div>
          </div>
          <button className="btn-primary justify-center" onClick={save}>Зберегти чеки</button>
        </div>
      </div>
    </Modal>
  )
}
