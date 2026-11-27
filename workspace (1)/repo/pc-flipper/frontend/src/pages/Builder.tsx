import { useCallback, useEffect, useMemo, useState } from 'react'
import { Bot, Plus, Trash2, Save, CheckCircle2, AlertTriangle, XCircle, Store, RefreshCw } from 'lucide-react'
import { api, errorMessage } from '../api'
import { useApp } from '../ctx'
import type { Financials, Listing, Part } from '../types'
import { fmt, SLOTS } from '../types'
import { Section, Modal, Toggle, ScoreBadge, Empty, Spinner } from '../ui'

const SLOT_CAT: Record<string, string> = {
  CPU: 'CPU', GPU: 'GPU', 'Материнська плата': 'Материнські плати', RAM: 'RAM',
  SSD: 'SSD', 'Блок живлення': 'Блоки живлення', Корпус: 'Корпуси', Охолодження: 'Охолодження',
}

function flatten(parts: Part[]): Part[] {
  const flat: Part[] = []
  for (const p of parts) {
    if (p.slot === 'Комплект') {
      const items = p.bundle_items?.length ? p.bundle_items : [p.name]
      items.forEach((item, idx) => {
        const slot = /ryzen|xeon|i[3579][- ]?\d/i.test(item) ? 'CPU'
          : /\b(rx|gtx|rtx)\s?\d/i.test(item) ? 'GPU'
            : /ddr[345]|\b\d+\s?gb\b/i.test(item) ? 'RAM' : 'Материнська плата'
        flat.push({ ...p, slot, name: item, price: idx === 0 ? p.price : 0 })
      })
    } else flat.push(p)
  }
  return flat
}

export default function Builder() {
  const { consumePick, builderPick, toast, go, settings } = useApp()
  const [parts, setParts] = useState<Part[]>(()=>{try{return JSON.parse(localStorage.getItem('flipper-draft')||'{}').parts||[]}catch{return []}})
  const [fin, setFin] = useState<Financials | null>(null)
  const [checking, setChecking] = useState(false)
  const [budget, setBudget] = useState(9500)
  const [autoBusy, setAutoBusy] = useState(false)
  const [promo, setPromo] = useState(0)
  const [saleOverride, setSaleOverride] = useState(0)
  const [name, setName] = useState(()=>{try{return JSON.parse(localStorage.getItem('flipper-draft')||'{}').name||'Новий фліп'}catch{return 'Новий фліп'}})
  const [picker, setPicker] = useState<string | null>(null)
  const [pool, setPool] = useState<Listing[]>([])
  const [manual, setManual] = useState(false)
  const [mSlot, setMSlot] = useState('SSD')
  const [mName, setMName] = useState('')
  const [mPrice, setMPrice] = useState(0)
  const [mNew, setMNew] = useState(true)

  const bundle = parts.find(p => p.slot === 'Комплект')
  const covered = useMemo(() => {
    if (!bundle) return new Set<string>()
    const s = new Set<string>()
    for (const it of bundle.bundle_items || []) {
      if (/ryzen|xeon|i[3579][- ]?\d/i.test(it)) s.add('CPU')
      else if (/\b(rx|gtx|rtx)\s?\d/i.test(it)) s.add('GPU')
      else if (/ddr[345]|\b\d+\s?gb\b/i.test(it)) s.add('RAM')
      else s.add('Материнська плата')
    }
    if (s.size === 0) { s.add('CPU'); s.add('RAM'); s.add('Материнська плата') }
    return s
  }, [bundle])

  const check = useCallback(async (p: Part[], pr = promo, so = saleOverride) => {
    if (p.length === 0) { setFin(null); return }
    setChecking(true)
    try {
      const f = await api.post<Financials>('/api/builder/check', { parts: flatten(p), promo: pr, sale_override: so })
      setFin(f)
    } catch(e) { toast(errorMessage(e), 'err') }
    finally { setChecking(false) }
  }, [promo, saleOverride, toast])

  useEffect(()=>{localStorage.setItem('flipper-draft',JSON.stringify({parts,name}))},[parts,name])
  useEffect(()=>{
    if(!parts.length){setFin(null);return}
    const timer=setTimeout(()=>void check(parts),200)
    return ()=>clearTimeout(timer)
  },[parts,promo,saleOverride,check])
  useEffect(() => {
    const pick = consumePick()
    if (pick) {
      setParts(prev => [...prev.filter(x => x.slot !== pick.slot && !(pick.slot==='Комплект' && covered.has(x.slot))), pick])
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [builderPick])

  function setPart(slot: string, part: Part | null) {
    setParts(prev => {
      const next = prev.filter(p => p.slot !== slot)
      if (part) next.push(part)
      return next
    })
  }

  async function openPicker(slot: string) {
    setPicker(slot)
    const cat = slot === 'Комплект' ? 'Комплекти' : SLOT_CAT[slot]
    try { setPool(await api.get<Listing[]>(`/api/listings?category=${encodeURIComponent(cat)}&sort=score&limit=60`)) }
    catch(e){toast(errorMessage(e),'err');setPicker(null)}
  }

  function pickListing(l: Listing) {
    const slot = picker!
    setPart(slot, {
      slot, name: l.normalized_model || l.title, price: l.price,
      seller: l.seller_name || `Продавець ${l.olx_id}`, listing_id: l.id, url: l.url,
      bundle_items: slot === 'Комплект' ? l.bundle_items : undefined, score: l.score,
    })
    setPicker(null)
  }

  async function autoBuild() {
    setAutoBusy(true)
    try {
      const r = await api.post<{ parts: Part[]; error?: string }>('/api/builder/auto', { budget })
      if (r.error || !r.parts?.length) toast(r.error || 'Немає відповідних лотів', 'warn')
      else {
        setParts(r.parts)
        setName(`Автозбірка під ${fmt(budget)} ₴`)
        toast('Оптимальну комбінацію підібрано 🤖')
      }
    } catch(e){toast(errorMessage(e),'err')} finally { setAutoBusy(false) }
  }

  async function save() {
    if (!fin) { toast('Спочатку додай деталі', 'warn'); return }
    try { await api.post('/api/builds', {
      name, status: 'purchasing', parts: flatten(parts),
      delivery_cost: fin.delivery, consumables: fin.consumables, promo,
      sale_price_est: fin.sale_price_est, sale_days_est: fin.sale_days_est,
      net_profit: fin.net_profit, roi: fin.roi, score: fin.score, compatibility: fin.compatibility,
    })
    localStorage.removeItem('flipper-draft');toast('Збережено в «Мої збірки та фінанси»');go('finance')
    }catch(e){toast(errorMessage(e),'err')}
  }

  const errors = fin?.compatibility.filter(c => c.level === 'error') || []

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-lg font-bold">Конструктор ПК</h1>
          <p className="text-xs text-muted">Сумісність · ліквідність · прибуток · чернетка зберігається на цьому пристрої</p>
        </div>
        <div className="flex items-center gap-2">
          <input className="inp !w-28" type="number" value={budget} onChange={e => setBudget(+e.target.value)} title="Повний бюджет із доставками та комісією" />
          <button className="btn-gold" onClick={autoBuild} disabled={autoBusy}>
            {autoBusy ? <Spinner size={14} /> : <Bot size={15} />} Зібрати оптимальний ПК під бюджет
          </button>
        </div>
      </div>

      <div className="grid lg:grid-cols-5 gap-4">
        {/* Слоти */}
        <div className="lg:col-span-3 space-y-2.5">
          <div className="card p-3 flex items-center justify-between gap-2 flex-wrap">
            <input className="inp !w-56" value={name} onChange={e => setName(e.target.value)} placeholder="Назва збірки" />
            <button className="btn-ghost !text-xs" onClick={() => setManual(true)}><Plus size={13} /> Нова деталь з магазину</button>
          </div>

          {/* Комплект */}
          <SlotRow slot="Комплект" part={bundle} icon="🔥"
            onPick={() => openPicker('Комплект')} onClear={() => setPart('Комплект', null)}
            hint="закриває CPU + плату + RAM" />
          {SLOTS.map(slot => {
            const part = parts.find(p => p.slot === slot)
            const closed = covered.has(slot)
            return (
              <SlotRow key={slot} slot={slot} part={part} closed={closed}
                onPick={() => openPicker(slot)} onClear={() => setPart(slot, null)} />
            )
          })}
        </div>

        {/* Фінанси */}
        <div className="lg:col-span-2 space-y-4">
          <Section title="Перевірка сумісності" right={checking ? <Spinner size={13} /> : <button className="btn-ghost !text-[11px]" onClick={() => check(parts)}><RefreshCw size={11} /> Перерахувати</button>}>
            <div className="card p-3 space-y-1.5 max-h-52 overflow-y-auto">
              {!fin && <div className="text-sm text-muted">Додай деталі — рушій перевірить сокети, RAM і БЖ.</div>}
              {fin?.compatibility.map((c, i) => (
                <div key={i} className={`flex items-start gap-2 text-[12px] ${c.level === 'error' ? 'text-danger' : c.level === 'warn' ? 'text-amberx' : 'text-mint'}`}>
                  {c.level === 'error' ? <XCircle size={13} className="mt-0.5 shrink-0" /> : c.level === 'warn' ? <AlertTriangle size={13} className="mt-0.5 shrink-0" /> : <CheckCircle2 size={13} className="mt-0.5 shrink-0" />}
                  {c.msg}
                </div>
              ))}
            </div>
          </Section>

          {fin && (
            <Section title="Фінансовий калькулятор">
              <div className="card p-4 space-y-2 text-[13px]">
                <Row k="Сума комплектуючих" v={`${fmt(fin.parts_sum)} ₴`} />
                <Row k={`Доставка (${fin.unique_sellers} продавец(ів) × ${fmt(settings?.delivery_cost ?? 110)} ₴)`} v={`${fmt(fin.delivery)} ₴`} />
                <Row k="Розхідники (паста, стяжки, коробка)" v={`${fmt(fin.consumables)} ₴`} />
                <div className="flex items-center justify-between gap-2">
                  <span className="text-soft">Просування (опційно)</span>
                  <input className="inp !w-24 !py-1 text-right" type="number" value={promo}
                    onChange={e => setPromo(+e.target.value)} onBlur={() => check(parts, promo)} />
                </div>
                <Row k="Комісія продажу (за налаштуваннями)" v={`${fmt(fin.commission)} ₴`} />
                <div className="border-t border-edge pt-2 flex justify-between font-semibold">
                  <span>Повна собівартість</span><span className="font-mono">{fmt(fin.total_cost)} ₴</span>
                </div>
                <div className="border-t border-edge pt-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-soft">Прогноз ціни продажу</span>
                    <input className="inp !w-28 !py-1 text-right" type="number" placeholder={String(fin.sale_price_est)}
                      value={saleOverride || ''} onChange={e => setSaleOverride(+e.target.value)} onBlur={() => check(parts, promo, saleOverride)} />
                  </div>
                  <div className="text-[11px] text-muted mt-1">
                    очікуваний продаж ~<b className="text-gray-300">{fin.sale_days_est} дн.</b> · база: {fin.sale_basis}
                  </div>
                </div>
                <div className={`rounded-lg p-3 border ${fin.net_profit > 0 ? 'bg-mint/5 border-mint/25' : 'bg-danger/5 border-danger/25'}`}>
                  <div className="flex justify-between items-center">
                    <span className="text-xs text-soft">Чистий прибуток</span>
                    <span className={`text-xl font-bold font-mono ${fin.net_profit > 0 ? 'text-mint' : 'text-danger'}`}>
                      {fin.net_profit > 0 ? '+' : ''}{fmt(fin.net_profit)} ₴
                    </span>
                  </div>
                  <div className="flex justify-between items-center mt-1">
                    <span className="text-xs text-soft">ROI</span>
                    <span className="font-mono text-sm">{fin.roi}%</span>
                  </div>
                  <div className="flex justify-between items-center mt-2">
                    <span className="text-xs text-soft">Оцінка збірки</span>
                    <ScoreBadge score={fin.score} big />
                  </div>
                </div>
                <button className="btn-primary w-full justify-center" onClick={save} disabled={errors.length > 0}>
                  <Save size={15} /> Зберегти в «Мої збірки»
                </button>
                {errors.length > 0 && <p className="text-[11px] text-danger">Виправ помилки сумісності перед збереженням.</p>}
              </div>
            </Section>
          )}
        </div>
      </div>

      {/* Пікер з бази */}
      {picker && (
        <Modal title={`Обрати ${picker} зі знайдених лотів`} onClose={() => setPicker(null)} wide>
          {pool.length === 0 ? <Empty text="У базі немає лотів цієї категорії — запусти Снайпер" /> : (
            <div className="space-y-1.5 max-h-[60vh] overflow-y-auto">
              {pool.map(l => (
                <button key={l.id} onClick={() => pickListing(l)} className="w-full card !bg-panel2 p-2.5 flex items-center gap-3 hover:border-mint/40 text-left">
                  <ScoreBadge score={l.score} />
                  <div className="min-w-0 flex-1">
                    <div className="text-sm truncate">{l.normalized_model || l.title}</div>
                    <div className="text-[11px] text-muted">{l.seller_name} · {l.city}{l.has_delivery ? ' · OLX Доставка' : ''}</div>
                  </div>
                  <span className="font-mono font-bold text-sm shrink-0">{fmt(l.price)} ₴</span>
                </button>
              ))}
            </div>
          )}
        </Modal>
      )}

      {/* Мануальне додавання */}
      {manual && (
        <Modal title="Нова деталь з магазину" onClose={() => setManual(false)}>
          <div className="space-y-3">
            <div>
              <label className="lbl">Слот</label>
              <select className="inp" value={mSlot} onChange={e => setMSlot(e.target.value)}>
                {SLOTS.map(s => <option key={s}>{s}</option>)}
              </select>
            </div>
            <div>
              <label className="lbl">Назва (напр. «SSD 512GB NVMe Kingston NV2»)</label>
              <input className="inp" value={mName} onChange={e => setMName(e.target.value)} />
            </div>
            <div>
              <label className="lbl">Ціна, грн</label>
              <input className="inp" type="number" value={mPrice || ''} onChange={e => setMPrice(+e.target.value)} />
            </div>
            <Toggle checked={mNew} onChange={setMNew} label="Нова деталь (магазин, без доставки OLX)" />
            <button className="btn-primary w-full justify-center" onClick={() => {
              if (!mName || !mPrice) { toast('Вкажи назву і ціну', 'warn'); return }
              setPart(mSlot, { slot: mSlot, name: mName, price: mPrice, seller: 'Магазин', is_new: mNew })
              setManual(false); setMName(''); setMPrice(0)
            }}><Plus size={14} /> Додати в збірку</button>
          </div>
        </Modal>
      )}
    </div>
  )
}

function Row({ k, v }: { k: string; v: string }) {
  return <div className="flex justify-between"><span className="text-soft">{k}</span><span className="font-mono">{v}</span></div>
}

function SlotRow({ slot, part, closed, hint, icon, onPick, onClear }: {
  slot: string; part?: Part; closed?: boolean; hint?: string; icon?: string
  onPick: () => void; onClear: () => void
}) {
  return (
    <div className={`card p-3 flex items-center gap-3 ${closed ? 'opacity-50' : ''} ${part ? 'border-mint/20' : ''}`}>
      <div className="w-36 shrink-0">
        <div className="text-xs font-semibold text-soft">{icon} {slot}</div>
        {hint && <div className="text-[9px] text-muted">{hint}</div>}
        {closed && <div className="text-[9px] text-amberx">закрито комплектом</div>}
      </div>
      {part ? (
        <>
          <div className="min-w-0 flex-1">
            <div className="text-sm truncate">{part.name}</div>
            <div className="text-[11px] text-muted flex items-center gap-1">
              {part.is_new && <Store size={10} />} {part.seller}{part.score ? ` · ★${part.score}` : ''}
            </div>
          </div>
          <span className="font-mono font-bold text-sm shrink-0">{fmt(part.price)} ₴</span>
          <button className="btn-danger !p-1.5" onClick={onClear}><Trash2 size={13} /></button>
        </>
      ) : (
        <button className="btn-ghost flex-1 justify-center !text-xs" onClick={onPick} disabled={closed}>
          <Plus size={13} /> Обрати зі знайдених
        </button>
      )}
    </div>
  )
}
