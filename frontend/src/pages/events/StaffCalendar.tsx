// Staff events calendar (E9 task 5): /tienda/eventos. Week and month views of every
// event (public, unlisted, private, cancelled), click to create, drag to move,
// side editor, series dialog, conflict flags. Times are shown in store time.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { api } from '../../services/api'
import { useToast } from '../../components/Toast'
import { useGames } from '../../services/games'
import { gameStyle } from '../../components/shop/data'
import { CustomerPicker, type CustomerHit } from '../../components/CustomerPicker'

export interface StaffEvent {
  id: number; series_id: number | null; title: string; kind: string; game_id: string | null; format: string | null
  starts_at: string; ends_at: string; status: string; capacity: number | null; entry_fee_cents: number
  space_id: number | null; space_name: string | null; summary: string | null; description_md: string | null
  prizes_text: string | null; signup_mode: string; visibility: string; source: string; signed_up: number | null
  conflicts: string[]; edited_by_hand: boolean; tournament_id: number | null
  external_id?: string | null; locked_fields?: string[]
}
interface Space { id: number; name: string; capacity: number | null; parent_id: number | null; active: boolean }
interface Meta { open_hours: ([number, number] | null)[] | null; open_hours_raw: string; spaces: Space[] }
interface Series {
  id: number; active: boolean; weekday: number; start_time: string; rule: string; interval?: number; nth?: number | null
  duration_minutes?: number; title: string; kind: string; game_id: string | null; format: string | null; capacity: number | null
  entry_fee_cents: number; space_id: number | null; summary: string | null; signup_mode: string
}

const TZ = 'America/Mexico_City'
const KIND: Record<string, { label: string; icon: string }> = {
  tournament: { label: 'Torneo', icon: '🏆' }, casual: { label: 'Casual', icon: '🎲' }, release: { label: 'Lanzamiento', icon: '📦' },
  league: { label: 'Liga', icon: '📅' }, ludoteca: { label: 'Ludoteca', icon: '♟️' }, private: { label: 'Privado', icon: '🎂' }, other: { label: 'Evento', icon: '✨' },
}
const VIS: Record<string, string> = { public: 'Público', unlisted: 'Solo con enlace', private: 'Privado' }
const SIGNUP: Record<string, string> = { none: 'Sin inscripción', list: 'Lista de asistentes', tournament: 'Torneo (pareos)' }
const WEEKDAYS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
const HOUR_PX = 44
const errorText = (e: unknown) => (axios.isAxiosError(e) && typeof e.response?.data?.detail === 'string' ? e.response.data.detail : 'Algo salió mal')

// ---- store-time helpers (events come as naive UTC ISO strings) -------------------------------
const utc = (iso: string) => new Date(iso.endsWith('Z') ? iso : `${iso}Z`)
const parts = (dt: Date) => {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .formatToParts(dt).map(x => [x.type, x.value]))
  return { day: `${p.year}-${p.month}-${p.day}`, hm: `${p.hour}:${p.minute}`, minutes: Number(p.hour) * 60 + Number(p.minute) }
}
const localDay = (iso: string) => parts(utc(iso)).day
const localHm = (iso: string) => parts(utc(iso)).hm
const localMinutes = (iso: string) => parts(utc(iso)).minutes
/** Store-local `YYYY-MM-DD` + `HH:MM` -> UTC ISO string. */
function toUtc(day: string, hm: string): string {
  const [y, m, d] = day.split('-').map(Number), [h, mi] = hm.split(':').map(Number)
  const guess = Date.UTC(y, m - 1, d, h, mi)
  const p = parts(new Date(guess))
  const [py, pm, pd] = p.day.split('-').map(Number)
  const shown = Date.UTC(py, pm - 1, pd, Math.floor(p.minutes / 60), p.minutes % 60)
  return new Date(guess + (guess - shown)).toISOString()
}
const addDays = (day: string, n: number) => { const [y, m, d] = day.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10) }
const weekday = (day: string) => { const [y, m, d] = day.split('-').map(Number); return (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7 }
const mondayOf = (day: string) => addDays(day, -weekday(day))
const hm = (min: number) => `${String(Math.floor(min / 60) % 24).padStart(2, '0')}:${String(min % 60).padStart(2, '0')}`
const todayLocal = () => parts(new Date()).day
const dayTitle = (day: string, o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('es-MX', { timeZone: 'UTC', ...o }).format(new Date(`${day}T12:00:00Z`))

type Draft = Partial<StaffEvent> & { day: string; start: string; end: string; fee: string; pokemon_id?: string }
const draftOf = (e: StaffEvent): Draft => ({ ...e, day: localDay(e.starts_at), start: localHm(e.starts_at), end: localHm(e.ends_at), fee: String(e.entry_fee_cents / 100) })
const blank = (day: string, start: string): Draft => ({
  title: '', kind: 'tournament', game_id: null, format: null, space_id: null, capacity: null, signup_mode: 'tournament', visibility: 'public',
  summary: '', description_md: '', prizes_text: '', day, start, end: hm(Math.min(24 * 60 - 1, Number(start.slice(0, 2)) * 60 + Number(start.slice(3)) + 240)), fee: '0',
})
function payload(d: Draft) {
  let endDay = d.day
  if (d.end <= d.start) endDay = addDays(d.day, 1)   // ends after midnight
  return {
    title: d.title?.trim(), kind: d.kind, game_id: d.game_id || null, format: d.format || null, space_id: d.space_id || null,
    capacity: d.capacity || null, entry_fee_cents: Math.round(Number(d.fee || 0) * 100), signup_mode: d.signup_mode, visibility: d.visibility,
    summary: d.summary || null, description_md: d.description_md || null, prizes_text: d.prizes_text || null,
    starts_at: toUtc(d.day, d.start), ends_at: toUtc(endDay, d.end),
    ...(d.pokemon_id && !d.id ? { pokemon_id: d.pokemon_id } : {}),
  }
}

/** Lay overlapping events of one day side by side. */
function columns(evs: StaffEvent[]) {
  const sorted = [...evs].sort((a, b) => a.starts_at.localeCompare(b.starts_at))
  const out = new Map<number, { col: number; cols: number }>()
  let cluster: StaffEvent[] = [], ends: string[] = [], clusterEnd = ''
  const flush = () => { cluster.forEach(e => { out.get(e.id)!.cols = ends.length }); cluster = []; ends = [] }
  for (const e of sorted) {
    if (cluster.length && e.starts_at >= clusterEnd) flush()
    let col = ends.findIndex(x => x <= e.starts_at)
    if (col === -1) { col = ends.length; ends.push(e.ends_at) } else ends[col] = e.ends_at
    out.set(e.id, { col, cols: 1 }); cluster.push(e)
    clusterEnd = clusterEnd > e.ends_at && cluster.length > 1 ? clusterEnd : e.ends_at
  }
  flush()
  return out
}

export default function StaffCalendar() {
  const toast = useToast()
  const games = useGames()
  const [view, setView] = useState<'week' | 'month'>('week')
  const [anchor, setAnchor] = useState(todayLocal())
  const [events, setEvents] = useState<StaffEvent[]>([])
  const [meta, setMeta] = useState<Meta | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [ask, setAsk] = useState<{ ev: StaffEvent; body: ReturnType<typeof payload> | Record<string, unknown> } | null>(null)
  const [seriesOpen, setSeriesOpen] = useState(false)
  const [pkmOpen, setPkmOpen] = useState(false)
  const [showCancelled, setShowCancelled] = useState(true)
  const [grab, setGrab] = useState(0)

  const range = useMemo(() => {
    if (view === 'week') { const s = mondayOf(anchor); return { start: s, end: addDays(s, 6) } }
    const first = `${anchor.slice(0, 7)}-01`
    const s = mondayOf(first)
    const lastDay = addDays(`${addDays(first, 32).slice(0, 7)}-01`, -1)
    return { start: s, end: addDays(mondayOf(lastDay), 6) }
  }, [view, anchor])

  const load = useCallback(() => {
    api.get<StaffEvent[]>('/events', { params: range }).then(r => setEvents(r.data)).catch(() => toast('No se pudieron cargar los eventos', 'error'))
  }, [range, toast])
  useEffect(() => { load() }, [load])
  useEffect(() => { api.get<Meta>('/events/calendar-meta').then(r => setMeta(r.data)).catch(() => {}) }, [])

  const visible = events.filter(e => showCancelled || e.status !== 'cancelled')
  const byDay = useMemo(() => {
    const m = new Map<string, StaffEvent[]>()
    visible.forEach(e => { const k = localDay(e.starts_at); m.set(k, [...(m.get(k) ?? []), e]) })
    return m
  }, [visible])
  const conflictCount = events.filter(e => e.status !== 'cancelled' && e.conflicts.length).length

  const save = async (ev: StaffEvent | null, body: Record<string, unknown>, mode: 'one' | 'following' = 'one') => {
    try {
      if (!ev) await api.post('/events', body)
      else if (mode === 'following') { const { data } = await api.post(`/events/${ev.id}/following`, body); toast(`Se cambiaron ${data.moved_events} eventos de la serie`) }
      else await api.patch(`/events/${ev.id}`, body)
      setDraft(null); setAsk(null); load()
    } catch (err) { toast(errorText(err), 'error') }
  }
  /** Series instances ask "solo este / este y los siguientes" first. */
  const submit = (ev: StaffEvent | null, body: Record<string, unknown>) => (ev?.series_id ? setAsk({ ev, body }) : save(ev, body))

  const move = (id: number, day: string, startMin: number | null) => {
    const ev = events.find(e => e.id === id)
    if (!ev) return
    const len = utc(ev.ends_at).getTime() - utc(ev.starts_at).getTime()
    const start = toUtc(day, startMin === null ? localHm(ev.starts_at) : hm(startMin))
    if (start === utc(ev.starts_at).toISOString()) return
    submit(ev, { starts_at: start, ends_at: new Date(utc(start).getTime() + len).toISOString() })
  }

  const hours = meta?.open_hours ?? null
  const openMins = hours?.filter(Boolean) as [number, number][] | undefined
  const dayStart = Math.max(0, Math.min(10 * 60, ...(openMins?.map(h => h[0]) ?? [10 * 60])) - 60)
  const dayEnd = Math.min(24 * 60, Math.max(23 * 60, ...(openMins?.map(h => h[1]) ?? [23 * 60])))

  const shift = (n: number) => setAnchor(a => view === 'week' ? addDays(a, 7 * n) : `${new Date(Date.UTC(Number(a.slice(0, 4)), Number(a.slice(5, 7)) - 1 + n, 1)).toISOString().slice(0, 7)}-01`)
  const title = view === 'week'
    ? `${dayTitle(range.start, { day: 'numeric', month: 'short' })} – ${dayTitle(range.end, { day: 'numeric', month: 'short', year: 'numeric' })}`
    : dayTitle(`${anchor.slice(0, 7)}-15`, { month: 'long', year: 'numeric' })
  const btn = 'px-3 py-1.5 text-sm border border-s7-line hover:border-s7-violet'
  const on = 'bg-s7-violet border-s7-violet text-white'

  return (
    <div className="p-6">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-1">// calendario</p>
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-4">Eventos</h1>
        <button onClick={() => shift(-1)} className={btn} aria-label="Anterior">←</button>
        <button onClick={() => setAnchor(todayLocal())} className={btn}>Hoy</button>
        <button onClick={() => shift(1)} className={btn} aria-label="Siguiente">→</button>
        <h2 className="font-semibold capitalize w-56">{title}</h2>
        <div className="flex gap-1">
          <button onClick={() => setView('week')} className={`${btn} ${view === 'week' ? on : ''}`}>Semana</button>
          <button onClick={() => setView('month')} className={`${btn} ${view === 'month' ? on : ''}`}>Mes</button>
        </div>
        <label className="text-xs text-gray-400 flex items-center gap-1"><input type="checkbox" checked={showCancelled} onChange={e => setShowCancelled(e.target.checked)} /> Mostrar cancelados</label>
        <div className="flex-1" />
        {conflictCount > 0 && <span className="text-xs px-2 py-1 bg-amber-500/15 text-amber-400 border border-amber-500/40">⚠ {conflictCount} con conflicto</span>}
        <button onClick={() => setSeriesOpen(true)} className={btn}>Series semanales</button>
        <button onClick={() => setPkmOpen(true)} className={btn}>Play! Pokémon</button>
        <button onClick={() => setDraft(blank(view === 'week' && anchor < range.start ? range.start : anchor, '18:00'))} className={`${btn} ${on}`}>+ Nuevo evento</button>
      </div>
      {meta && !meta.open_hours && (
        <p className="text-xs text-gray-500 mb-3">Sin horario de la tienda: no se marcan eventos fuera de horario. Configúralo en <Link to="/tienda/configuracion" className="text-indigo-400 hover:underline">Configuración → Tienda → Horario para el calendario de eventos</Link>.</p>
      )}

      <div className="flex gap-4 items-start">
        <div className="flex-1 min-w-0">
          {view === 'week' ? (
            <WeekGrid start={range.start} byDay={byDay} dayStart={dayStart} dayEnd={dayEnd} hours={hours}
              onSlot={(day, min) => setDraft(blank(day, hm(min)))} onOpen={e => setDraft(draftOf(e))}
              onDrop={(id, day, min) => move(id, day, min)} grab={grab} setGrab={setGrab} selected={draft?.id} />
          ) : (
            <MonthGrid month={anchor.slice(0, 7)} start={range.start} end={range.end} byDay={byDay}
              onDay={day => setDraft(blank(day, '18:00'))} onOpen={e => setDraft(draftOf(e))} onDrop={(id, day) => move(id, day, null)} selected={draft?.id} />
          )}
          <Legend />
        </div>
        {draft && <Editor draft={draft} setDraft={setDraft} spaces={meta?.spaces ?? []} games={games}
          original={draft.id ? events.find(e => e.id === draft.id) ?? null : null}
          onSave={(ev, body) => submit(ev, body)} onStatus={(ev, status) => save(ev, { status })} onClose={() => setDraft(null)} onChanged={load} />}
      </div>

      {ask && (
        <Modal onClose={() => setAsk(null)} title="Este evento es parte de una serie">
          <p className="text-sm text-gray-300 mb-4">¿Aplicar el cambio solo a «{ask.ev.title}» del {dayTitle(localDay(ask.ev.starts_at), { weekday: 'long', day: 'numeric', month: 'long' })}, o también a todos los siguientes?</p>
          <div className="flex flex-wrap gap-2 justify-end">
            <button onClick={() => setAsk(null)} className={btn}>Cancelar</button>
            <button onClick={() => save(ask.ev, ask.body, 'one')} className={btn}>Solo este</button>
            <button onClick={() => save(ask.ev, ask.body, 'following')} className={`${btn} ${on}`}>Este y los siguientes</button>
          </div>
        </Modal>
      )}
      {pkmOpen && <PokemonDialog onClose={() => setPkmOpen(false)} onDraft={d => { setPkmOpen(false); setDraft(d) }} />}
      {seriesOpen && <SeriesDialog onClose={() => setSeriesOpen(false)} onChanged={load} spaces={meta?.spaces ?? []} games={games} />}
    </div>
  )
}

function Chip({ e, compact, fill, selected, onOpen, onDragStart }: { e: StaffEvent; compact?: boolean; fill?: boolean; selected?: boolean; onOpen: () => void; onDragStart: (ev: React.DragEvent) => void }) {
  const accent = gameStyle(e.game_id).accent
  const cancelled = e.status === 'cancelled'
  const warn = !cancelled && e.conflicts.length > 0
  return (
    <div draggable={!cancelled && e.source === 'local'} onDragStart={onDragStart} onClick={ev => { ev.stopPropagation(); onOpen() }}
      title={[e.title, `${localHm(e.starts_at)}–${localHm(e.ends_at)}`, e.space_name, ...e.conflicts].filter(Boolean).join('\n')}
      className={`${fill ? 'h-full' : 'truncate'} overflow-hidden cursor-pointer text-[11px] leading-tight px-1.5 py-0.5 bg-s7-panel hover:bg-s7-line/60 ${selected ? 'ring-1 ring-white' : ''} ${cancelled ? 'opacity-40 line-through' : ''} ${warn ? 'outline outline-1 outline-amber-400' : ''}`}
      style={{ borderLeft: `3px solid ${accent}` }}>
      <span className="mr-0.5">{KIND[e.kind]?.icon ?? '✨'}</span>
      {warn && <span className="text-amber-400 mr-0.5">⚠</span>}
      {e.visibility !== 'public' && <span className="mr-0.5" title={VIS[e.visibility]}>🔒</span>}
      <span className="text-gray-400">{localHm(e.starts_at)}</span> <span className="text-white">{e.title}</span>
      {!compact && <div className="text-gray-500 truncate">{e.space_name ?? 'Sin espacio'}{e.capacity ? ` · ${e.signed_up ?? 0}/${e.capacity}` : ''}</div>}
    </div>
  )
}

function WeekGrid({ start, byDay, dayStart, dayEnd, hours, onSlot, onOpen, onDrop, grab, setGrab, selected }: {
  start: string; byDay: Map<string, StaffEvent[]>; dayStart: number; dayEnd: number; hours: ([number, number] | null)[] | null
  onSlot: (day: string, min: number) => void; onOpen: (e: StaffEvent) => void; onDrop: (id: number, day: string, min: number) => void
  grab: number; setGrab: (n: number) => void; selected?: number
}) {
  const days = Array.from({ length: 7 }, (_, i) => addDays(start, i))
  const height = ((dayEnd - dayStart) / 60) * HOUR_PX
  const today = todayLocal()
  const yToMin = (el: HTMLElement, clientY: number, snap: number) =>
    Math.max(dayStart, Math.min(dayEnd - snap, dayStart + Math.round(((clientY - el.getBoundingClientRect().top) / HOUR_PX) * 60 / snap) * snap))
  return (
    <div className="border border-s7-line overflow-x-auto">
      <div className="grid min-w-[760px]" style={{ gridTemplateColumns: '48px repeat(7, 1fr)' }}>
        <div />
        {days.map(d => (
          <div key={d} className={`text-center text-xs py-2 border-l border-s7-line ${d === today ? 'text-s7-cyan' : 'text-gray-400'}`}>
            <span className="uppercase font-s7-mono">{dayTitle(d, { weekday: 'short' })}</span> <span className="text-white font-semibold">{Number(d.slice(8))}</span>
          </div>
        ))}
        <div className="relative" style={{ height }}>
          {Array.from({ length: Math.ceil((dayEnd - dayStart) / 60) }, (_, i) => (
            <div key={i} className="absolute right-1 text-[10px] text-gray-500 -translate-y-1/2" style={{ top: i * HOUR_PX }}>{hm(dayStart + i * 60)}</div>
          ))}
        </div>
        {days.map(d => {
          const evs = byDay.get(d) ?? []
          const cols = columns(evs)
          const open = hours?.[weekday(d)]
          return (
            <div key={d} className="relative border-l border-t border-s7-line cursor-copy" style={{ height }}
              onClick={ev => onSlot(d, yToMin(ev.currentTarget, ev.clientY, 30))}
              onDragOver={ev => ev.preventDefault()}
              onDrop={ev => { ev.preventDefault(); onDrop(Number(ev.dataTransfer.getData('text/plain')), d, yToMin(ev.currentTarget, ev.clientY - grab, 15)) }}>
              {hours && (open
                ? <>
                    <div className="absolute inset-x-0 top-0 bg-black/40 pointer-events-none" style={{ height: Math.max(0, (open[0] - dayStart) / 60 * HOUR_PX) }} />
                    <div className="absolute inset-x-0 bottom-0 bg-black/40 pointer-events-none" style={{ top: Math.min(height, (open[1] - dayStart) / 60 * HOUR_PX) }} />
                  </>
                : <div className="absolute inset-0 bg-black/40 pointer-events-none flex items-start justify-center pt-2 text-[10px] text-gray-500">cerrado</div>)}
              {Array.from({ length: Math.ceil((dayEnd - dayStart) / 60) }, (_, i) => (
                <div key={i} className="absolute inset-x-0 border-t border-s7-line/40 pointer-events-none" style={{ top: i * HOUR_PX }} />
              ))}
              {evs.map(e => {
                const top = (Math.max(dayStart, localMinutes(e.starts_at)) - dayStart) / 60 * HOUR_PX
                const endMin = localDay(e.ends_at) === d ? localMinutes(e.ends_at) : dayEnd
                const h = Math.max(18, (Math.min(dayEnd, endMin) - Math.max(dayStart, localMinutes(e.starts_at))) / 60 * HOUR_PX - 2)
                const c = cols.get(e.id) ?? { col: 0, cols: 1 }
                return (
                  <div key={e.id} className="absolute p-px" style={{ top, height: h, left: `${(c.col / c.cols) * 100}%`, width: `${100 / c.cols}%` }}>
                    <Chip e={e} fill selected={selected === e.id} compact={h < 34} onOpen={() => onOpen(e)}
                      onDragStart={ev => { ev.dataTransfer.setData('text/plain', String(e.id)); setGrab(ev.clientY - ev.currentTarget.getBoundingClientRect().top) }} />
                  </div>
                )
              })}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function MonthGrid({ month, start, end, byDay, onDay, onOpen, onDrop, selected }: {
  month: string; start: string; end: string; byDay: Map<string, StaffEvent[]>; onDay: (d: string) => void
  onOpen: (e: StaffEvent) => void; onDrop: (id: number, day: string) => void; selected?: number
}) {
  const days: string[] = []
  for (let d = start; d <= end; d = addDays(d, 1)) days.push(d)
  const today = todayLocal()
  return (
    <div className="grid grid-cols-7 border-l border-t border-s7-line">
      {WEEKDAYS.map(w => <div key={w} className="text-center text-xs font-s7-mono uppercase text-gray-500 py-1 border-r border-b border-s7-line">{w.slice(0, 3)}</div>)}
      {days.map(d => {
        const evs = [...(byDay.get(d) ?? [])].sort((a, b) => a.starts_at.localeCompare(b.starts_at))
        return (
          <div key={d} onClick={() => onDay(d)} onDragOver={ev => ev.preventDefault()}
            onDrop={ev => { ev.preventDefault(); onDrop(Number(ev.dataTransfer.getData('text/plain')), d) }}
            className={`min-h-28 p-1 border-r border-b border-s7-line cursor-copy space-y-0.5 ${d.slice(0, 7) === month ? '' : 'opacity-40'}`}>
            <div className={`text-xs ${d === today ? 'text-s7-cyan font-bold' : 'text-gray-400'}`}>{Number(d.slice(8))}</div>
            {evs.map(e => (
              <Chip key={e.id} e={e} compact selected={selected === e.id} onOpen={() => onOpen(e)}
                onDragStart={ev => ev.dataTransfer.setData('text/plain', String(e.id))} />
            ))}
          </div>
        )
      })}
    </div>
  )
}

function Legend() {
  return (
    <p className="text-[11px] text-gray-500 mt-2 flex flex-wrap gap-x-4 gap-y-1">
      {Object.values(KIND).map(k => <span key={k.label}>{k.icon} {k.label}</span>)}
      <span>🔒 no público</span><span className="text-amber-400">⚠ conflicto</span>
      <span>Clic en un hueco para crear · arrastra para mover</span>
    </p>
  )
}

const field = 'w-full bg-gray-900 border border-s7-line px-2 py-1.5 text-sm mt-1'
const label = 'block text-xs text-gray-400'

function Editor({ draft, setDraft, original, spaces, games, onSave, onStatus, onClose, onChanged }: {
  draft: Draft; setDraft: (d: Draft | null) => void; original: StaffEvent | null; spaces: Space[]
  games: { id: string; label: string }[]; onSave: (ev: StaffEvent | null, body: Record<string, unknown>) => void
  onStatus: (ev: StaffEvent, status: string) => void; onClose: () => void; onChanged: () => void
}) {
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft({ ...draft, [k]: v })
  const imported = original && original.source !== 'local'
  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!draft.title?.trim()) return
    const body: Record<string, unknown> = payload(draft)
    for (const k of original?.locked_fields ?? []) delete body[k]     // imported fields stay as the source says
    onSave(original, body)
  }
  const setStatus = (status: string) => original && onStatus(original, status)
  return (
    <form onSubmit={submit} className="w-80 shrink-0 bg-s7-panel border border-s7-line p-4 space-y-3 sticky top-4 max-h-[calc(100vh-2rem)] overflow-y-auto">
      <div className="flex items-start justify-between">
        <h3 className="font-semibold">{original ? 'Editar evento' : 'Nuevo evento'}</h3>
        <button type="button" onClick={onClose} className="text-gray-400 hover:text-white" aria-label="Cerrar">✕</button>
      </div>
      {original && (
        <div className="text-xs space-y-1">
          {original.status === 'cancelled' && <p className="text-red-400">Cancelado</p>}
          {original.series_id && <p className="text-gray-400">🔁 Parte de una serie{original.edited_by_hand ? ' (editado a mano)' : ''}</p>}
          {original.source === 'pokemon' && <p className="text-gray-400"><span className="px-1.5 py-0.5 rounded bg-yellow-500/20 text-yellow-300">Oficial Play! Pokémon</span> · torneo {original.external_id}</p>}
          {imported && original.source !== 'pokemon' && <p className="text-gray-400"><span className="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300">de {original.source === 'wizards' ? 'Wizards' : original.source}</span>
            {original.source === 'wizards' && original.external_id && <> · <a href={`https://locator.wizards.com/events/${original.external_id}`} target="_blank" rel="noreferrer" className="text-indigo-400 hover:underline">ver en el localizador</a></>}
            {' · '}<button type="button" onClick={async () => { await api.post(`/events/${original.id}/unlink`); onChanged() }} className="text-indigo-400 hover:underline">desvincular</button>
            <span className="block mt-1">Título, fecha, formato y entrada vienen de {original.source === 'wizards' ? 'Wizards' : original.source}; lo demás se puede editar.</span></p>}
          {original.conflicts.map(c => <p key={c} className="text-amber-400">⚠ {c}</p>)}
          <p className="text-gray-400">Inscritos: <span className="text-white">{original.signed_up ?? 0}{original.capacity ? ` / ${original.capacity}` : ''}</span>
            {original.signup_mode === 'none' && ' (sin inscripción)'}</p>
          {original.tournament_id
            ? <Link to={`/tienda/torneos?id=${original.tournament_id}`} className="text-indigo-400 hover:underline">Abrir torneo →</Link>
            : original.signup_mode === 'tournament' && <Link to="/tienda/torneos" className="text-indigo-400 hover:underline">Ir a torneos →</Link>}
        </div>
      )}
      {original && original.signup_mode === 'list' && <SignupList ev={original} onChanged={onChanged} />}
      {!original && draft.pokemon_id && <p className="text-xs"><span className="px-1.5 py-0.5 rounded bg-yellow-500/20 text-yellow-300">Oficial Play! Pokémon</span> · torneo {draft.pokemon_id}</p>}
      <label className={label}>Título<input required disabled={original?.locked_fields?.includes('title') ?? false} value={draft.title ?? ''} onChange={e => set('title', e.target.value)} className={field} /></label>
      <div className="grid grid-cols-2 gap-2">
        <label className={label}>Tipo
          <select value={draft.kind} onChange={e => set('kind', e.target.value)} className={field}>
            {Object.entries(KIND).map(([k, v]) => <option key={k} value={k}>{v.icon} {v.label}</option>)}
          </select>
        </label>
        <label className={label}>Juego
          <select value={draft.game_id ?? ''} onChange={e => set('game_id', e.target.value || null)} className={field}>
            <option value="">— Ninguno —</option>
            {games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}
          </select>
        </label>
      </div>
      <label className={label}>Formato<input disabled={original?.locked_fields?.includes('format') ?? false} value={draft.format ?? ''} onChange={e => set('format', e.target.value)} placeholder="Commander, Constructed…" className={field} /></label>
      <label className={label}>Fecha<input type="date" required disabled={original?.locked_fields?.includes('starts_at') ?? false} value={draft.day} onChange={e => set('day', e.target.value)} className={field} /></label>
      <div className="grid grid-cols-2 gap-2">
        <label className={label}>Empieza<input type="time" required disabled={original?.locked_fields?.includes('starts_at') ?? false} step={900} value={draft.start} onChange={e => set('start', e.target.value)} className={field} /></label>
        <label className={label}>Termina<input type="time" required disabled={original?.locked_fields?.includes('ends_at') ?? false} step={900} value={draft.end} onChange={e => set('end', e.target.value)} className={field} /></label>
      </div>
      <label className={label}>Espacio
        <select value={draft.space_id ?? ''} onChange={e => set('space_id', e.target.value ? Number(e.target.value) : null)} className={field}>
          <option value="">— Sin espacio —</option>
          {spaces.filter(s => s.active || s.id === draft.space_id).map(s => <option key={s.id} value={s.id}>{s.name}{s.capacity ? ` (${s.capacity})` : ''}</option>)}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-2">
        <label className={label}>Cupo<input type="number" min={1} value={draft.capacity ?? ''} onChange={e => set('capacity', e.target.value ? Number(e.target.value) : null)} className={field} /></label>
        <label className={label}>Entrada ($)<input type="number" min={0} step="0.01" disabled={original?.locked_fields?.includes('entry_fee_cents') ?? false} value={draft.fee} onChange={e => set('fee', e.target.value)} className={field} /></label>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <label className={label}>Visibilidad
          <select value={draft.visibility} onChange={e => set('visibility', e.target.value)} className={field}>
            {Object.entries(VIS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label className={label}>Inscripción
          <select value={draft.signup_mode} onChange={e => set('signup_mode', e.target.value)} className={field}>
            {Object.entries(SIGNUP).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
      </div>
      <label className={label}>Resumen<input value={draft.summary ?? ''} onChange={e => set('summary', e.target.value)} className={field} /></label>
      <label className={label}>Descripción<textarea rows={3} value={draft.description_md ?? ''} onChange={e => set('description_md', e.target.value)} className={field} /></label>
      <label className={label}>Premios<textarea rows={2} value={draft.prizes_text ?? ''} onChange={e => set('prizes_text', e.target.value)} className={field} /></label>
      <div className="flex flex-wrap gap-2 pt-1">
        <button className="bg-s7-violet hover:bg-indigo-600 text-white text-sm font-semibold px-4 py-2">{original ? 'Guardar' : 'Crear'}</button>
        {original && (original.status === 'cancelled'
          ? <button type="button" onClick={() => setStatus('scheduled')} className="text-sm px-3 py-2 border border-s7-line">Reactivar</button>
          : <button type="button" onClick={() => confirm('¿Cancelar este evento? Dejará de verse en la cartelera.') && setStatus('cancelled')} className="text-sm px-3 py-2 border border-red-500/50 text-red-400">Cancelar evento</button>)}
      </div>
    </form>
  )
}

function Modal({ title, children, onClose }: { title: string; children: React.ReactNode; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-s7-panel border border-s7-line p-5 w-full max-w-2xl max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        <h3 className="font-semibold mb-3">{title}</h3>
        {children}
      </div>
    </div>
  )
}

const RULE: Record<string, string> = { weekly: 'Cada semana', every_n_weeks: 'Cada N semanas', monthly_nth_weekday: 'Una vez al mes' }
const emptySeries = (): Omit<Series, 'id'> => ({
  active: true, weekday: 4, start_time: '19:00', rule: 'weekly', interval: 2, nth: 1, duration_minutes: 240, title: '', kind: 'tournament',
  game_id: null, format: null, capacity: null, entry_fee_cents: 0, space_id: null, summary: null, signup_mode: 'tournament',
})

function SeriesDialog({ onClose, onChanged, spaces, games }: { onClose: () => void; onChanged: () => void; spaces: Space[]; games: { id: string; label: string }[] }) {
  const toast = useToast()
  const [rows, setRows] = useState<Series[]>([])
  const [form, setForm] = useState<(Omit<Series, 'id'> & { id?: number }) | null>(null)
  const load = useCallback(() => api.get<Series[]>('/event-series').then(r => setRows(r.data)), [])
  useEffect(() => { load() }, [load])
  const set = <K extends keyof Series>(k: K, v: Series[K]) => form && setForm({ ...form, [k]: v })
  const save = async (s: Omit<Series, 'id'> & { id?: number }) => {
    const body = { ...s, interval: s.interval ?? 1, nth: s.rule === 'monthly_nth_weekday' ? s.nth ?? 1 : null }
    delete (body as { id?: number }).id
    try {
      const { data } = s.id ? await api.patch(`/event-series/${s.id}`, body) : await api.post('/event-series', body)
      toast(data.created_events ? `Listo: se crearon ${data.created_events} eventos` : 'Serie guardada')
      setForm(null); load(); onChanged()
    } catch (err) { toast(errorText(err), 'error') }
  }
  const describe = (s: Series) => {
    const day = WEEKDAYS[s.weekday].toLowerCase()
    if (s.rule === 'every_n_weeks') return `Cada ${s.interval} semanas, ${day} ${s.start_time}`
    if (s.rule === 'monthly_nth_weekday') return `${s.nth}.º ${day} del mes, ${s.start_time}`
    return `Cada ${day}, ${s.start_time}`
  }
  return (
    <Modal title="Series semanales" onClose={onClose}>
      {!form ? (
        <>
          <p className="text-xs text-gray-400 mb-3">Las series crean sus eventos 8 semanas por adelantado (y cada día a las 3:00 a. m.). Cambiar una serie actualiza los eventos futuros que no se editaron a mano. Para cambiar desde una fecha, edita ese evento en el calendario y elige «este y los siguientes».</p>
          <div className="divide-y divide-s7-line border border-s7-line mb-3">
            {rows.map(s => (
              <div key={s.id} className={`flex items-center gap-3 p-2 text-sm ${s.active ? '' : 'opacity-50'}`}>
                <span style={{ color: gameStyle(s.game_id).accent }}>●</span>
                <div className="flex-1"><p className="text-white">{KIND[s.kind]?.icon} {s.title}</p><p className="text-xs text-gray-400">{describe(s)}{s.space_id ? ` · ${spaces.find(x => x.id === s.space_id)?.name ?? ''}` : ''}</p></div>
                <button onClick={() => setForm(s)} className="text-xs text-indigo-400 hover:underline">Editar</button>
                <button onClick={() => (s.active ? confirm('¿Pausar la serie? Se cancelan sus eventos futuros que no se editaron a mano.') : true) && save({ ...s, active: !s.active })}
                  className="text-xs text-gray-400 hover:underline">{s.active ? 'Pausar' : 'Reanudar'}</button>
              </div>
            ))}
            {rows.length === 0 && <p className="p-3 text-sm text-gray-500">Sin series.</p>}
          </div>
          <div className="flex justify-end gap-2">
            <button onClick={onClose} className="px-3 py-1.5 text-sm border border-s7-line">Cerrar</button>
            <button onClick={() => setForm(emptySeries())} className="px-3 py-1.5 text-sm bg-s7-violet text-white">+ Nueva serie</button>
          </div>
        </>
      ) : (
        <form onSubmit={e => { e.preventDefault(); save(form) }} className="grid grid-cols-2 gap-3">
          <label className={`${label} col-span-2`}>Título<input required value={form.title} onChange={e => set('title', e.target.value)} className={field} /></label>
          <label className={label}>Repetir
            <select value={form.rule} onChange={e => set('rule', e.target.value)} className={field}>{Object.entries(RULE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          </label>
          {form.rule === 'every_n_weeks' && <label className={label}>Cada cuántas semanas<input type="number" min={2} max={8} value={form.interval ?? 2} onChange={e => set('interval', Number(e.target.value))} className={field} /></label>}
          {form.rule === 'monthly_nth_weekday' && (
            <label className={label}>Qué semana del mes
              <select value={form.nth ?? 1} onChange={e => set('nth', Number(e.target.value))} className={field}>{[1, 2, 3, 4, 5].map(n => <option key={n} value={n}>{n}.ª</option>)}</select>
            </label>
          )}
          {form.rule === 'weekly' && <div />}
          <label className={label}>Día
            <select value={form.weekday} onChange={e => set('weekday', Number(e.target.value))} className={field}>{WEEKDAYS.map((w, i) => <option key={w} value={i}>{w}</option>)}</select>
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className={label}>Hora<input type="time" required value={form.start_time} onChange={e => set('start_time', e.target.value)} className={field} /></label>
            <label className={label}>Duración (h)<input type="number" min={0.25} step={0.25} value={(form.duration_minutes ?? 240) / 60} onChange={e => set('duration_minutes', Math.round(Number(e.target.value) * 60))} className={field} /></label>
          </div>
          <label className={label}>Tipo
            <select value={form.kind} onChange={e => set('kind', e.target.value)} className={field}>{Object.entries(KIND).map(([k, v]) => <option key={k} value={k}>{v.icon} {v.label}</option>)}</select>
          </label>
          <label className={label}>Juego
            <select value={form.game_id ?? ''} onChange={e => set('game_id', e.target.value || null)} className={field}>
              <option value="">— Ninguno —</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}
            </select>
          </label>
          <label className={label}>Formato<input value={form.format ?? ''} onChange={e => set('format', e.target.value || null)} className={field} /></label>
          <label className={label}>Espacio
            <select value={form.space_id ?? ''} onChange={e => set('space_id', e.target.value ? Number(e.target.value) : null)} className={field}>
              <option value="">— Sin espacio —</option>{spaces.filter(s => s.active).map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label className={label}>Cupo<input type="number" min={1} value={form.capacity ?? ''} onChange={e => set('capacity', e.target.value ? Number(e.target.value) : null)} className={field} /></label>
          <label className={label}>Entrada ($)<input type="number" min={0} step="0.01" value={form.entry_fee_cents / 100} onChange={e => set('entry_fee_cents', Math.round(Number(e.target.value) * 100))} className={field} /></label>
          <label className={label}>Inscripción
            <select value={form.signup_mode} onChange={e => set('signup_mode', e.target.value)} className={field}>{Object.entries(SIGNUP).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          </label>
          <label className={`${label} col-span-2`}>Resumen<input value={form.summary ?? ''} onChange={e => set('summary', e.target.value || null)} className={field} /></label>
          <div className="col-span-2 flex justify-end gap-2">
            <button type="button" onClick={() => setForm(null)} className="px-3 py-1.5 text-sm border border-s7-line">Volver</button>
            <button className="px-3 py-1.5 text-sm bg-s7-violet text-white">{form.id ? 'Guardar serie' : 'Crear serie'}</button>
          </div>
        </form>
      )}
    </Modal>
  )
}

interface SignupRow { id: number; status: string; name: string; code: string | null; email: string | null; customer_id: number | null }
const SIGN_STATUS: Record<string, string> = { attended: 'Asistió', signed_up: 'Inscrito', waitlist: 'En espera', cancelled: 'Canceló' }

function SignupList({ ev, onChanged }: { ev: StaffEvent; onChanged: () => void }) {
  const toast = useToast()
  const [data, setData] = useState<{ rows: SignupRow[]; signed_up: number; waitlist: number } | null>(null)
  const [pick, setPick] = useState<CustomerHit | null>(null)
  const [guest, setGuest] = useState('')
  const load = useCallback(() => api.get(`/events/${ev.id}/signups`).then(r => setData(r.data)), [ev.id])
  useEffect(() => { load() }, [load])
  const done = () => { load(); onChanged() }
  const add = async () => {
    try { await api.post(`/events/${ev.id}/signups`, pick ? { customer_id: pick.id } : { guest_name: guest }); setPick(null); setGuest(''); done() }
    catch (err) { toast(errorText(err), 'error') }
  }
  const setStatus = async (r: SignupRow, status: string) => {
    try { await api.patch(`/event-signups/${r.id}`, { status }); done() } catch (err) { toast(errorText(err), 'error') }
  }
  if (!data) return null
  const live = data.rows.filter(r => r.status !== 'cancelled')
  return (
    <div className="border border-s7-line p-2 text-xs space-y-2">
      <p className="text-gray-300 font-semibold">Lista · {data.signed_up}{ev.capacity ? `/${ev.capacity}` : ''} inscritos{data.waitlist ? ` · ${data.waitlist} en espera` : ''}</p>
      <ul className="space-y-1 max-h-56 overflow-y-auto">
        {live.map(r => (
          <li key={r.id} className="flex items-center gap-1">
            <span className={`flex-1 truncate ${r.status === 'waitlist' ? 'text-amber-400' : r.status === 'attended' ? 'text-green-400' : 'text-white'}`} title={r.email ?? ''}>
              {r.name}{r.code && <span className="text-gray-500 font-s7-mono"> {r.code}</span>}
            </span>
            <span className="text-gray-500">{SIGN_STATUS[r.status]}</span>
            {r.status !== 'attended'
              ? <button type="button" onClick={() => setStatus(r, 'attended')} className="text-green-400 hover:underline" title="Marcar que llegó">✔</button>
              : <button type="button" onClick={() => setStatus(r, 'signed_up')} className="text-gray-400 hover:underline" title="Deshacer">↺</button>}
            {r.status === 'waitlist' && <button type="button" onClick={() => setStatus(r, 'signed_up')} className="text-indigo-400 hover:underline" title="Darle lugar">↑</button>}
            <button type="button" onClick={() => setStatus(r, 'cancelled')} className="text-red-400 hover:underline" title="Quitar">✕</button>
          </li>
        ))}
        {live.length === 0 && <li className="text-gray-500">Nadie inscrito todavía.</li>}
      </ul>
      <CustomerPicker value={pick} onChange={setPick} compact />
      {!pick && <input value={guest} onChange={e => setGuest(e.target.value)} placeholder="…o nombre de invitado sin cuenta" className={field} />}
      <button type="button" disabled={!pick && !guest.trim()} onClick={add} className="w-full bg-s7-violet text-white py-1.5 disabled:opacity-40">Inscribir</button>
    </div>
  )
}

/** E9 task 8: the Play! Pokémon locator can't be read automatically (it blocks bots), so staff paste the
 * event page's text (and/or URL) and the server pre-fills a new event linked by the tournament id. */
function PokemonDialog({ onClose, onDraft }: { onClose: () => void; onDraft: (d: Draft) => void }) {
  const [text, setText] = useState('')
  const [url, setUrl] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const go = async () => {
    setErr(null)
    try {
      const { data } = await api.post('/events/pokemon/parse', { text, url })
      if (data.existing_event_id) { setErr(`El torneo ${data.pokemon_id} ya está en el calendario.`); return }
      const d = blank(data.day ?? new Date().toISOString().slice(0, 10), data.start ?? '18:00')
      onDraft({ ...d, title: data.title ?? 'Evento Play! Pokémon', kind: data.kind, game_id: 'pokemon', format: data.format ?? null,
        capacity: data.capacity ?? null, fee: String((data.entry_fee_cents ?? 0) / 100), pokemon_id: data.pokemon_id,
        summary: data.category ? `${data.category} oficial Play! Pokémon` : 'Evento oficial Play! Pokémon', signup_mode: 'tournament' })
    } catch { setErr('No se pudo leer el texto') }
  }
  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div onClick={e => e.stopPropagation()} className="bg-s7-panel border border-s7-line p-5 w-full max-w-lg space-y-3">
        <h3 className="font-semibold">Evento oficial Play! Pokémon</h3>
        <p className="text-xs text-gray-400">Abre el evento en el localizador de Play! Pokémon, selecciona todo el texto de la página (Ctrl+A, Ctrl+C) y pégalo aquí. Tomamos el ID del torneo, fecha, hora, tipo, formato y cuota; revisa el formulario antes de guardar.</p>
        <textarea autoFocus rows={8} value={text} onChange={e => setText(e.target.value)} placeholder="Texto de la página del evento…" className={field} />
        <input value={url} onChange={e => setUrl(e.target.value)} placeholder="URL del evento (opcional)" className={field} />
        {err && <p className="text-xs text-amber-400">{err}</p>}
        <div className="flex gap-2 justify-end">
          <button onClick={onClose} className="px-3 py-1.5 text-sm text-gray-400">Cancelar</button>
          <button disabled={!text.trim() && !url.trim()} onClick={go} className="px-3 py-1.5 text-sm bg-s7-violet text-white disabled:opacity-40">Llenar formulario</button>
        </div>
      </div>
    </div>
  )
}
