// E9 task 9 (R7.3): staff inbox for private-event requests: accept (creates the private event),
// propose another time, or decline. Each step emails the customer.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../../services/api'
import { useToast } from '../../components/Toast'
import { errorText } from '../pos/util'

interface Req { id: number; date: string; start_time: string; hours: number; people: number; space_id: number | null; space: string | null; occasion: string | null
  notes: string | null; status: string; staff_reply: string | null; event_id: number | null; when: string; contact_name: string; contact_email: string; contact_phone: string | null
  conflicts: { id: number; title: string }[] }
const S: Record<string, string> = { new: 'Nueva', proposed: 'Propuesta enviada', accepted: 'Aceptada', declined: 'Rechazada', cancelled: 'Cancelada por el cliente' }
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1.5 text-sm disabled:opacity-40'
const btn2 = 'border dark:border-gray-700 rounded px-3 py-1.5 text-sm hover:border-indigo-500'

export default function PrivateRequests() {
  const toast = useToast()
  const [tab, setTab] = useState('')
  const [rows, setRows] = useState<Req[] | null>(null)
  const [spaces, setSpaces] = useState<{ id: number; name: string; capacity: number }[]>([])
  const load = useCallback(() => api.get<Req[]>('/private-event-requests', { params: tab ? { status: tab } : {} }).then(r => setRows(r.data)), [tab])
  useEffect(() => { load() }, [load])
  useEffect(() => { api.get('/public/events/spaces').then(r => setSpaces(r.data)).catch(() => {}) }, [])
  const act = async (r: Req, body: Record<string, unknown>, ok: string) => {
    try { await api.post(`/private-event-requests/${r.id}`, body); toast(ok); load() } catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <div className="p-6 max-w-5xl">
      <h1 className="text-2xl font-bold mb-1">Eventos privados</h1>
      <p className="text-sm text-gray-500 mb-4">Solicitudes de clientes desde «Celebra en Sector Seven». Al aceptar se crea un evento privado en el calendario que aparta la zona.</p>
      <div className="flex gap-1 mb-4 text-sm">{[['', 'Pendientes'], ['accepted', 'Aceptadas'], ['declined', 'Rechazadas'], ['cancelled', 'Canceladas']].map(([k, v]) => (
        <button key={k} onClick={() => setTab(k)} className={`px-3 py-1 rounded ${tab === k ? 'bg-indigo-600 text-white' : 'border dark:border-gray-700'}`}>{v}</button>))}</div>
      {rows === null ? <p className="text-gray-500">Cargando…</p> : rows.length === 0 ? <p className="text-gray-500">Nada por aquí.</p> : (
        <div className="space-y-3">{rows.map(r => <RequestCard key={r.id} r={r} spaces={spaces} act={act} />)}</div>)}
    </div>
  )
}

function RequestCard({ r, spaces, act }: { r: Req; spaces: { id: number; name: string; capacity: number }[]; act: (r: Req, body: Record<string, unknown>, ok: string) => void }) {
  const [reply, setReply] = useState('')
  const [prop, setProp] = useState<{ date: string; start_time: string; hours: string; space_id: string } | null>(null)
  const open = ['new', 'proposed'].includes(r.status)
  return (
    <div className="bg-white dark:bg-gray-800 rounded p-4 text-sm">
      <div className="flex flex-wrap items-baseline gap-2">
        <p className="font-semibold">{r.occasion || 'Evento privado'} · {r.people} personas</p>
        <span className="text-xs px-2 py-0.5 rounded bg-indigo-600/20 text-indigo-300">{S[r.status] ?? r.status}</span>
        {r.event_id && <a href="/tienda/eventos" className="text-xs text-indigo-500">ver en calendario</a>}
      </div>
      <p className="mt-1"><b>{r.when}</b>{r.space ? ` · ${r.space}` : ' · zona por definir'}</p>
      <p className="text-gray-500">{r.contact_name} · <a href={`mailto:${r.contact_email}`} className="hover:underline">{r.contact_email}</a>{r.contact_phone ? ` · ${r.contact_phone}` : ''}</p>
      {r.notes && <p className="mt-1 whitespace-pre-line">{r.notes}</p>}
      {r.staff_reply && <p className="mt-1 text-xs text-gray-500">Respuesta: {r.staff_reply}</p>}
      {r.conflicts.length > 0 && <p className="mt-1 text-amber-500 text-xs">Choca con: {r.conflicts.map(c => c.title).join(', ')}</p>}
      {open && <div className="mt-3 space-y-2">
        <textarea value={reply} onChange={e => setReply(e.target.value)} rows={2} placeholder="Mensaje para el cliente (opcional): precio, anticipo, qué traer…" className={`${field} w-full`} />
        {prop && <div className="flex flex-wrap gap-2 items-end">
          <label className="text-xs">Fecha<input type="date" value={prop.date} onChange={e => setProp({ ...prop, date: e.target.value })} className={`${field} block`} /></label>
          <label className="text-xs">Hora<input type="time" value={prop.start_time} onChange={e => setProp({ ...prop, start_time: e.target.value })} className={`${field} block`} /></label>
          <label className="text-xs">Horas<input type="number" min={1} max={12} value={prop.hours} onChange={e => setProp({ ...prop, hours: e.target.value })} className={`${field} block w-20`} /></label>
          <label className="text-xs">Zona<select value={prop.space_id} onChange={e => setProp({ ...prop, space_id: e.target.value })} className={`${field} block`}>{spaces.map(s => <option key={s.id} value={s.id}>{s.name} ({s.capacity})</option>)}</select></label>
          <button onClick={() => act(r, { action: 'propose', reply: reply || null, date: prop.date, start_time: prop.start_time, hours: Number(prop.hours), space_id: Number(prop.space_id) || null }, 'Propuesta enviada')} className={btn}>Enviar propuesta</button>
        </div>}
        <div className="flex flex-wrap gap-2">
          {r.status === 'new' && <button onClick={() => act(r, { action: 'accept', reply: reply || null }, 'Aceptada: evento privado creado')} disabled={r.conflicts.length > 0} title={r.conflicts.length ? 'La zona está ocupada: propón otra hora' : ''} className={btn}>Aceptar</button>}
          {r.status === 'new' && r.conflicts.length > 0 && <button onClick={() => act(r, { action: 'accept', reply: reply || null, force: true }, 'Aceptada aunque choca')} className="text-xs text-amber-500">Aceptar de todos modos</button>}
          <button onClick={() => setProp(p => p ? null : { date: r.date, start_time: r.start_time, hours: String(r.hours), space_id: String(r.space_id ?? spaces[0]?.id ?? '') })} className={btn2}>Proponer otra hora</button>
          <button onClick={() => act(r, { action: 'decline', reply: reply || null }, 'Rechazada')} className="text-xs text-red-500">Rechazar</button>
        </div>
      </div>}
    </div>
  )
}
