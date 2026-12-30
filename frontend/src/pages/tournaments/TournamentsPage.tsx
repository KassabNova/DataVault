// Staff tournaments (E3 task 7): upcoming tournament events, create, and the runner
// (players with check-in, rounds with keyboard results, swap, undo, timer, standings, CSV).
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN, parseMXN } from '../../services/money'
import { useGames } from '../../services/games'
import { useToast } from '../../components/Toast'
import { useConfirm } from '../../components/ConfirmDialog'
import { CustomerPicker, type CustomerHit } from '../../components/CustomerPicker'
import { errorText } from '../pos/util'

interface TSummary { id: number; event_id: number; name: string; game_id: string; status: string; kind: string; current_round: number; max_players: number | null }
interface Ev { id: number; title: string; starts_at: string; game_id: string | null; signup_mode: string; status: string; capacity: number | null; entry_fee_cents: number; tournament_id: number | null; signed_up: number | null }
interface Player { id: number; name: string; customer_id: number | null; status: string; wins: number; losses: number; draws: number; points: number; rank: number | null; final_place: number | null; payment_status: string; waive_reason?: string | null }
interface Pairing { table: number; p1_id: number; p1_name: string; p2_id: number | null; p2_name: string; reported: boolean; result: { p1_wins: number; p2_wins: number; draws: number; draw: boolean } | null }
interface Round { round: number; stage: string; status: string; pairings: Pairing[] }
interface Timer { state: string; remaining_seconds: number; now: string }
interface Detail extends TSummary {
  format: string | null; entry_fee_cents: number; swiss_rounds: number | null; suggested_rounds: number; public_code: string; round_minutes: number; top_cut_size: number
  late_reg_until_round: number; players: Player[]; rounds: Round[]; timer: Timer
  standings: { rank: number; id: number; name: string; points: number; record: string; omw: number; gw: number; ogw: number }[]
}

const KINDS: Record<string, string> = { swiss: 'Suizo', swiss_top_cut: 'Suizo + corte', single_elimination: 'Eliminación directa', casual: 'Casual' }
const STATUS: Record<string, string> = { registration: 'Inscripción', in_progress: 'En curso', completed: 'Terminado', cancelled: 'Cancelado' }
const PSTATUS: Record<string, string> = { registered: 'Inscrito en línea', checked_in: 'Presente', waitlist: 'En espera', cancelled: 'Canceló', dropped: 'Se retiró' }
const RESULTS: [string, string, number, number, boolean][] = [['q', '2-0', 2, 0, false], ['w', '2-1', 2, 1, false], ['e', '1-2', 1, 2, false], ['r', '0-2', 0, 2, false], ['d', 'Empate', 1, 1, true]]
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1.5 text-sm disabled:opacity-40'
const btn2 = 'border dark:border-gray-700 rounded px-3 py-1.5 text-sm hover:border-indigo-500 disabled:opacity-40'
const WHEN = new Intl.DateTimeFormat('es-MX', { timeZone: 'America/Mexico_City', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const mmss = (s: number) => `${s < 0 ? '−' : ''}${Math.floor(Math.abs(s) / 60)}:${String(Math.abs(s) % 60).padStart(2, '0')}`

export default function TournamentsPage() {
  const [params, setParams] = useSearchParams()
  const id = params.get('id')
  return id ? <Runner id={Number(id)} onBack={() => setParams({})} /> : <Overview onOpen={tid => setParams({ id: String(tid) })} />
}

function Overview({ onOpen }: { onOpen: (id: number) => void }) {
  const toast = useToast()
  const games = useGames()
  const [events, setEvents] = useState<Ev[] | null>(null)
  const [list, setList] = useState<TSummary[]>([])
  const [form, setForm] = useState<{ name: string; game_id: string; kind: string; max: string; fee: string } | null>(null)
  useEffect(() => {
    api.get<Ev[]>('/events').then(r => setEvents(r.data.filter(e => e.signup_mode === 'tournament' && e.status !== 'cancelled'))).catch(() => setEvents([]))
    api.get<TSummary[]>('/tournaments').then(r => setList(r.data))
  }, [])
  const open = async (e: Ev) => { try { const { data } = await api.post(`/tournaments/for-event/${e.id}`); onOpen(data.id) } catch (err) { toast(errorText(err), 'error') } }
  const create = async () => {
    if (!form?.name.trim() || !form.game_id) return
    try {
      const { data } = await api.post('/tournaments', { name: form.name, game_id: form.game_id, kind: form.kind, max_players: form.max ? Number(form.max) : null, entry_fee_cents: parseMXN(form.fee) ?? 0 })
      onOpen(data.id)
    } catch (err) { toast(errorText(err), 'error') }
  }
  const byEvent = new Map(list.map(t => [t.event_id, t]))
  const live = list.filter(t => t.status === 'in_progress')
  const done = list.filter(t => t.status === 'completed').slice(0, 10)
  return (
    <div className="p-6 max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold mr-auto">Torneos</h1>
        <Link to="/tienda/eventos" className={btn2}>Series semanales en el calendario</Link>
        <button onClick={() => setForm({ name: '', game_id: games[0]?.id ?? '', kind: 'swiss', max: '', fee: '0' })} className={btn}>+ Torneo de hoy</button>
      </div>
      {form && (
        <div className="bg-white dark:bg-gray-800 rounded p-4 flex flex-wrap items-end gap-2">
          <label className="text-xs text-gray-500 flex-1 min-w-48">Nombre<input autoFocus value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} className={`${field} block w-full mt-1`} /></label>
          <label className="text-xs text-gray-500">Juego<select value={form.game_id} onChange={e => setForm({ ...form, game_id: e.target.value })} className={`${field} block mt-1`}>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}</select></label>
          <label className="text-xs text-gray-500">Formato<select value={form.kind} onChange={e => setForm({ ...form, kind: e.target.value })} className={`${field} block mt-1`}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="text-xs text-gray-500">Cupo<input type="number" min={2} value={form.max} onChange={e => setForm({ ...form, max: e.target.value })} className={`${field} block mt-1 w-20`} /></label>
          <label className="text-xs text-gray-500">Entrada ($)<input inputMode="decimal" value={form.fee} onChange={e => setForm({ ...form, fee: e.target.value })} className={`${field} block mt-1 w-24`} /></label>
          <button onClick={create} className={btn}>Crear y abrir</button><button onClick={() => setForm(null)} className={btn2}>Cancelar</button>
        </div>
      )}
      {live.length > 0 && <section><h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">En curso</h2>
        <div className="grid sm:grid-cols-2 gap-3">{live.map(t => <button key={t.id} onClick={() => onOpen(t.id)} className="text-left bg-indigo-600/15 border border-indigo-500 rounded p-4"><p className="font-semibold">{t.name}</p><p className="text-xs text-gray-400">Ronda {t.current_round} · {KINDS[t.kind]}</p></button>)}</div></section>}
      <section>
        <h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">Próximos torneos del calendario</h2>
        <div className="bg-white dark:bg-gray-800 rounded divide-y dark:divide-gray-700">
          {(events ?? []).map(e => {
            const t = byEvent.get(e.id)
            return (
              <div key={e.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
                <span className="w-40 text-gray-500 capitalize">{WHEN.format(new Date(`${e.starts_at}Z`))}</span>
                <span className="flex-1 font-medium">{e.title}</span>
                <span className="text-xs text-gray-500">{e.signed_up ?? 0}{e.capacity ? `/${e.capacity}` : ''} inscritos · {e.entry_fee_cents ? formatMXN(e.entry_fee_cents) : 'gratis'}</span>
                <span className="text-xs">{t ? STATUS[t.status] : 'Sin abrir'}</span>
                <button onClick={() => open(e)} disabled={!e.game_id} title={e.game_id ? '' : 'El evento no tiene juego: complétalo en el calendario'} className={btn2}>{t ? 'Abrir' : 'Preparar'}</button>
              </div>
            )
          })}
          {events?.length === 0 && <p className="p-4 text-sm text-gray-500">Sin torneos en el calendario. Crea una serie semanal o un torneo de hoy.</p>}
        </div>
      </section>
      {done.length > 0 && <section><h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">Terminados</h2>
        <ul className="text-sm space-y-1">{done.map(t => <li key={t.id}><button onClick={() => onOpen(t.id)} className="text-indigo-500 hover:underline">{t.name}</button></li>)}</ul></section>}
    </div>
  )
}

function Runner({ id, onBack }: { id: number; onBack: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [t, setT] = useState<Detail | null>(null)
  const [tab, setTab] = useState<'players' | 'round' | 'standings' | 'prizes'>('players')
  const load = useCallback(() => api.get<Detail>(`/tournaments/${id}`).then(r => { setT(r.data); return r.data }), [id])
  useEffect(() => { load().then(d => setTab(d.status === 'in_progress' ? 'round' : d.status === 'completed' ? 'standings' : 'players')) }, [load])
  const act = async (path: string, ok: string, body?: unknown) => {
    try { await api.post(`/tournaments/${id}/${path}`, body); toast(ok); const d = await load(); if (path === 'start' || path === 'next-round') setTab('round'); if (d.status === 'completed') setTab('standings') } catch (e) { toast(errorText(e), 'error') }
  }
  if (!t) return <p className="p-6 text-gray-500">Cargando…</p>
  const here = t.players.filter(p => p.status === 'checked_in').length
  const cur = t.rounds[t.rounds.length - 1]
  const pending = cur?.pairings.filter(p => !p.reported).length ?? 0
  return (
    <div className="p-6 max-w-6xl">
      <button onClick={onBack} className="text-sm text-indigo-500 mb-2">← Torneos</button>
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold">{t.name}</h1>
        <span className="text-xs px-2 py-0.5 rounded bg-indigo-600/20 text-indigo-300">{STATUS[t.status]}</span>
        <span className="text-xs text-gray-500">{KINDS[t.kind]}{t.kind !== 'single_elimination' ? ` · ${t.swiss_rounds ?? t.suggested_rounds} rondas${t.top_cut_size ? ` + top ${t.top_cut_size}` : ''}` : ''} · {t.round_minutes} min · código {t.public_code}</span>
        <div className="ml-auto flex flex-wrap gap-2">
          {t.status === 'registration' && <button disabled={here < 2} onClick={() => act('start', 'Ronda 1 emparejada')} className={btn}>Iniciar con {here} presentes</button>}
          {t.status === 'in_progress' && <button disabled={pending > 0} onClick={() => act('next-round', 'Siguiente ronda emparejada')} className={btn} title={pending ? `Faltan ${pending} resultados` : ''}>Siguiente ronda</button>}
          {t.status === 'in_progress' && <button disabled={pending > 0} onClick={async () => (await confirm({ message: '¿Cerrar el torneo con estas posiciones?', confirmText: 'Cerrar' })) && act('complete', 'Torneo terminado')} className={btn2}>Cerrar torneo</button>}
          <a href={`/torneo/${t.public_code}/pantalla`} target="_blank" rel="noreferrer" className={btn2}>📺 Pantalla</a>
          <a href={`/torneo/${t.public_code}`} target="_blank" rel="noreferrer" className={btn2}>Página pública</a>
          <a href={`/api/v1/tournaments/${id}/standings.csv`} className={btn2}>CSV</a>
          {['registration', 'in_progress'].includes(t.status) && <button onClick={async () => (await confirm({ message: '¿Cancelar el torneo?', danger: true, confirmText: 'Cancelar torneo' })) && act('cancel', 'Torneo cancelado')} className="text-xs text-red-500">Cancelar</button>}
        </div>
      </div>
      <div className="flex gap-1 border-b dark:border-gray-700 mb-4 overflow-x-auto">
        {([['players', `Jugadores (${t.players.filter(p => ['registered', 'checked_in', 'dropped'].includes(p.status)).length})`], ['round', cur ? `Ronda ${cur.round}${cur.stage === 'top' ? ' · eliminación' : ''}` : 'Rondas'], ['standings', 'Posiciones'], ['prizes', 'Premios']] as const).map(([k, v]) => (
          <button key={k} onClick={() => setTab(k)} className={`px-4 py-2 text-sm -mb-px border-b-2 whitespace-nowrap ${tab === k ? 'border-indigo-500 text-white' : 'border-transparent text-gray-400'}`}>{v}</button>
        ))}
      </div>
      {tab === 'players' && <Players t={t} reload={load} />}
      {tab === 'round' && <Rounds t={t} reload={load} />}
      {tab === 'standings' && <Standings t={t} />}
      {tab === 'prizes' && <Prizes t={t} reload={load} />}
    </div>
  )
}

function Players({ t, reload }: { t: Detail; reload: () => Promise<Detail> }) {
  const toast = useToast()
  const [pick, setPick] = useState<CustomerHit | null>(null)
  const [guest, setGuest] = useState('')
  const [settings, setSettings] = useState(false)
  const [waiving, setWaiving] = useState<{ id: number; reason: string } | null>(null)
  const nav = useNavigate()
  const fee = t.entry_fee_cents > 0
  const owing = t.players.filter(p => ['registered', 'checked_in', 'dropped'].includes(p.status) && p.payment_status === 'unpaid')
  const paid = t.players.filter(p => p.payment_status === 'paid').length
  const waive = async (p: Player, reason: string | null) => {
    try { await api.post(`/tournaments/${t.id}/players/${p.id}/waive`, { reason }); setWaiving(null); reload() } catch (e) { toast(errorText(e), 'error') }
  }
  const open = t.status === 'registration' || (t.status === 'in_progress' && t.rounds.length < t.late_reg_until_round)
  const add = async () => {
    try { const { data } = await api.post(`/tournaments/${t.id}/players`, pick ? { name: pick.name, customer_id: pick.id } : { name: guest }); toast(data.status === 'waitlist' ? 'Está lleno: quedó en espera' : `Inscrito: ${data.name}`); setPick(null); setGuest(''); reload() }
    catch (e) { toast(errorText(e), 'error') }
  }
  const call = async (p: Player, how: 'check-in' | 'drop') => {
    try { if (how === 'check-in') await api.post(`/tournaments/${t.id}/players/${p.id}/check-in`); else await api.delete(`/tournaments/${t.id}/players/${p.id}`); reload() } catch (e) { toast(errorText(e), 'error') }
  }
  const order = { checked_in: 0, registered: 1, waitlist: 2, dropped: 3, cancelled: 4 } as Record<string, number>
  const rows = [...t.players].sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9) || a.name.localeCompare(b.name))
  return (
    <div className="grid lg:grid-cols-[1fr_20rem] gap-4 items-start">
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">Jugador</th><th className="p-3">Estado</th><th className="p-3">Pago</th><th className="p-3" /></tr></thead>
          <tbody>{rows.map(p => (
            <tr key={p.id} className={`border-t dark:border-gray-700 ${['cancelled', 'dropped'].includes(p.status) ? 'opacity-50' : ''}`}>
              <td className="p-3">{p.name}{p.customer_id && <span className="text-xs text-gray-500"> · cliente</span>}</td>
              <td className="p-3 text-xs">{PSTATUS[p.status] ?? p.status}</td>
              <td className="p-3 text-xs">
                {!fee ? <span className="text-gray-500">—</span>
                  : p.payment_status === 'paid' ? <span className="text-green-600">Pagado</span>
                  : p.payment_status === 'waived' ? <span title={p.waive_reason ?? ''} className="text-indigo-400">Exento · {p.waive_reason} <button onClick={() => waive(p, null)} className="text-gray-500 hover:underline">deshacer</button></span>
                  : waiving?.id === p.id ? <span className="flex gap-1"><input autoFocus value={waiving.reason} onChange={e => setWaiving({ id: p.id, reason: e.target.value })}
                      onKeyDown={e => { if (e.key === 'Enter' && waiving.reason.trim()) waive(p, waiving.reason); if (e.key === 'Escape') setWaiving(null) }} placeholder="Motivo (premio, staff…)" className={`${field} py-0.5 text-xs w-40`} />
                      <button disabled={!waiving.reason.trim()} onClick={() => waive(p, waiving.reason)} className="text-indigo-500 disabled:opacity-40">OK</button></span>
                  : ['cancelled', 'waitlist'].includes(p.status) ? <span className="text-gray-500">—</span>
                  : <span className="text-amber-500">Pendiente <button onClick={() => setWaiving({ id: p.id, reason: '' })} className="text-gray-500 hover:underline ml-1">exentar</button></span>}
              </td>
              <td className="p-3 text-right space-x-3 whitespace-nowrap">
                {p.status === 'registered' && <button onClick={() => call(p, 'check-in')} className="text-xs text-green-600 hover:underline">✔ Llegó</button>}
                {['registered', 'checked_in', 'waitlist'].includes(p.status) && t.status !== 'completed' && <button onClick={() => call(p, 'drop')} className="text-xs text-red-500 hover:underline">{t.rounds.length ? 'Retirar' : 'Quitar'}</button>}
              </td>
            </tr>))}
            {rows.length === 0 && <tr><td colSpan={4} className="p-6 text-center text-gray-500">Nadie inscrito todavía.</td></tr>}
          </tbody></table>
      </div>
      <div className="space-y-4">
        {open && <div className="bg-white dark:bg-gray-800 rounded p-4 space-y-2">
          <p className="font-semibold text-sm">Inscribir en mostrador</p>
          <CustomerPicker value={pick} onChange={setPick} compact />
          {!pick && <input value={guest} onChange={e => setGuest(e.target.value)} onKeyDown={e => e.key === 'Enter' && guest.trim() && add()} placeholder="…o nombre de invitado" className={`${field} w-full`} />}
          <button disabled={!pick && !guest.trim()} onClick={add} className={`${btn} w-full`}>Inscribir (presente)</button>
        </div>}
        {fee && <div className="bg-white dark:bg-gray-800 rounded p-4 space-y-2 text-sm">
          <p className="font-semibold">Inscripciones · {formatMXN(t.entry_fee_cents)}</p>
          <p className="text-xs text-gray-500">{paid} pagadas · {t.players.filter(p => p.payment_status === 'waived').length} exentas · {owing.length} pendientes · cobrado {formatMXN(paid * t.entry_fee_cents)}</p>
          {owing.length > 0 && <button onClick={() => nav(`/tienda/caja?torneo=${t.id}`)} className={`${btn} w-full`}>Cobrar inscripciones ({owing.length})</button>}
        </div>}
        {t.status !== 'completed' && t.status !== 'cancelled' && <div className="bg-white dark:bg-gray-800 rounded p-4">
          <button onClick={() => setSettings(s => !s)} className="font-semibold text-sm w-full text-left">Ajustes {settings ? '▴' : '▾'}</button>
          {settings && <SettingsForm t={t} reload={reload} />}
        </div>}
      </div>
    </div>
  )
}

function SettingsForm({ t, reload }: { t: Detail; reload: () => Promise<Detail> }) {
  const toast = useToast()
  const running = t.status === 'in_progress'
  const [f, setF] = useState({ kind: t.kind, max: t.max_players ? String(t.max_players) : '', rounds: t.swiss_rounds ? String(t.swiss_rounds) : '', top: String(t.top_cut_size), minutes: String(t.round_minutes), late: String(t.late_reg_until_round) })
  const save = async () => {
    const body: Record<string, unknown> = { swiss_rounds: f.rounds ? Number(f.rounds) : null, round_minutes: Number(f.minutes), late_reg_until_round: Number(f.late), top_cut_size: Number(f.top) }
    if (!running) Object.assign(body, { kind: f.kind, max_players: f.max ? Number(f.max) : null })
    try { await api.patch(`/tournaments/${t.id}`, body); toast('Ajustes guardados'); reload() } catch (e) { toast(errorText(e), 'error') }
  }
  const inp = (k: keyof typeof f, label: string, dis = false) => <label className="text-xs text-gray-500">{label}<input type="number" disabled={dis} value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} className={`${field} block w-full mt-1`} /></label>
  return (
    <div className="grid grid-cols-2 gap-2 mt-3">
      <label className="text-xs text-gray-500 col-span-2">Formato<select disabled={running} value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })} className={`${field} block w-full mt-1`}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      {inp('max', 'Cupo', running)}{inp('rounds', `Rondas (sugeridas ${t.suggested_rounds})`)}{inp('top', 'Corte (2, 4, 8…)')}{inp('minutes', 'Minutos por ronda')}{inp('late', 'Inscripción hasta la ronda')}
      <button onClick={save} className={`${btn} col-span-2`}>Guardar</button>
    </div>
  )
}

function Rounds({ t, reload }: { t: Detail; reload: () => Promise<Detail> }) {
  const toast = useToast()
  const [view, setView] = useState(t.rounds.length)
  const [sel, setSel] = useState(0)
  const [swap, setSwap] = useState<number | null>(null)
  useEffect(() => setView(t.rounds.length), [t.rounds.length]) // eslint-disable-line react-hooks/set-state-in-effect
  const r = t.rounds[view - 1]
  const current = view === t.rounds.length && t.status === 'in_progress'
  const rows = useMemo(() => (r?.pairings ?? []).filter(p => p.p2_id), [r])
  const report = useCallback(async (p: Pairing, a: number, b: number, draw: boolean) => {
    try {
      if (p.reported) await api.post(`/tournaments/${t.id}/results/undo`, { p1_id: p.p1_id, p2_id: p.p2_id })
      await api.post(`/tournaments/${t.id}/results`, { p1_id: p.p1_id, p2_id: p.p2_id, p1_wins: a, p2_wins: b, draws: 0, draw })
      await reload()
    } catch (e) { toast(errorText(e), 'error') }
  }, [t.id, reload, toast])
  const undo = useCallback(async (p: Pairing) => { try { await api.post(`/tournaments/${t.id}/results/undo`, { p1_id: p.p1_id, p2_id: p.p2_id }); await reload() } catch (e) { toast(errorText(e), 'error') } }, [t.id, reload, toast])
  // Keyboard: ↑/↓ choose the table, q w e r d = 2-0 2-1 1-2 0-2 empate, Backspace = deshacer.
  useEffect(() => {
    if (!current) return
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('input, textarea, select')) return
      if (e.key === 'ArrowDown') { setSel(s => Math.min(rows.length - 1, s + 1)); e.preventDefault() }
      else if (e.key === 'ArrowUp') { setSel(s => Math.max(0, s - 1)); e.preventDefault() }
      const p = rows[sel]
      if (!p) return
      const hit = RESULTS.find(x => x[0] === e.key.toLowerCase())
      if (hit) { report(p, hit[2], hit[3], hit[4]).then(() => setSel(s => Math.min(rows.length - 1, s + 1))) }
      else if (e.key === 'Backspace' && p.reported) undo(p)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [current, rows, sel, report, undo])
  const doSwap = async (pid: number) => {
    if (swap === null || swap === -1) return setSwap(pid)
    if (swap === pid) return setSwap(null)
    try { const { data } = await api.post(`/tournaments/${t.id}/rounds/current/swap`, { player_a: swap, player_b: pid }); toast(data.rematch ? 'Cambiado (ojo: queda una revancha)' : 'Cambiado'); setSwap(null); reload() } catch (e) { toast(errorText(e), 'error') }
  }
  const unpair = async () => { try { await api.post(`/tournaments/${t.id}/rounds/current/undo`); toast('Emparejamiento deshecho'); reload() } catch (e) { toast(errorText(e), 'error') } }
  if (!r) return <p className="text-gray-500">Aún no hay rondas. Marca quién llegó y presiona «Iniciar».</p>
  const bye = r.pairings.find(p => !p.p2_id)
  const nameBtn = (pid: number, name: string, won: boolean) => current && swap !== null ? (
    <button onClick={() => doSwap(pid)} className={`text-left ${swap === pid ? 'text-amber-400 font-semibold' : 'hover:text-amber-400'}`}>{name}</button>
  ) : <span className={won ? 'font-semibold text-green-500' : ''}>{name}</span>
  return (
    <div className="grid lg:grid-cols-[1fr_18rem] gap-4 items-start">
      <div>
        <div className="flex flex-wrap items-center gap-2 mb-2">
          {t.rounds.map((x, i) => <button key={x.round} onClick={() => setView(i + 1)} className={`px-2.5 py-1 text-xs rounded border dark:border-gray-700 ${view === i + 1 ? 'bg-indigo-600 border-indigo-600 text-white' : ''}`}>R{x.round}{x.stage === 'top' ? '·E' : ''}</button>)}
          {current && <>
            <button onClick={() => setSwap(s => (s === null ? -1 : null))} className={`${btn2} ml-auto text-xs ${swap !== null ? 'border-amber-500 text-amber-500' : ''}`}>{swap === null ? 'Cambiar jugadores' : swap === -1 ? 'Toca el primer jugador…' : 'Toca el segundo jugador…'}</button>
            <button onClick={unpair} className={`${btn2} text-xs`}>Deshacer emparejamiento</button>
          </>}
        </div>
        <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
          <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3 w-14">Mesa</th><th className="p-3">Jugador 1</th><th className="p-3">Jugador 2</th><th className="p-3">Resultado</th></tr></thead>
            <tbody>{rows.map((p, i) => {
              const res = p.result
              return (
                <tr key={p.table} onClick={() => setSel(i)} className={`border-t dark:border-gray-700 ${current && sel === i ? 'bg-indigo-600/10 outline outline-1 outline-indigo-500' : ''}`}>
                  <td className="p-3 font-mono text-gray-500">{p.table}</td>
                  <td className="p-3">{nameBtn(p.p1_id, p.p1_name, !!res && !res.draw && res.p1_wins > res.p2_wins)}</td>
                  <td className="p-3">{nameBtn(p.p2_id!, p.p2_name, !!res && !res.draw && res.p2_wins > res.p1_wins)}</td>
                  <td className="p-3 whitespace-nowrap">
                    {res && <span className="font-mono mr-2">{res.draw ? 'Empate' : `${res.p1_wins}-${res.p2_wins}`}</span>}
                    {current && RESULTS.filter(x => !(r.stage === 'top' && x[4])).map(([k, label, a, b, draw]) => (
                      <button key={k} onClick={e => { e.stopPropagation(); report(p, a, b, draw) }} title={`Tecla ${k.toUpperCase()}`} className="text-xs border dark:border-gray-700 rounded px-1.5 py-0.5 mr-1 hover:border-indigo-500">{label}</button>
                    ))}
                    {current && p.reported && <button onClick={e => { e.stopPropagation(); undo(p) }} className="text-xs text-gray-500 hover:underline">↺</button>}
                  </td>
                </tr>
              )
            })}</tbody></table>
        </div>
        {bye && <p className="text-xs text-gray-500 mt-2">Bye: {current && swap !== null ? nameBtn(bye.p1_id, bye.p1_name, false) : bye.p1_name} (gana 2-0)</p>}
        {current && <p className="text-xs text-gray-500 mt-2">Teclado: ↑ ↓ eligen la mesa · Q 2-0 · W 2-1 · E 1-2 · R 0-2 · D empate · Retroceso deshace.</p>}
      </div>
      {current && <TimerBox t={t} reload={reload} />}
    </div>
  )
}

function TimerBox({ t, reload }: { t: Detail; reload: () => Promise<Detail> }) {
  const toast = useToast()
  const [base, setBase] = useState(() => ({ timer: t.timer, at: Date.now() }))
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => setBase({ timer: t.timer, at: Date.now() }), [t.timer]) // eslint-disable-line react-hooks/set-state-in-effect
  useEffect(() => { const i = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(i) }, [])
  const left = base.timer.state === 'paused' ? base.timer.remaining_seconds : base.timer.remaining_seconds - Math.max(0, Math.floor((now - base.at) / 1000))
  const set = async (action: string, minutes?: number) => {
    try { const { data } = await api.post(`/tournaments/${t.id}/timer`, { action, minutes }); setBase({ timer: data, at: Date.now() }); reload() } catch (e) { toast(errorText(e), 'error') }
  }
  const over = left < 0
  return (
    <div className={`rounded p-4 text-center ${over ? 'bg-red-500/15 border border-red-500' : 'bg-white dark:bg-gray-800'}`}>
      <p className="text-xs text-gray-500 uppercase">Tiempo de ronda</p>
      <p className={`font-mono text-5xl font-bold my-2 ${over ? 'text-red-500' : ''}`}>{mmss(left)}</p>
      <p className="text-xs text-gray-500 mb-3">{base.timer.state === 'paused' ? 'En pausa' : over ? 'Tiempo extra: terminen el turno' : 'Corriendo'}</p>
      <div className="flex flex-wrap justify-center gap-2">
        {base.timer.state === 'paused' ? <button onClick={() => set('resume')} className={btn}>Reanudar</button> : <button onClick={() => set('pause')} className={btn2}>Pausar</button>}
        <button onClick={() => set('add', 5)} className={btn2}>+5 min</button>
        <button onClick={() => set('reset')} className={btn2}>Reiniciar</button>
      </div>
    </div>
  )
}

function Standings({ t }: { t: Detail }) {
  const places = new Map(t.players.map(p => [p.id, p.final_place]))
  const rows = [...t.standings].sort((a, b) => (places.get(a.id) ?? a.rank) - (places.get(b.id) ?? b.rank))
  return (
    <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
      <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">#</th><th className="p-3">Jugador</th><th className="p-3">Puntos</th><th className="p-3">Récord</th><th className="p-3">OMW%</th><th className="p-3">GW%</th><th className="p-3">OGW%</th></tr></thead>
        <tbody>{rows.map(s => (
          <tr key={s.id} className="border-t dark:border-gray-700">
            <td className="p-3 font-mono">{places.get(s.id) ?? s.rank}</td><td className="p-3">{s.name}</td><td className="p-3 font-semibold">{s.points}</td>
            <td className="p-3 font-mono">{s.record}</td><td className="p-3">{s.omw.toFixed(1)}</td><td className="p-3">{s.gw.toFixed(1)}</td><td className="p-3">{s.ogw.toFixed(1)}</td>
          </tr>))}
          {rows.length === 0 && <tr><td colSpan={7} className="p-6 text-center text-gray-500">Las posiciones aparecen después de la primera ronda.</td></tr>}
        </tbody></table>
      {t.status === 'completed' && <p className="text-xs text-gray-500 p-3">Premios y puntos de asistencia: tarea 6 (todavía se entregan a mano en Caja o Clientes).</p>}
    </div>
  )
}

interface PrizeRow { place: number; player_id: number | null; name: string | null; customer_id: number | null; customer_name: string | null; credit_cents: number; product_text: string | null; needs_customer: boolean }
interface RuleDraft { place_from: string; place_to: string; basis: 'fixed' | 'pct_of_fees'; amount: string; product_text: string }
interface PrizeData { rules: { place_from: number; place_to: number; basis: 'fixed' | 'pct_of_fees'; credit_cents: number; pct_bp: number | null; product_text: string | null }[]
  pool_cents: number; preview: PrizeRow[]; total_credit_cents: number; paid_at: string | null; paid: { place: number; player_id: number; credit_cents: number; product_text: string | null; credited: boolean }[] }

/** E3 R8: prize plan (fixed credit or a share of the collected fees, plus products), preview and one-time payout. */
function Prizes({ t, reload }: { t: Detail; reload: () => Promise<Detail> }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [d, setD] = useState<PrizeData | null>(null)
  const [draft, setDraft] = useState<RuleDraft[]>([])
  const [skip, setSkip] = useState<Set<number>>(new Set())
  const [linking, setLinking] = useState<number | null>(null)
  const toDraft = (x: PrizeData) => x.rules.map(r => ({ place_from: String(r.place_from), place_to: r.place_to !== r.place_from ? String(r.place_to) : '', basis: r.basis,
    amount: r.basis === 'fixed' ? (r.credit_cents ? String(r.credit_cents / 100) : '') : String((r.pct_bp ?? 0) / 100), product_text: r.product_text ?? '' }))
  const load = useCallback(() => api.get<PrizeData>(`/tournaments/${t.id}/prizes`).then(r => { setD(r.data); setDraft(toDraft(r.data)) }), [t.id])
  useEffect(() => { load() }, [load])
  if (!d) return <p className="text-sm text-gray-500">Cargando…</p>
  const paid = !!d.paid_at
  const names = Object.fromEntries(t.players.map(p => [p.id, p.name]))
  const set = (i: number, patch: Partial<RuleDraft>) => setDraft(ds => ds.map((x, j) => (j === i ? { ...x, ...patch } : x)))
  const save = async () => {
    try {
      const rules = draft.filter(r => r.place_from).map(r => ({ place_from: Number(r.place_from), place_to: r.place_to ? Number(r.place_to) : null, basis: r.basis,
        credit_cents: r.basis === 'fixed' ? (parseMXN(r.amount) ?? 0) : 0, pct_bp: r.basis === 'pct_of_fees' ? Math.round(Number(r.amount) * 100) : null, product_text: r.product_text || null }))
      const { data } = await api.put<PrizeData>(`/tournaments/${t.id}/prizes/rules`, { rules }); setD(data); setDraft(toDraft(data)); toast('Plan de premios guardado')
    } catch (e) { toast(errorText(e), 'error') }
  }
  const pay = async () => {
    if (!(await confirm({ message: `¿Pagar ${formatMXN(d.total_credit_cents)} de crédito en premios? Solo se puede hacer una vez.`, confirmText: 'Pagar premios' }))) return
    try { const { data } = await api.post(`/tournaments/${t.id}/prizes/pay`, { skip_player_ids: [...skip] }); toast(`Premios pagados: ${formatMXN(data.credited_cents)} en crédito`); load(); reload() } catch (e) { toast(errorText(e), 'error') }
  }
  const link = async (pid: number, c: CustomerHit | null) => {
    if (!c) return
    try { await api.post(`/tournaments/${t.id}/players/${pid}/link`, { customer_id: c.id }); setLinking(null); toast(`Ligado a ${c.name}`); load(); reload() } catch (e) { toast(errorText(e), 'error') }
  }
  const blocked = d.preview.filter(r => r.needs_customer && !skip.has(r.player_id!))
  return (
    <div className="grid lg:grid-cols-2 gap-4 items-start">
      <section className="bg-white dark:bg-gray-800 rounded p-4 space-y-2 text-sm">
        <p className="font-semibold">Plan de premios</p>
        <p className="text-xs text-gray-500">Inscripciones cobradas: {formatMXN(d.pool_cents)}. Un premio puede ser crédito fijo o un % de lo cobrado por lugar (ej. 35 % al 1.º), y/o un producto.</p>
        {draft.map((r, i) => (
          <div key={i} className="flex flex-wrap items-center gap-1">
            <input disabled={paid} value={r.place_from} onChange={e => set(i, { place_from: e.target.value })} placeholder="Lugar" inputMode="numeric" className={`${field} w-14`} />
            <span className="text-gray-500">a</span><input disabled={paid} value={r.place_to} onChange={e => set(i, { place_to: e.target.value })} placeholder="—" inputMode="numeric" className={`${field} w-14`} />
            <select disabled={paid} value={r.basis} onChange={e => set(i, { basis: e.target.value as RuleDraft['basis'] })} className={field}><option value="fixed">$ crédito</option><option value="pct_of_fees">% inscripciones</option></select>
            <input disabled={paid} value={r.amount} onChange={e => set(i, { amount: e.target.value })} placeholder={r.basis === 'fixed' ? '$' : '%'} inputMode="decimal" className={`${field} w-20`} />
            <input disabled={paid} value={r.product_text} onChange={e => set(i, { product_text: e.target.value })} placeholder="Producto (opcional)" className={`${field} flex-1 min-w-32`} />
            {!paid && <button onClick={() => setDraft(ds => ds.filter((_, j) => j !== i))} className="text-xs text-red-500">✕</button>}
          </div>))}
        {!paid && <div className="flex gap-2"><button onClick={() => setDraft(ds => [...ds, { place_from: String((Math.max(0, ...ds.map(x => Number(x.place_to || x.place_from) || 0))) + 1), place_to: '', basis: 'fixed', amount: '', product_text: '' }])} className={btn2}>+ Lugar</button>
          <button onClick={save} className={btn}>Guardar plan</button></div>}
      </section>
      <section className="bg-white dark:bg-gray-800 rounded p-4 space-y-2 text-sm">
        <p className="font-semibold">{paid ? 'Premios pagados' : 'Vista previa'}</p>
        {paid ? (
          <ul className="space-y-1">{d.paid.map(x => <li key={x.place}>{x.place}.º {names[x.player_id]} · {x.credit_cents ? formatMXN(x.credit_cents) : ''}{x.product_text ? ` · ${x.product_text}` : ''}{x.credit_cents && !x.credited ? <span className="text-xs text-amber-500"> sin crédito (invitado)</span> : null}</li>)}</ul>
        ) : d.preview.length === 0 ? <p className="text-xs text-gray-500">Guarda un plan para ver los premios.</p> : (<>
          <table className="w-full text-sm"><tbody>{d.preview.map(r => (
            <tr key={r.place} className="border-t dark:border-gray-700 align-top">
              <td className="py-1.5 pr-2">{r.place}.º</td>
              <td className="py-1.5">{r.name ?? <span className="text-gray-500">{t.status === 'completed' ? 'nadie' : 'al cerrar el torneo'}</span>}
                {r.customer_name && <span className="text-xs text-gray-500"> · {r.customer_name}</span>}
                {r.needs_customer && (linking === r.player_id
                  ? <div className="mt-1"><CustomerPicker value={null} onChange={c => link(r.player_id!, c)} compact /></div>
                  : <div className="text-xs mt-0.5"><span className="text-amber-500">invitado</span> <button onClick={() => setLinking(r.player_id)} className="text-indigo-500 hover:underline">ligar a cliente</button>
                    <label className="ml-2 text-gray-500"><input type="checkbox" checked={skip.has(r.player_id!)} onChange={() => setSkip(s => { const n = new Set(s); if (n.has(r.player_id!)) n.delete(r.player_id!); else n.add(r.player_id!); return n })} /> sin crédito</label></div>)}
              </td>
              <td className="py-1.5 text-right whitespace-nowrap">{r.credit_cents ? formatMXN(r.credit_cents) : ''}{r.product_text ? <div className="text-xs text-gray-500">{r.product_text}</div> : null}</td>
            </tr>))}</tbody></table>
          {(() => { const tot = d.preview.reduce((a, r) => a + r.credit_cents, 0); return <p className="text-xs text-gray-500">Total en crédito: {formatMXN(tot)}{d.pool_cents ? ` (${Math.round(tot * 100 / d.pool_cents)} % de lo cobrado)` : ''}</p> })()}
          {t.status === 'completed'
            ? <button disabled={blocked.length > 0} onClick={pay} title={blocked.length ? 'Liga o marca «sin crédito» a los invitados' : ''} className={`${btn} w-full`}>Pagar premios</button>
            : <p className="text-xs text-gray-500">Los premios se pagan al cerrar el torneo. Al cerrarlo, los clientes que jugaron reciben sus puntos de asistencia.</p>}
        </>)}
      </section>
    </div>
  )
}
