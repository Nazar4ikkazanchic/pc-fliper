import { useState } from 'react'
import { LockKeyhole, ArrowRight } from 'lucide-react'
import { api, errorMessage } from './api'
export default function Login({ onSuccess }: { onSuccess: () => void }) {
  const [token,setToken]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('')
  return <div className="min-h-screen flex items-center justify-center p-5">
    <form className="card p-7 w-full max-w-md space-y-5" onSubmit={async e=>{
      e.preventDefault();setBusy(true);setError('')
      try { await api.post('/api/auth/login',{token});onSuccess() }
      catch(e){setError(errorMessage(e))} finally {setBusy(false)}
    }}>
      <div className="flex items-center gap-3 text-mint"><LockKeyhole size={26}/><div><h1 className="font-bold text-xl text-gray-100">PC FLIPPER</h1><p className="text-xs text-muted">Локальна CRM · захищений доступ</p></div></div>
      <p className="text-sm text-soft">Введіть код із вікна запуску сервера або файлу <code>.access-token</code>. На телефоні цей код вводиться один раз.</p>
      <div><label className="lbl" htmlFor="access">Код доступу</label><input id="access" className="inp" type="password" autoComplete="current-password" value={token} onChange={e=>setToken(e.target.value)} required minLength={8}/></div>
      {error&&<p role="alert" className="text-sm text-danger">{error}</p>}
      <button className="btn-primary w-full justify-center" disabled={busy}>{busy?'Перевірка…':'Увійти в CRM'}<ArrowRight size={15}/></button>
      <p className="text-[11px] text-muted">Доступ лише для вашого комп’ютера та довірених пристроїв у домашній мережі. Не відкривайте порт в інтернет.</p>
    </form>
  </div>
}
