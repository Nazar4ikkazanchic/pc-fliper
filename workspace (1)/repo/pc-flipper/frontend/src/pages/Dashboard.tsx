import { useEffect, useState } from 'react'
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine } from 'recharts'
import { Wallet, Package, TrendingUp, Flame, ArrowRight, Bot, Database } from 'lucide-react'
import { api } from '../api'
import { useApp } from '../ctx'
import type { Dashboard as Dash } from '../types'
import { fmt } from '../types'
import { Stat, Section, ScoreBadge, Empty } from '../ui'

const tooltipStyle = {
  background: '#111827', border: '1px solid #1F2937', borderRadius: 8, fontSize: 12, color: '#E5E7EB',
}

export default function Dashboard() {
  const { refreshKey, go, settings } = useApp()
  const [d, setD] = useState<Dash | null>(null)

  useEffect(() => {
    api.get<Dash>('/api/dashboard').then(setD).catch(() => {})
  }, [refreshKey])

  if (!d) return <Empty text="Завантаження…" />

  const running = d.scan.components.running || d.scan.market.running
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-lg font-bold">Дашборд</h1>
          <p className="text-xs text-muted">Огляд капіталу, знахідок і ринку · {new Date().toLocaleDateString('uk-UA')}</p>
        </div>
        <span className={`chip border ${running ? 'bg-mint/10 text-mint border-mint/30 animate-pulse' : 'bg-panel2 text-muted border-edge'}`}>
          {running ? '● Сканування активне' : '○ Парсери в очікуванні'}
        </span>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="Поточний капітал" value={`${fmt(d.capital_now)} ₴`} tone="mint"
          sub={`вільно ${fmt(d.free_cash)} ₴ · ціль ${fmt(d.capital_goal)} ₴`} icon={<Wallet size={14} className="text-mint" />} />
        <Stat label="Гроші в активних збірках" value={`${fmt(d.in_builds)} ₴`}
          sub="закупівля + збірка + продаж" icon={<Package size={14} className="text-soft" />} />
        <Stat label="Чистий прибуток за місяць" value={`${d.month_profit >= 0 ? '+' : ''}${fmt(d.month_profit)} ₴`}
          tone={d.month_profit >= 0 ? 'mint' : 'danger'} icon={<TrendingUp size={14} className="text-mint" />} />
        <Stat label={`Золоті лоти (≥${d.gold_threshold})`} value={d.gold_count} tone="gold"
          sub={`зі ${d.listings_count} оголошень у базі`} icon={<Flame size={14} className="text-gold" />} />
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-3">
          <Section title={<span className="flex items-center gap-1.5"><Flame size={14} className="text-gold" /> Гарячі знахідки</span>}
            right={<button className="btn-ghost !text-xs" onClick={() => go('sniper')}>Всі лоти <ArrowRight size={12} /></button>}>
            {d.hot.length === 0 ? <Empty text="Поки порожньо — запусти парсер або демо-дані" /> : (
              <div className="card divide-y divide-edge/60">
                {d.hot.map(l => (
                  <button key={l.id} onClick={() => go('sniper')} className="w-full flex items-center gap-3 px-3.5 py-2.5 hover:bg-edge/20 text-left">
                    <ScoreBadge score={l.score} />
                    <div className="min-w-0 flex-1">
                      <div className="text-sm truncate">{l.title}</div>
                      <div className="text-[11px] text-muted">{l.normalized_model} · {l.city}{l.is_bundle ? ' · 🔥 комплект' : ''}</div>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="font-mono font-bold text-sm">{fmt(l.price)} ₴</div>
                      {l.discount_pct > 0 && <div className="text-[11px] text-mint">−{l.discount_pct.toFixed(0)}%</div>}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </Section>

          <Section title="Капітал у часі">
            <div className="card p-3 h-48">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={d.capital_history} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="cap" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#10B981" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="#10B981" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="date" tick={{ fill: '#6B7280', fontSize: 10 }} tickLine={false} axisLine={false} />
                  <YAxis tick={{ fill: '#6B7280', fontSize: 10 }} tickLine={false} axisLine={false} width={52}
                    tickFormatter={v => `${(v / 1000).toFixed(0)}k`} domain={['dataMin - 1000', 'dataMax + 1000']} />
                  <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => [`${fmt(v)} грн`, 'Капітал']} />
                  <ReferenceLine y={d.capital_goal} stroke="#F5C044" strokeDasharray="4 4"
                    label={{ value: `ціль ${fmt(d.capital_goal)}`, fill: '#F5C044', fontSize: 10, position: 'insideTopRight' }} />
                  <Area type="monotone" dataKey="capital" stroke="#10B981" strokeWidth={2} fill="url(#cap)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Section>
        </div>

        <div className="space-y-4">
          <Section title="Топ-3 ліквідні зв'язки" right={<button className="btn-ghost !text-xs" onClick={() => go('market')}>Ринок <ArrowRight size={12} /></button>}>
            {d.top_combos.length === 0 ? <Empty text="Немає даних ринку" /> : d.top_combos.map((c, i) => (
              <div key={c.combo} className="card p-3.5 mb-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono text-gold">#{i + 1}</span>
                  <span className="chip bg-mint/10 text-mint border border-mint/20">~{c.avg_days} дн.</span>
                </div>
                <div className="text-sm font-semibold mt-1">{c.combo}</div>
                <div className="text-[11px] text-muted mt-0.5">середня ціна продажу {fmt(c.avg_price)} ₴ · {c.count} продаж(ів)</div>
              </div>
            ))}
          </Section>

          <Section title="Статус системи">
            <div className="card p-3.5 space-y-2.5 text-[12px]">
              <div className="flex items-center justify-between">
                <span className="text-muted flex items-center gap-1.5"><Database size={13} /> Оголошень у базі</span>
                <span className="font-mono">{d.listings_count}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted flex items-center gap-1.5"><Bot size={13} /> AI-провайдер</span>
                <span className={d.ai_configured ? 'text-mint' : 'text-amberx'}>
                  {d.ai_provider}{d.ai_configured ? '' : ' · евристика'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">Останній скан</span>
                <span className="font-mono text-[11px]">
                  {d.scan.components.started_at ? new Date(d.scan.components.started_at).toLocaleString('uk-UA') : '—'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">Антибан-профіль</span>
                <span>{{ careful: 'Обережний', balanced: 'Збалансований', fast: 'Швидкий' }[settings?.scan_profile || 'balanced']}</span>
              </div>
            </div>
          </Section>
        </div>
      </div>
    </div>
  )
}
