// Staff: Taller requests inbox (E8 R7.3). Quote a price and lead time, or reject; accepted quotes
// become online orders that show in Pedidos and are paid at the POS when picked up.
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN, parseMXN } from '../../services/money'
import { useToast } from '../../components/Toast'
import { errorText } from '../pos/util'

interface Req {
  id: number; status: string; game: string | null; description: string; quantity: number; notes: string | null; photos: string[]
  quote_cents: number | null; lead_time_days: number | null; staff_reply: string | null; order_id: number | null
  sku: { id: number; name: string } | null; created_at: string | null; customer?: { id: number; name: string; email: string; phone: string | null }
}
const STATUS: Record<string, string> = { new: 'Nueva', quoted: 'Cotizada', accepted: 'Aceptada', declined: 'El cliente no aceptó', rejected: 'Rechazada', cancelled: 'Cancelada' }
const TABS = [['open', 'Por atender'], ['accepted', 'Aceptadas'], ['all', 'Todas']] as const
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'

export default function TallerInbox() {
  const [tab, setTab] = useState<string>('open')
  const [rows, setRows] = useState<Req[] | null>(null)
  const load = useCallback(() => api.get<Req[]>('/taller/requests', { params: { status: tab } }).then(r => setRows(r.data)).catch(() => setRows([])), [tab])
  useEffect(() => { load() }, [load])
  return (
    <div className="p-6 max-w-5xl">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-4">Taller 3D · solicitudes</h1>
        {TABS.map(([k, v]) => <button key={k} onClick={() => setTab(k)} className={`px-3 py-1.5 text-sm rounded border dark:border-gray-700 ${tab === k ? 'bg-indigo-600 border-indigo-600 text-white' : ''}`}>{v}</button>)}
        <Link to="/taller" className="ml-auto text-sm text-indigo-500 hover:underline">Ver la página del Taller ↗</Link>
      </div>
      <p className="text-xs text-gray-500 mb-4">Las piezas del catálogo son productos de la categoría «Taller 3D» en Productos (tipo, «sobre pedido» y días de entrega en su ficha). Al aceptar una cotización se crea un pedido; lo cobras en Caja al entregarlo.</p>
      {rows === null ? <p className="text-gray-500">Cargando…</p> : rows.length === 0 ? <p className="text-gray-500">No hay solicitudes aquí.</p> : (
        <div className="space-y-4">{rows.map(r => <RequestCard key={r.id} r={r} onChanged={load} />)}</div>
      )}
    </div>
  )
}

function RequestCard({ r, onChanged }: { r: Req; onChanged: () => void }) {
  const toast = useToast()
  const [f, setF] = useState({ price: r.quote_cents ? String(r.quote_cents / 100) : '', days: r.lead_time_days ? String(r.lead_time_days) : '7', reply: r.staff_reply ?? '' })
  const [zoom, setZoom] = useState<string | null>(null)
  const open = r.status === 'new' || r.status === 'quoted'
  const send = async (action: 'quote' | 'reject') => {
    const quote = parseMXN(f.price)
    if (action === 'quote' && (!quote || !Number(f.days))) return toast('Pon el precio con IVA y los días', 'error')
    if (action === 'reject' && !confirm('¿Rechazar la solicitud? Le avisamos al cliente por correo.')) return
    try {
      await api.patch(`/taller/requests/${r.id}`, action === 'quote'
        ? { action, quote_cents: quote, lead_time_days: Number(f.days), staff_reply: f.reply || null }
        : { action, staff_reply: f.reply || null })
      toast(action === 'quote' ? `Cotización enviada a ${r.customer?.email}` : 'Rechazada'); onChanged()
    } catch (e) { toast(errorText(e), 'error') }
  }
  const photo = (p: string) => `/api/v1/taller/requests/${r.id}/photos/${p}`
  return (
    <div className="bg-white dark:bg-gray-800 rounded p-4 text-sm">
      <div className="flex flex-wrap items-baseline gap-2">
        <span className="font-mono text-gray-500">#{r.id}</span>
        <span className="font-semibold">{STATUS[r.status] ?? r.status}</span>
        {r.created_at && <span className="text-xs text-gray-500">{WHEN.format(new Date(`${r.created_at}Z`))}</span>}
        {r.customer && <span className="ml-auto text-xs"><Link to={`/tienda/clientes?id=${r.customer.id}`} className="text-indigo-500 hover:underline">{r.customer.name}</Link> · {r.customer.email}{r.customer.phone ? ` · ${r.customer.phone}` : ''}</span>}
      </div>
      {r.sku && <p className="text-xs text-gray-500 mt-1">Sobre la pieza del catálogo: {r.sku.name}</p>}
      <p className="mt-2 whitespace-pre-line"><b>{r.game ?? 'Juego sin indicar'}</b>{r.quantity > 1 ? ` · ${r.quantity} piezas` : ''} — {r.description}</p>
      {r.notes && <p className="text-gray-500 mt-1">Notas: {r.notes}</p>}
      {r.photos.length > 0 && <div className="flex gap-2 mt-3">{r.photos.map(p => <button key={p} onClick={() => setZoom(p)}><img src={photo(p)} alt="" className="w-20 h-20 object-cover rounded border dark:border-gray-700" /></button>)}</div>}
      {zoom && <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-6" onClick={() => setZoom(null)}><img src={photo(zoom)} alt="" className="max-h-full max-w-full" /></div>}
      {open ? (
        <div className="mt-3 pt-3 border-t dark:border-gray-700 flex flex-wrap items-end gap-2">
          <label className="text-xs text-gray-500">Precio c/u (IVA incl.)<input inputMode="decimal" value={f.price} onChange={e => setF({ ...f, price: e.target.value })} className={`${field} block w-28 mt-1`} /></label>
          <label className="text-xs text-gray-500">Días<input type="number" min={1} max={120} value={f.days} onChange={e => setF({ ...f, days: e.target.value })} className={`${field} block w-20 mt-1`} /></label>
          <label className="text-xs text-gray-500 flex-1 min-w-48">Mensaje al cliente (opcional)<input value={f.reply} onChange={e => setF({ ...f, reply: e.target.value })} maxLength={1000} placeholder="Material, color, medidas…" className={`${field} block w-full mt-1`} /></label>
          <button onClick={() => send('quote')} className="bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1.5">{r.status === 'quoted' ? 'Actualizar cotización' : 'Enviar cotización'}</button>
          <button onClick={() => send('reject')} className="border border-red-500/60 text-red-500 rounded px-3 py-1.5">Rechazar</button>
        </div>
      ) : (
        <p className="mt-3 text-gray-500">
          {r.quote_cents !== null && <>Cotizada en {formatMXN(r.quote_cents)} · {r.lead_time_days} días. </>}
          {r.order_id && <Link to="/tienda/pedidos" className="text-indigo-500 hover:underline">Pedido #{r.order_id} →</Link>}
          {r.staff_reply && <span className="italic"> “{r.staff_reply}”</span>}
        </p>
      )}
    </div>
  )
}
