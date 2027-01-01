// E12 R2: «Aparta una mesa». A heads-up for the store: no table is guaranteed; held 15 minutes after the time.
import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api } from '../../services/api'
import { useSession } from '../../app/session'
import { useToast } from '../Toast'

interface Res { id: number; day: string; start_time: string; hours: number; people: number; note: string | null; status: string }
interface Info { days: { day: string; tables: number }[]; mine: Res[]; hold_minutes: number }
const DAY = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })
const STATUS: Record<string, string> = { booked: 'Apartada', arrived: 'Llegaron', no_show: 'No llegaron', cancelled: 'Cancelada' }
const input = 'w-full bg-s7-night border border-s7-line px-3 py-2 text-white mt-1'

export function ApartaMesa() {
  const { account } = useSession()
  const location = useLocation()
  const toast = useToast()
  const [info, setInfo] = useState<Info | null>(null)
  const [f, setF] = useState({ day: '', start_time: '17:00', hours: '2', people: '2', note: '' })
  const load = useCallback(() => api.get<Info>('/public/library/tables').then(r => setInfo(r.data)).catch(() => {}), [])
  useEffect(() => { load() }, [load, account?.id])
  const isCustomer = account?.type === 'customer'
  const book = async () => {
    try {
      await api.post('/public/library/tables', { ...f, hours: Number(f.hours), people: Number(f.people), note: f.note || null })
      toast('Listo: te esperamos. Si no llegas, la mesa se libera a los 15 minutos.'); load()
    } catch (e) { toast((e as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? 'No se pudo apartar', 'error') }
  }
  const cancel = (id: number) => api.delete(`/public/library/tables/${id}`).then(load)
  return (
    <section id="mesa" className="s7-cut-sm bg-s7-panel/80 border border-s7-line p-5 scroll-mt-32">
      <p className="font-s7-mono text-xs uppercase tracking-[0.3em] text-s7-cyan">// aparta una mesa</p>
      <h2 className="text-xl font-bold text-white mt-1">¿Vienen a jugar? Avísanos</h2>
      <p className="text-sm text-gray-400 mt-1">Dinos cuándo llegan y cuántos son. Es un aviso para tenerles lugar, no una garantía; la mesa se espera {info?.hold_minutes ?? 15} minutos. La entrada a la ludoteca se paga al llegar.</p>
      {info && <p className="text-xs text-gray-500 mt-2">Mesas apartadas: {info.days.slice(0, 7).map(d => `${DAY.format(new Date(`${d.day}T12:00:00Z`))} ${d.tables}`).join(' · ')}</p>}
      {!isCustomer ? <p className="text-sm text-gray-300 mt-3"><Link to={`/entrar?from=${encodeURIComponent(location.pathname + '#mesa')}`} className="text-s7-neon">Entra o crea tu cuenta</Link> para apartar.</p> : (
        <div className="grid sm:grid-cols-5 gap-3 text-sm text-gray-400 mt-3">
          <label>Día<input type="date" value={f.day} onChange={e => setF({ ...f, day: e.target.value })} className={input} /></label>
          <label>Hora<input type="time" value={f.start_time} onChange={e => setF({ ...f, start_time: e.target.value })} className={input} /></label>
          <label>Horas<input type="number" min={0.5} max={12} step={0.5} value={f.hours} onChange={e => setF({ ...f, hours: e.target.value })} className={input} /></label>
          <label>Personas<input type="number" min={1} max={30} value={f.people} onChange={e => setF({ ...f, people: e.target.value })} className={input} /></label>
          <label>¿Qué quieren jugar? (opcional)<input value={f.note} onChange={e => setF({ ...f, note: e.target.value })} maxLength={200} className={input} /></label>
          <div className="sm:col-span-5"><button disabled={!f.day} onClick={book} className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-5 py-2 disabled:opacity-40">Apartar mesa</button></div>
        </div>
      )}
      {isCustomer && info && info.mine.length > 0 && (
        <ul className="mt-4 text-sm divide-y divide-s7-line">{info.mine.map(r => (
          <li key={r.id} className="py-2 flex items-center gap-3">
            <span className="flex-1 text-gray-200">{DAY.format(new Date(`${r.day}T12:00:00Z`))} · {r.start_time} · {r.hours} h · {r.people} personas{r.note ? ` · ${r.note}` : ''}</span>
            <span className="text-xs text-gray-400">{STATUS[r.status] ?? r.status}</span>
            {r.status === 'booked' && <button onClick={() => cancel(r.id)} className="text-xs text-gray-400 hover:text-s7-pink">Cancelar</button>}
          </li>))}</ul>
      )}
    </section>
  )
}
