// Public calendar (E9 task 4): /eventos (list by day or month grid, filters,
// private events section, iCal) and /eventos/:id.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import axios from 'axios'
import { useSession } from '../../app/session'
import { api } from '../../services/api'
import { gameStyle, money } from '../../components/shop/data'
import { SectionHeading } from '../../components/shop/ui'
import { Mascot } from '../../components/Mascot'
import { useGames } from '../../services/games'

export interface PublicEvent {
  id: number; title: string; kind: string; game_id: string | null; format: string | null; starts_at: string; ends_at: string
  status: string; capacity: number | null; entry_fee_cents: number; space_name: string | null; summary: string | null
  description_md: string | null; prizes_text: string | null; signed_up: number | null; signup_mode: string
  tournament?: { id: number; status: string; public_code: string } | null
  signup_open?: boolean; waitlist?: number; my_signup?: 'signed_up' | 'waitlist' | 'attended' | null
}
const TZ = 'America/Mexico_City'
const KIND: Record<string, string> = { tournament: 'Torneo', casual: 'Casual', release: 'Lanzamiento', league: 'Liga', ludoteca: 'Ludoteca', private: 'Privado', other: 'Evento' }
const d = (iso: string) => new Date(iso.endsWith('Z') ? iso : `${iso}Z`)
const dayKey = (iso: string) => new Intl.DateTimeFormat('en-CA', { timeZone: TZ }).format(d(iso))
const fmt = (iso: string, o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('es-MX', { timeZone: TZ, ...o }).format(d(iso))
const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line'

export function DateTile({ iso }: { iso: string }) {
  return (
    <span className="w-14 shrink-0 text-center border border-s7-line bg-s7-night py-1">
      <span className="block font-s7-mono text-[10px] uppercase text-s7-cyan">{fmt(iso, { weekday: 'short' })}</span>
      <span className="block text-xl font-bold text-white leading-none">{fmt(iso, { day: 'numeric' })}</span>
      <span className="block font-s7-mono text-[10px] uppercase text-gray-400">{fmt(iso, { month: 'short' })}</span>
    </span>
  )
}

function EventRow({ e }: { e: PublicEvent }) {
  const g = gameStyle(e.game_id)
  const left = e.capacity ? e.capacity - (e.signed_up ?? 0) : null
  return (
    <Link to={`/eventos/${e.id}`} className={`${panel} flex items-center gap-3 sm:gap-4 p-3 hover:border-s7-neon`}>
      <span className="font-s7-mono text-sm text-s7-cyan w-14 shrink-0">{fmt(e.starts_at, { hour: '2-digit', minute: '2-digit' })}</span>
      <span className="font-s7-mono text-xs w-12 shrink-0 hidden sm:block" style={{ color: g.accent }}>{e.game_id ? g.short : KIND[e.kind]?.slice(0, 4).toUpperCase()}</span>
      <span className="flex-1 min-w-0">
        <span className="block text-white line-clamp-2 sm:truncate">{e.title}</span>
        <span className="block text-xs text-gray-400 break-words"><span className="sm:hidden" style={{ color: g.accent }}>{e.game_id ? `${g.short} · ` : ''}</span>{[KIND[e.kind], e.format, e.space_name, e.entry_fee_cents ? `entrada ${money(e.entry_fee_cents / 100)}` : 'entrada libre'].filter(Boolean).join(' · ')}</span>
      </span>
      {e.signup_open && <span className="hidden sm:inline font-s7-mono text-[10px] uppercase px-2 py-1 border border-s7-neon text-s7-neon">Inscríbete</span>}
      {left !== null && <span className={`shrink-0 whitespace-nowrap font-s7-mono text-[10px] uppercase px-2 py-1 ${left > 0 ? 'bg-s7-cyan text-s7-ink' : 'bg-s7-pink text-s7-ink'}`}>{left > 0 ? `${left} lugares` : 'lleno'}</span>}
    </Link>
  )
}

export default function Events() {
  const games = useGames()
  const [game, setGame] = useState('')
  const [kind, setKind] = useState('')
  const [view, setView] = useState<'list' | 'month'>('list')
  const [month, setMonth] = useState(() => new Intl.DateTimeFormat('en-CA', { timeZone: TZ }).format(new Date()).slice(0, 7))
  const [rows, setRows] = useState<PublicEvent[] | null>(null)
  const [spaces, setSpaces] = useState<{ id: number; name: string; capacity: number; description: string | null }[]>([])
  useEffect(() => { api.get('/public/events/spaces').then(r => setSpaces(r.data)).catch(() => {}) }, [])
  useEffect(() => {
    const params: Record<string, string> = {}
    if (game) params.game = game
    if (kind) params.kind = kind
    if (view === 'month') {
      const [y, m] = month.split('-').map(Number)
      params.start = `${month}-01`
      params.end = new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10)
    }
    api.get<PublicEvent[]>('/public/events', { params }).then(r => setRows(r.data)).catch(() => setRows([]))
  }, [game, kind, view, month])
  const byDay = useMemo(() => {
    const m = new Map<string, PublicEvent[]>()
    for (const e of rows ?? []) m.set(dayKey(e.starts_at), [...(m.get(dayKey(e.starts_at)) ?? []), e])
    return m
  }, [rows])
  const chip = (on: boolean) => `px-3 py-1.5 text-sm border ${on ? 'border-s7-neon text-white bg-s7-violet' : 'border-s7-line text-gray-300 hover:border-s7-neon'}`

  return (
    <div className="max-w-6xl mx-auto px-4 py-10">
      <SectionHeading kicker="eventos y torneos" title="CARTELERA" />
      <div className="flex flex-wrap gap-2 mb-6">
        <button onClick={() => setGame('')} className={chip(!game)}>Todos</button>
        {games.map(g => <button key={g.id} onClick={() => setGame(g.id)} className={chip(game === g.id)}>{g.label}</button>)}
        <select value={kind} onChange={e => setKind(e.target.value)} className="bg-s7-night border border-s7-line text-gray-200 px-2 text-sm">
          <option value="">Todo tipo</option>{Object.entries(KIND).filter(([k]) => k !== 'private').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <span className="ml-auto flex gap-2">
          <button onClick={() => setView('list')} className={chip(view === 'list')}>Lista</button>
          <button onClick={() => setView('month')} className={chip(view === 'month')}>Mes</button>
        </span>
      </div>

      {view === 'month' ? (
        <MonthGrid month={month} setMonth={setMonth} byDay={byDay} />
      ) : rows === null ? <p className="text-gray-400">Cargando…</p> : rows.length === 0 ? (
        <div className="flex items-center gap-4 py-8"><Mascot pose="tablet" className="w-28" /><p className="text-gray-300">No hay eventos con esos filtros en las próximas semanas.</p></div>
      ) : (
        <div className="space-y-6">
          {[...byDay.entries()].map(([day, evs]) => (
            <div key={day} className="grid sm:grid-cols-[auto_1fr] gap-4">
              <DateTile iso={evs[0].starts_at} />
              <div className="space-y-2 min-w-0">{evs.map(e => <EventRow key={e.id} e={e} />)}</div>
            </div>
          ))}
        </div>
      )}

      <section id="celebra" className={`${panel} mt-12 p-6 grid md:grid-cols-[1fr_auto] gap-6 scroll-mt-32`}>
        <div>
          <SectionHeading kicker="privado" title="CELEBRA AQUI" />
          <p className="text-gray-300 mb-3">Cumpleaños, grupos de amigos, equipos o empresas: reserva una zona de juego o la zona completa.</p>
          <ul className="text-gray-200 space-y-1 mb-4">{spaces.map(s => <li key={s.id}>· {s.name}: hasta {s.capacity} personas</li>)}</ul>
          <p className="text-sm text-gray-400">Pídelo en tienda o por WhatsApp; muy pronto también desde aquí.</p>
        </div>
        <Mascot pose="welcome" className="w-40 self-center" />
      </section>
      <p className="text-xs text-gray-500 mt-6">Agrega la cartelera a tu calendario: <a href="/api/v1/public/events/calendar.ics" className="text-s7-neon">calendario .ics</a></p>
    </div>
  )
}

function MonthGrid({ month, setMonth, byDay }: { month: string; setMonth: (m: string) => void; byDay: Map<string, PublicEvent[]> }) {
  const [y, m] = month.split('-').map(Number)
  const first = new Date(Date.UTC(y, m - 1, 1))
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate()
  const lead = (first.getUTCDay() + 6) % 7
  const shift = (n: number) => { const x = new Date(Date.UTC(y, m - 1 + n, 1)); setMonth(x.toISOString().slice(0, 7)) }
  const title = new Intl.DateTimeFormat('es-MX', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(first)
  return (
    <div>
      <div className="flex items-center gap-4 mb-3">
        <button onClick={() => shift(-1)} className="text-s7-neon">←</button>
        <h3 className="text-white font-semibold capitalize">{title}</h3>
        <button onClick={() => shift(1)} className="text-s7-neon">→</button>
      </div>
      <div className="grid grid-cols-7 gap-1 text-xs">
        {['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'].map(w => <div key={w} className="text-center font-s7-mono uppercase text-gray-500 py-1">{w}</div>)}
        {Array.from({ length: lead }, (_, i) => <div key={`x${i}`} />)}
        {Array.from({ length: days }, (_, i) => {
          const key = `${month}-${String(i + 1).padStart(2, '0')}`
          const evs = byDay.get(key) ?? []
          return (
            <div key={key} className={`min-h-24 border border-s7-line p-1 ${evs.length ? 'bg-s7-panel' : 'bg-s7-night/40'}`}>
              <div className="text-gray-400">{i + 1}</div>
              {evs.map(e => (
                <Link key={e.id} to={`/eventos/${e.id}`} className="block truncate text-[11px] text-white hover:text-s7-neon" style={{ borderLeft: `2px solid ${gameStyle(e.game_id).accent}`, paddingLeft: 3 }}>
                  {fmt(e.starts_at, { hour: '2-digit', minute: '2-digit' })} {e.title}
                </Link>
              ))}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function EventDetail() {
  const { id } = useParams()
  const [e, setE] = useState<PublicEvent | null | false>(null)
  const load = useCallback(() => api.get<PublicEvent>(`/public/events/${id}`).then(r => setE(r.data)).catch(() => setE(false)), [id])
  useEffect(() => { load() }, [load])
  if (e === null) return <p className="max-w-3xl mx-auto px-4 py-16 text-gray-400">Cargando…</p>
  if (e === false) return (
    <div className="max-w-3xl mx-auto px-4 py-16 flex items-center gap-6"><Mascot pose="tableflip" className="w-36" />
      <div><p className="text-white text-xl">No encontramos ese evento.</p><Link to="/eventos" className="text-s7-neon">Ver la cartelera →</Link></div></div>
  )
  const left = e.capacity ? e.capacity - (e.signed_up ?? 0) : null
  return (
    <div className="max-w-4xl mx-auto px-4 py-10 grid md:grid-cols-[1fr_auto] gap-8">
      <div>
        <Link to="/eventos" className="text-sm text-s7-neon">← Cartelera</Link>
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase mt-4" style={{ color: gameStyle(e.game_id).accent }}>// {KIND[e.kind] ?? 'evento'}{e.format ? ` · ${e.format}` : ''}</p>
        <h1 className="text-3xl sm:text-4xl font-bold text-white mt-1">{e.title}</h1>
        {e.status === 'cancelled' && <p className="mt-2 inline-block bg-s7-pink text-s7-ink px-2 py-1 font-semibold">Cancelado</p>}
        <p className="text-lg text-gray-200 mt-3 capitalize">{fmt(e.starts_at, { weekday: 'long', day: 'numeric', month: 'long' })} · {fmt(e.starts_at, { hour: '2-digit', minute: '2-digit' })}–{fmt(e.ends_at, { hour: '2-digit', minute: '2-digit' })}</p>
        <dl className="grid grid-cols-2 gap-3 mt-6 text-sm">
          <div className={`${panel} p-3`}><dt className="text-gray-400">Entrada</dt><dd className="text-white text-lg">{e.entry_fee_cents ? money(e.entry_fee_cents / 100) : 'Libre'}</dd></div>
          <div className={`${panel} p-3`}><dt className="text-gray-400">Lugares</dt><dd className="text-white text-lg">{left === null ? 'Sin límite' : left > 0 ? `${left} de ${e.capacity}` : 'Lleno'}</dd></div>
          {e.space_name && <div className={`${panel} p-3 col-span-2`}><dt className="text-gray-400">Dónde</dt><dd className="text-white">{e.space_name}</dd></div>}
        </dl>
        {e.summary && <p className="text-gray-300 mt-6">{e.summary}</p>}
        {e.description_md && <p className="text-gray-300 mt-3 whitespace-pre-line">{e.description_md}</p>}
        {e.prizes_text && <><h2 className="text-white font-semibold mt-6">Premios</h2><p className="text-gray-300 whitespace-pre-line">{e.prizes_text}</p></>}
        {e.tournament && ['in_progress', 'top_cut', 'completed'].includes(e.tournament.status) && (
          <Link to={`/torneo/${e.tournament.public_code}`} className="inline-block mt-6 s7-cut-sm border border-s7-neon text-s7-neon hover:bg-s7-neon hover:text-s7-ink font-semibold px-5 py-2">{e.tournament.status === 'completed' ? 'Ver resultados' : 'Ver emparejamientos y mi mesa'}</Link>
        )}
        <SignupBox e={e} reload={load} />
      </div>
      <Mascot pose={e.kind === 'tournament' ? 'throw' : 'wink'} className="w-44 hidden md:block self-start mt-16" />
    </div>
  )
}

function SignupBox({ e, reload }: { e: PublicEvent; reload: () => void }) {
  const { account } = useSession()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const isCustomer = account?.type === 'customer'
  const full = e.capacity !== null && (e.signed_up ?? 0) >= e.capacity
  const act = async (method: 'post' | 'delete') => {
    setBusy(true); setMsg(null)
    try {
      const { data } = await api[method](`/public/events/${e.id}/signup`)
      setMsg(method === 'delete' ? 'Cancelaste tu lugar.' : data.status === 'waitlist' ? 'Quedaste en la lista de espera. Te avisamos por correo si se libera un lugar.' : '¡Listo! Te enviamos la confirmación por correo.')
      reload()
    } catch (err) {
      setMsg(axios.isAxiosError(err) && typeof err.response?.data?.detail === 'string' ? err.response.data.detail : 'No se pudo. Intenta de nuevo.')
    } finally { setBusy(false) }
  }
  const btn = 's7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3 disabled:opacity-50'
  if (e.status === 'cancelled') return null
  if (!e.signup_open) {
    if (e.signup_mode === 'none') return <p className="text-sm text-gray-400 mt-8">Sin inscripción: solo llega.</p>
    return <p className="text-sm text-gray-400 mt-8">{e.signup_mode === 'tournament' ? 'Inscríbete en tienda; la inscripción en línea a torneos llega muy pronto.' : 'La inscripción ya cerró.'}</p>
  }
  return (
    <div className={`${panel} p-5 mt-8`}>
      {e.my_signup === 'signed_up' || e.my_signup === 'attended' ? (
        <>
          <p className="text-white font-semibold">✔ Estás inscrito</p>
          <p className="text-sm text-gray-400 mt-1">Te recordamos por correo un día antes. ¿Ya no puedes venir? Libera tu lugar.</p>
          <button disabled={busy} onClick={() => act('delete')} className="mt-3 text-sm px-4 py-2 border border-s7-line text-gray-300 hover:border-s7-pink">Cancelar mi lugar</button>
        </>
      ) : e.my_signup === 'waitlist' ? (
        <>
          <p className="text-white font-semibold">⏳ Estás en la lista de espera</p>
          <p className="text-sm text-gray-400 mt-1">Si se libera un lugar, es tuyo y te avisamos por correo.</p>
          <button disabled={busy} onClick={() => act('delete')} className="mt-3 text-sm px-4 py-2 border border-s7-line text-gray-300 hover:border-s7-pink">Salir de la lista</button>
        </>
      ) : isCustomer ? (
        <>
          <button disabled={busy} onClick={() => act('post')} className={btn}>{full ? 'Entrar a la lista de espera' : 'Inscribirme'}</button>
          {full && <p className="text-sm text-gray-400 mt-2">Está lleno{e.waitlist ? ` y hay ${e.waitlist} en espera` : ''}.</p>}
        </>
      ) : account ? (
        <p className="text-sm text-gray-400">Las inscripciones en línea son con cuenta de cliente. El staff inscribe desde el calendario de la tienda.</p>
      ) : (
        <>
          <Link to={`/entrar?from=${encodeURIComponent(`/eventos/${e.id}`)}`} className={`${btn} inline-block`}>Entra para inscribirte</Link>
          <p className="text-sm text-gray-400 mt-2">¿No tienes cuenta? Créala en un minuto y ganas puntos en cada compra.</p>
        </>
      )}
      {msg && <p className="text-sm text-s7-cyan mt-3">{msg}</p>}
    </div>
  )
}
