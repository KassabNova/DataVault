// E12 «Voy a ir»: say you'll come to play; everyone sees how many are coming (counts only, never names).
import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api } from '../../services/api'
import { useSession } from '../../app/session'
import { useToast } from '../Toast'

interface Slot { period: string; count: number; mine: boolean }
interface Week { periods: { id: string; label: string }[]; days: { day: string; slots: Slot[] }[] }

const DAY = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })

export function VoyAIr({ days = 7 }: { days?: number }) {
  const { account } = useSession()
  const location = useLocation()
  const toast = useToast()
  const [w, setW] = useState<Week | null>(null)
  const load = useCallback(() => api.get<Week>('/public/visits').then(r => setW(r.data)).catch(() => setW(null)), [])
  useEffect(() => { load() }, [load, account?.id])
  if (!w) return null
  const isCustomer = account?.type === 'customer'
  const toggle = async (day: string, s: Slot) => {
    try {
      const r = s.mine ? await api.delete<Week>('/public/me/visits', { params: { day, period: s.period } })
        : await api.post<Week>('/public/me/visits', { day, period: s.period })
      setW(r.data)
      if (!s.mine) toast('¡Te esperamos! Quedó en «Voy a ir».')
    } catch { toast('No se pudo guardar') }
  }
  const label = (p: string) => w.periods.find(x => x.id === p)?.label ?? p
  return (
    <section className="s7-cut-sm bg-s7-panel/80 border border-s7-line p-5">
      <p className="font-s7-mono text-xs uppercase tracking-[0.3em] text-s7-cyan">// voy a ir</p>
      <h2 className="text-xl font-bold text-white mt-1">¿Quién viene a jugar?</h2>
      <p className="text-sm text-gray-400 mt-1">Marca cuándo vienes para que otros sepan que habrá con quién jugar. Solo se ve cuántos van, nunca quién.</p>
      {!isCustomer && <p className="text-sm text-gray-300 mt-2"><Link to={`/entrar?from=${encodeURIComponent(location.pathname)}`} className="text-s7-neon">Entra o crea tu cuenta</Link> para marcar que vas.</p>}
      <div className="mt-4 overflow-x-auto">
        <table className="text-sm min-w-full">
          <thead><tr><th />{w.days.slice(0, days).map(d => <th key={d.day} className="px-1 pb-2 font-s7-mono text-[11px] uppercase text-gray-400 whitespace-nowrap">{DAY.format(new Date(`${d.day}T12:00:00Z`))}</th>)}</tr></thead>
          <tbody>{w.periods.map(p => (
            <tr key={p.id}>
              <td className="pr-2 py-1 text-xs text-gray-400 whitespace-nowrap">{p.label}</td>
              {w.days.slice(0, days).map(d => {
                const s = d.slots.find(x => x.period === p.id)!
                return (
                  <td key={d.day} className="px-1 py-1">
                    <button disabled={!isCustomer} onClick={() => toggle(d.day, s)} aria-pressed={s.mine}
                      aria-label={`${label(p.id)} ${d.day}: ${s.count} van${s.mine ? ', tú también' : ''}`}
                      className={`w-full min-w-16 s7-cut-sm border px-2 py-1.5 text-center transition-colors disabled:cursor-default ${s.mine ? 'border-s7-neon bg-s7-violet/40 text-white' : s.count ? 'border-s7-line text-gray-200 hover:border-s7-neon' : 'border-s7-line/50 text-gray-600 hover:border-s7-neon'}`}>
                      <span className="font-bold">{s.count}</span>{s.mine && <span className="block text-[10px] uppercase tracking-wider">voy ✓</span>}
                    </button>
                  </td>
                )
              })}
            </tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  )
}
