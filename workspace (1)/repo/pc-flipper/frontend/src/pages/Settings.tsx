import { useEffect, useState } from 'react'
import { Bot, Bell, Send, Volume2, Wifi, Database, Trash2, Plus, ShieldBan, Store, FlaskConical, Download } from 'lucide-react'
import { api, errorMessage, playGoldSound } from '../api'
import { useApp } from '../ctx'
import type { StorePriceRow } from '../types'
import { fmt } from '../types'
import { Section, Toggle, Empty } from '../ui'

export default function SettingsPage() {
  const { settings, saveSettings, toast, bump } = useApp()
  const [ai, setAi] = useState({ ai_provider: 'groq', ai_api_key: '', ai_model: '', ai_base_url: '', ai_rpm: 20, ai_batch_size: 5 })
  const [alerts, setAlerts] = useState({ gold_threshold: 9, sound_enabled: true, telegram_token: '', telegram_chat_id: '' })
  const [money, setMoney] = useState({ capital_start: 10000, capital_goal: 30000, delivery_cost: 110, consumables_cost: 150 })
  const [words, setWords] = useState<string[]>([])
  const [newWord, setNewWord] = useState('')
  const [blacklist, setBlacklist] = useState<{ id: number; name: string }[]>([])
  const [prices, setPrices] = useState<StorePriceRow[]>([])
  const [net, setNet] = useState<{ url: string; qr: string } | null>(null)
  const [busy, setBusy] = useState('')
  const [schedule,setSchedule]=useState({market_schedule_enabled:false,market_schedule_hour:9,market_min_listings:100,store_lookup_enabled:false,scan_browser:false})
  const [commission,setCommission]=useState({sale_commission_pct:0,sale_commission_fixed:0})
  const [np, setNp] = useState({ model_key: '', name: '', category: 'SSD', price: 0 })

  useEffect(() => {
    if (!settings) return
    setAi({
      ai_provider: settings.ai_provider, ai_api_key: settings.ai_api_key, ai_model: settings.ai_model,
      ai_base_url: settings.ai_base_url, ai_rpm: settings.ai_rpm, ai_batch_size: settings.ai_batch_size,
    })
    setAlerts({
      gold_threshold: settings.gold_threshold, sound_enabled: settings.sound_enabled,
      telegram_token: settings.telegram_token, telegram_chat_id: settings.telegram_chat_id,
    })
    setMoney({
      capital_start: settings.capital_start, capital_goal: settings.capital_goal,
      delivery_cost: settings.delivery_cost, consumables_cost: settings.consumables_cost,
    })
    setWords(settings.stopwords || [])
    setSchedule({market_schedule_enabled:Boolean(settings.market_schedule_enabled),market_schedule_hour:Number(settings.market_schedule_hour??9),market_min_listings:Number(settings.market_min_listings??100),store_lookup_enabled:Boolean(settings.store_lookup_enabled),scan_browser:Boolean(settings.scan_browser)})
    setCommission({sale_commission_pct:Number(settings.sale_commission_pct??0),sale_commission_fixed:Number(settings.sale_commission_fixed??0)})
  }, [settings])

  async function loadLists() {
    setBlacklist(await api.get('/api/blacklist'))
    setPrices(await api.get('/api/store-prices'))
  }
  useEffect(() => {
    loadLists().catch(() => {})
    api.get<{ url: string; qr: string }>('/api/settings/network').then(setNet).catch(() => {})
  }, [])

  async function testAi() {
    setBusy('ai')
    await saveSettings(ai)
    const r = await api.post<{ ok: boolean; msg: string }>('/api/settings/test-ai')
    toast(r.msg, r.ok ? 'ok' : 'err')
    setBusy('')
  }

  async function testTg() {
    setBusy('tg')
    await saveSettings(alerts)
    const r = await api.post<{ ok: boolean; msg: string }>('/api/settings/test-telegram')
    toast(r.msg, r.ok ? 'ok' : 'err')
    setBusy('')
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-bold">Налаштування</h1>
        <p className="text-xs text-muted">AI · алерти · фільтри · довідник цін · мережа. Секрети зберігаються лише локально у flipper.db</p>
      </div>

      <Section title="Розклад та додаткові джерела">
        <div className="card p-4 grid sm:grid-cols-2 gap-4">
          <Toggle checked={schedule.market_schedule_enabled} onChange={v=>setSchedule({...schedule,market_schedule_enabled:v})} label="Щоденний зліпок ринку"/>
          <div className="flex gap-3"><div><label className="lbl">Година (0–23, час ПК)</label><input className="inp !w-28" type="number" min={0} max={23} value={schedule.market_schedule_hour} onChange={e=>setSchedule({...schedule,market_schedule_hour:+e.target.value})}/></div><div><label className="lbl">Мінімум ПК</label><input className="inp !w-24" type="number" min={50} max={300} value={schedule.market_min_listings} onChange={e=>setSchedule({...schedule,market_min_listings:+e.target.value})}/></div></div>
          <Toggle checked={schedule.store_lookup_enabled} onChange={v=>setSchedule({...schedule,store_lookup_enabled:v})} label="Пошук цін Hotline (експериментально)"/>
          <Toggle checked={schedule.scan_browser} onChange={v=>setSchedule({...schedule,scan_browser:v})} label="Playwright HTML-fallback"/>
          <div className="flex gap-3"><div><label className="lbl">Комісія продажу, %</label><input className="inp !w-28" type="number" min={0} max={30} value={commission.sale_commission_pct} onChange={e=>setCommission({...commission,sale_commission_pct:+e.target.value})}/></div><div><label className="lbl">Фіксована комісія, ₴</label><input className="inp !w-28" type="number" min={0} value={commission.sale_commission_fixed} onChange={e=>setCommission({...commission,sale_commission_fixed:+e.target.value})}/></div></div>
          <button className="btn-primary" onClick={async()=>{try{await saveSettings({...schedule,...commission});toast('Розклад і параметри збережено')}catch(e){toast(errorMessage(e),'err')}}}>Зберегти параметри</button>
          <p className="text-[11px] text-muted sm:col-span-2">Розклад працює, поки сервер увімкнено. Пропущений зліпок виконується після запуску. Комісію задайте відповідно до вашого способу продажу; вона не є офіційним тарифом OLX. Без увімкненого Hotline використовуйте кеш і ручний довідник. Playwright потребує окремого встановлення Chromium.</p>
        </div>
      </Section>
      <div className="grid lg:grid-cols-2 gap-5">
        <Section title={<span className="flex items-center gap-1.5"><Bot size={14} className="text-mint" /> AI-конфігурація</span>}>
          <div className="card p-4 space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="lbl">Провайдер</label>
                <select className="inp" value={ai.ai_provider} onChange={e => setAi({ ...ai, ai_provider: e.target.value })}>
                  <option value="groq">Groq (безкоштовно)</option>
                  <option value="gemini">Google Gemini</option>
                  <option value="openrouter">OpenRouter</option>
                  <option value="nvidia">NVIDIA NIM</option>
                  <option value="custom">Custom OpenAI-compatible</option>
                </select>
              </div>
              <div>
                <label className="lbl">Модель</label>
                <input className="inp" value={ai.ai_model} onChange={e => setAi({ ...ai, ai_model: e.target.value })}
                  placeholder={ai.ai_provider === 'gemini' ? 'gemini-1.5-flash' : 'llama-3.3-70b-versatile'} />
              </div>
            </div>
            <div>
              <label className="lbl">API Key</label>
              <input className="inp" type="password" value={ai.ai_api_key} onChange={e => setAi({ ...ai, ai_api_key: e.target.value })} placeholder="gsk_… / AIza… / sk-…" />
            </div>
            {ai.ai_provider === 'custom' && (
              <div>
                <label className="lbl">Base URL (OpenAI-compatible, напр. http://localhost:1234/v1)</label>
                <input className="inp" value={ai.ai_base_url} onChange={e => setAi({ ...ai, ai_base_url: e.target.value })} />
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="lbl">Ліміт запитів/хв (RPM)</label>
                <input className="inp" type="number" value={ai.ai_rpm} onChange={e => setAi({ ...ai, ai_rpm: +e.target.value })} />
              </div>
              <div>
                <label className="lbl">Розмір батчу</label>
                <input className="inp" type="number" value={ai.ai_batch_size} onChange={e => setAi({ ...ai, ai_batch_size: +e.target.value })} />
              </div>
            </div>
            <div className="flex gap-2">
              <button className="btn-primary flex-1 justify-center" onClick={async () => { await saveSettings(ai); toast('AI-налаштування збережено') }}>Зберегти</button>
              <button className="btn-ghost" onClick={testAi} disabled={busy === 'ai'}>
                <FlaskConical size={14} /> {busy === 'ai' ? 'Тестую…' : 'Тест підключення'}
              </button>
            </div>
            <p className="text-[11px] text-muted">Без ключа працює вбудований евристичний аналізатор — скан ніколи не зупиняється. При 429 — автоповтори з exponential backoff.</p>
          </div>
        </Section>

        <Section title={<span className="flex items-center gap-1.5"><Bell size={14} className="text-gold" /> Алерти</span>}>
          <div className="card p-4 space-y-3">
            <div className="grid grid-cols-2 gap-3 items-end">
              <div>
                <label className="lbl">Поріг «золотого» лота</label>
                <input className="inp" type="number" step="0.1" min="0" max="10" value={alerts.gold_threshold}
                  onChange={e => setAlerts({ ...alerts, gold_threshold: +e.target.value })} />
              </div>
              <div className="flex items-center gap-2 pb-1">
                <Toggle checked={alerts.sound_enabled} onChange={v => setAlerts({ ...alerts, sound_enabled: v })} label="Звук у браузері" />
                <button className="btn-ghost !text-xs" onClick={() => { playGoldSound(); toast('Тест звуку 🔔') }}><Volume2 size={13} /> Тест</button>
              </div>
            </div>
            <div>
              <label className="lbl">Telegram Bot Token</label>
              <input className="inp" type="password" value={alerts.telegram_token} onChange={e => setAlerts({ ...alerts, telegram_token: e.target.value })} placeholder="123456:ABC-…" />
            </div>
            <div>
              <label className="lbl">Telegram Chat ID</label>
              <input className="inp" value={alerts.telegram_chat_id} onChange={e => setAlerts({ ...alerts, telegram_chat_id: e.target.value })} placeholder="напр. 123456789" />
            </div>
            <div className="flex gap-2">
              <button className="btn-primary flex-1 justify-center" onClick={async () => { await saveSettings(alerts); toast('Алерти збережено') }}>Зберегти</button>
              <button className="btn-ghost" onClick={testTg} disabled={busy === 'tg'}>
                <Send size={14} /> {busy === 'tg' ? 'Надсилаю…' : 'Тестове повідомлення'}
              </button>
            </div>
          </div>
        </Section>

        <Section title="Капітал і витрати">
          <div className="card p-4 grid grid-cols-2 gap-3">
            {([['capital_start', 'Стартовий капітал, ₴'], ['capital_goal', 'Ціль капіталу, ₴'],
              ['delivery_cost', 'Сер. доставка НП, ₴'], ['consumables_cost', 'Розхідники на ПК, ₴']] as const).map(([k, label]) => (
              <div key={k}>
                <label className="lbl">{label}</label>
                <input className="inp" type="number" value={money[k]} onChange={e => setMoney({ ...money, [k]: +e.target.value })} />
              </div>
            ))}
            <button className="btn-primary col-span-2 justify-center" onClick={async () => { await saveSettings(money); toast('Фінансові параметри збережено'); bump() }}>Зберегти</button>
          </div>
        </Section>

        <Section title={<span className="flex items-center gap-1.5"><Wifi size={14} className="text-sky-400" /> Доступ з телефона (Wi-Fi)</span>}>
          <div className="card p-4 flex items-center gap-4 flex-wrap">
            {net?.qr && <img src={net.qr} alt="QR" className="w-28 h-28 rounded-lg border border-edge bg-white p-1" />}
            <div className="text-sm space-y-1.5">
              <div className="text-muted text-xs">Відкрий на телефоні в тій самій Wi-Fi мережі:</div>
              <code className="block bg-panel2 border border-edge rounded-lg px-3 py-2 text-mint font-mono text-xs">{net?.url || 'визначається…'}</code>
              <div className="text-[11px] text-muted">Або відскануй QR-код камерою телефона</div>
            </div>
          </div>
        </Section>
      </div>

      <Section title={<span className="flex items-center gap-1.5"><ShieldBan size={14} className="text-danger" /> Стоп-слова (маркери хламу)</span>}>
        <div className="card p-4 space-y-3">
          <div className="flex flex-wrap gap-1.5">
            {words.map(w => (
              <span key={w} className="chip bg-danger/10 text-danger border border-danger/25">
                {w}
                <button onClick={async () => { const next = words.filter(x => x !== w); setWords(next); await saveSettings({ stopwords: next }) }} className="hover:text-white">×</button>
              </span>
            ))}
          </div>
          <div className="flex gap-2">
            <input className="inp max-w-xs" placeholder="нове стоп-слово…" value={newWord} onChange={e => setNewWord(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addWord()} />
            <button className="btn-ghost" onClick={addWord}><Plus size={14} /> Додати</button>
          </div>
        </div>
      </Section>

      <Section title="Розклад та додаткові джерела">
        <div className="card p-4 grid sm:grid-cols-2 gap-4">
          <Toggle checked={schedule.market_schedule_enabled} onChange={v=>setSchedule({...schedule,market_schedule_enabled:v})} label="Щоденний зліпок ринку"/>
          <div className="flex gap-3"><div><label className="lbl">Година (0–23, час ПК)</label><input className="inp !w-28" type="number" min={0} max={23} value={schedule.market_schedule_hour} onChange={e=>setSchedule({...schedule,market_schedule_hour:+e.target.value})}/></div><div><label className="lbl">Мінімум ПК</label><input className="inp !w-24" type="number" min={50} max={300} value={schedule.market_min_listings} onChange={e=>setSchedule({...schedule,market_min_listings:+e.target.value})}/></div></div>
          <Toggle checked={schedule.store_lookup_enabled} onChange={v=>setSchedule({...schedule,store_lookup_enabled:v})} label="Пошук цін Hotline (експериментально)"/>
          <Toggle checked={schedule.scan_browser} onChange={v=>setSchedule({...schedule,scan_browser:v})} label="Playwright HTML-fallback"/>
          <div className="flex gap-3"><div><label className="lbl">Комісія продажу, %</label><input className="inp !w-28" type="number" min={0} max={30} value={commission.sale_commission_pct} onChange={e=>setCommission({...commission,sale_commission_pct:+e.target.value})}/></div><div><label className="lbl">Фіксована комісія, ₴</label><input className="inp !w-28" type="number" min={0} value={commission.sale_commission_fixed} onChange={e=>setCommission({...commission,sale_commission_fixed:+e.target.value})}/></div></div>
          <button className="btn-primary" onClick={async()=>{try{await saveSettings({...schedule,...commission});toast('Розклад і параметри збережено')}catch(e){toast(errorMessage(e),'err')}}}>Зберегти параметри</button>
          <p className="text-[11px] text-muted sm:col-span-2">Розклад працює, поки сервер увімкнено. Пропущений зліпок виконується після запуску. Комісію задайте відповідно до вашого способу продажу; вона не є офіційним тарифом OLX. Без увімкненого Hotline використовуйте кеш і ручний довідник. Playwright потребує окремого встановлення Chromium.</p>
        </div>
      </Section>
      <div className="grid lg:grid-cols-2 gap-5">
        <Section title="Чорний список продавців">
          <div className="card divide-y divide-edge/60">
            {blacklist.length === 0 && <div className="p-4 text-sm text-muted">Порожньо. Додавай через кнопку 🚫 на картці лота.</div>}
            {blacklist.map(b => (
              <div key={b.id} className="flex items-center justify-between px-3.5 py-2">
                <span className="text-sm">{b.name}</span>
                <button className="btn-ghost !text-xs" onClick={async () => {
                  await api.del(`/api/blacklist/${b.id}`); toast(`${b.name} видалено з ЧС`); loadLists(); bump()
                }}><Trash2 size={12} /> Видалити</button>
              </div>
            ))}
          </div>
        </Section>

        <Section title={<span className="flex items-center gap-1.5"><Database size={14} className="text-amberx" /> Демо-дані</span>}>
          <div className="card p-4 space-y-2.5">
            <p className="text-[12px] text-muted">Окремі демонстраційні дані (не реальні продажі): 30 лотів, 24 ПК ринку, довідник цін і 2 збірки — щоб протестувати всі вкладки без 10-хвилинного парсингу.</p>
            <button className="btn-gold" onClick={async () => {
              if(!window.confirm('Оновити лише демо-дані? Ваші реальні лоти та збірки залишаться.'))return
              const r = await api.post<{ seeded: boolean; msg?: string }>('/api/demo?force=true')
              toast(r.seeded ? 'Демо-дані завантажено' : (r.msg || 'База не порожня'), r.seeded ? 'ok' : 'warn')
              bump(); loadLists()
            }}><Download size={14} /> Завантажити демо-дані</button>
          </div>
        </Section>
      </div>

      <Section title={<span className="flex items-center gap-1.5"><Store size={14} className="text-soft" /> Довідник магазинних цін (фолбек, редагується)</span>}>
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[620px]">
            <thead><tr className="bg-panel2">
              <th className="th">Ключ моделі</th><th className="th">Назва</th><th className="th">Категорія</th><th className="th">Ціна нового, ₴</th><th className="th">Джерело</th><th className="th"></th>
            </tr></thead>
            <tbody>
              {prices.map(p => (
                <tr key={p.id}>
                  <td className="td font-mono text-xs">{p.model_key}</td>
                  <td className="td"><input className="inp !py-1 !text-xs" defaultValue={p.name} onBlur={e => e.target.value !== p.name && updatePrice(p, { name: e.target.value })} /></td>
                  <td className="td text-xs text-muted">{p.category}</td>
                  <td className="td"><input className="inp !py-1 !text-xs !w-24 text-right" type="number" defaultValue={p.price}
                    onBlur={e => +e.target.value !== p.price && updatePrice(p, { price: +e.target.value })} /></td>
                  <td className="td text-xs text-muted">{p.source}</td>
                  <td className="td"><button className="btn-danger !p-1" onClick={async () => { await api.del(`/api/store-prices/${p.id}`); loadLists() }}><Trash2 size={12} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="p-3 border-t border-edge flex gap-2 flex-wrap items-end">
            <div><label className="lbl">Ключ</label><input className="inp !w-32" value={np.model_key} onChange={e => setNp({ ...np, model_key: e.target.value })} placeholder="ssd 500gb" /></div>
            <div className="flex-1 min-w-[140px]"><label className="lbl">Назва</label><input className="inp" value={np.name} onChange={e => setNp({ ...np, name: e.target.value })} /></div>
            <div><label className="lbl">Категорія</label>
              <select className="inp !w-36" value={np.category} onChange={e => setNp({ ...np, category: e.target.value })}>
                {['SSD', 'Блоки живлення', 'Корпуси', 'RAM', 'CPU', 'GPU', 'Охолодження'].map(c => <option key={c}>{c}</option>)}
              </select></div>
            <div><label className="lbl">Ціна</label><input className="inp !w-24" type="number" value={np.price || ''} onChange={e => setNp({ ...np, price: +e.target.value })} /></div>
            <button className="btn-ghost" onClick={async () => {
              if (!np.model_key || !np.price) { toast('Вкажи ключ і ціну', 'warn'); return }
              await api.post('/api/store-prices', np); setNp({ model_key: '', name: '', category: 'SSD', price: 0 }); loadLists(); toast('Позицію додано')
            }}><Plus size={14} /></button>
          </div>
        </div>
      </Section>
    </div>
  )

  async function addWord() {
    const w = newWord.trim().toLowerCase()
    if (!w || words.includes(w)) return
    const next = [...words, w]
    setWords(next); setNewWord('')
    await saveSettings({ stopwords: next })
  }

  async function updatePrice(p: StorePriceRow, patch: Partial<StorePriceRow>) {
    await api.put(`/api/store-prices/${p.id}`, { ...p, ...patch })
    toast(`Ціну «${p.name}» оновлено`)
    loadLists()
  }
}
