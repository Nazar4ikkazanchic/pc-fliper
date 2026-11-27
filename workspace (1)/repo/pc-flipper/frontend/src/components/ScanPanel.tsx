import { useEffect, useRef } from 'react'
import { Square, Terminal } from 'lucide-react'
import { useApp } from '../ctx'
import { api, errorMessage } from '../api'
import { Progress, Spinner } from '../ui'

const STAGES: Record<string, string[]> = {
  components: ['Збір магазинів', 'Збір OLX', 'Детальний парсинг описів', 'ШІ-аналіз'],
  market: ['Збір OLX (готові ПК)', 'ШІ-екстракція конфігурацій'],
}

export default function ScanPanel({ kind }: { kind: 'components' | 'market' }) {
  const { scan, logs, toast } = useApp()
  const st = scan[kind]
  const logRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight })
  }, [logs])

  const stages = STAGES[kind]
  const activeIdx = stages.findIndex(s => st.stage.startsWith(s.split(' (')[0]) || (s==='ШІ-аналіз' && st.stage.startsWith('Аналіз')))
  const visibleLogs = logs.slice(-9)

  return (
    <div className="card p-4 space-y-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 text-sm font-semibold">
          {st.running ? <Spinner /> : <Terminal size={15} className="text-muted" />}
          {st.running ? st.stage || 'Працює…' : st.stage === 'Завершено' ? 'Останній скан завершено' : 'Парсер готовий до запуску'}
        </div>
        {st.running && (
          <button className="btn-danger" onClick={async () => {
            try {await api.post(`/api/scan/${kind}/stop`);toast('Зупинка: зберігаємо все знайдене', 'warn')}catch(e){toast(errorMessage(e),'err')}
          }}>
            <Square size={13} /> Зупинити і зберегти знайдене
          </button>
        )}
      </div>

      {st.running && (
        <>
          <div className="flex items-center gap-1.5 flex-wrap">
            {stages.map((s, i) => (
              <span key={s} className={`chip border ${i < activeIdx ? 'bg-mint/10 text-mint border-mint/30'
                : i === activeIdx ? 'bg-amberx/10 text-amberx border-amberx/40 animate-pulse'
                  : 'bg-panel2 text-muted border-edge'}`}>
                {i + 1}. {s}
              </span>
            ))}
          </div>
          <Progress value={st.processed} max={st.total} />
          <div className="flex justify-between text-[11px] text-muted font-mono">
            <span>Оброблено {st.processed}/{st.total}</span>
            <span className="text-mint">Збережено: {st.found}</span>
          </div>
        </>
      )}

      {visibleLogs.length > 0 && (
        <div ref={logRef} className="bg-ink/70 border border-edge/60 rounded-lg p-2.5 max-h-36 overflow-y-auto space-y-0.5">
          {visibleLogs.map((l, i) => (
            <div key={i} className={`log-line ${l.level === 'error' ? 'text-danger' : l.level === 'warn' ? 'text-amberx' : l.level === 'ok' ? 'text-mint' : 'text-soft'}`}>
              <span className="text-muted">{l.ts ? new Date(l.ts).toLocaleTimeString('uk-UA') : ''}</span> {l.msg}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
