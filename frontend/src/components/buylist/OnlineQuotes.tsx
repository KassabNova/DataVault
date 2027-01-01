// E14 R3: quotes customers sent from /vende. «Abrir en caja» turns one into a trade-in draft with the quoted offers.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { finishName } from '../../services/finish'
import { useToast } from '../Toast'
import { errorText, utc } from '../../pages/pos/util'

interface Row {
  id: number; status: string; customer: { id: number; name: string; email: string } | null
  cash_total_cents: number; credit_total_cents: number; valid_until: string; valid: boolean; trade_in_id: number | null; created_at: string | null
}
interface Line { card_id: string; name: string; set_code: string | null; number: string | null; finish: string; condition: string
  language: string; quantity: number; offer_cents: number; today_offer_cents: number | null }
interface Detail extends Row { lines: Line[]; note: string | null }

const QUOTE_STATUS: Record<string, string> = { sent: 'Enviada', opened: 'En caja', accepted: 'Pagada', cancelled: 'Cancelada', expired: 'Vencida' }
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'

export default function OnlineQuotes({ onOpen }: { onOpen: (tradeId: number) => void }) {
  const toast = useToast()
  const [status, setStatus] = useState('sent')
  const [q, setQ] = useState('')
  const [rows, setRows] = useState<Row[] | null>(null)
  const [detail, setDetail] = useState<Detail | null>(null)
  const load = useCallback(() => {
    api.get('/buylist/quotes', { params: { status, q: q || undefined } }).then(r => setRows(r.data.items)).catch(() => setRows([]))
  }, [status, q])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [load])
  const show = (id: number) => api.get<Detail>(`/buylist/quotes/${id}`).then(r => setDetail(r.data)).catch(e => toast(errorText(e), 'error'))
  const open = async (id: number) => {
    try { const { data } = await api.post(`/buylist/quotes/${id}/open`); onOpen(data.trade_in_id) } catch (e) { toast(errorText(e), 'error') }
  }
  if (detail) return (
    <div className="space-y-3">
      <button onClick={() => setDetail(null)} className="text-sm text-indigo-400">← Cotizaciones</button>
      <div className="flex flex-wrap items-baseline gap-3">
        <h3 className="font-semibold">#{detail.id} · {detail.customer?.name}</h3>
        <span className="text-sm text-gray-500">{QUOTE_STATUS[detail.status] ?? detail.status} · vence {WHEN.format(utc(detail.valid_until))}{detail.valid ? '' : ' (vencida: se usan las ofertas de hoy)'}</span>
      </div>
      {detail.note && <p className="text-sm text-gray-400">«{detail.note}»</p>}
      <table className="w-full text-sm">
        <thead><tr className="text-xs text-gray-500 text-left"><th>Carta</th><th>Cond.</th><th className="text-right">Cant.</th><th className="text-right">Cotizado</th><th className="text-right">Hoy</th></tr></thead>
        <tbody>{detail.lines.map((l, i) => (
          <tr key={i} className="border-t dark:border-gray-700">
            <td className="py-1.5">{l.name} <span className="text-gray-500 text-xs">{l.set_code?.toUpperCase()} {l.number} · {finishName(l.finish)}{l.language !== 'en' ? ` · ${l.language}` : ''}</span></td>
            <td>{l.condition}</td><td className="text-right">{l.quantity}</td>
            <td className="text-right">{formatMXN(l.offer_cents)}</td>
            <td className={`text-right ${l.today_offer_cents != null && l.today_offer_cents !== l.offer_cents ? 'text-amber-500' : 'text-gray-500'}`}>{l.today_offer_cents == null ? '—' : formatMXN(l.today_offer_cents)}</td>
          </tr>))}</tbody>
      </table>
      <p className="text-sm">Total cotizado: <b>{formatMXN(detail.cash_total_cents)}</b> efectivo · <b>{formatMXN(detail.credit_total_cents)}</b> crédito</p>
      {['sent', 'opened'].includes(detail.status) && (
        <button onClick={() => open(detail.id)} className="bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm">
          {detail.status === 'opened' ? 'Seguir en caja' : 'Abrir en caja'}</button>)}
      <p className="text-xs text-gray-500">En caja se revisa cada carta: si la condición no coincide, cambia la condición o la oferta del renglón.</p>
    </div>
  )
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Número, nombre o correo" className={`${field} flex-1`} autoFocus />
        <select value={status} onChange={e => setStatus(e.target.value)} className={field}>
          {[['sent', 'Enviadas'], ['opened', 'En caja'], ['accepted', 'Pagadas'], ['expired', 'Vencidas'], ['cancelled', 'Canceladas'], ['all', 'Todas']].map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
      </div>
      {!rows ? <p className="text-sm text-gray-500">Cargando…</p> : rows.length === 0 ? <p className="text-sm text-gray-500">Sin cotizaciones.</p> : (
        <table className="w-full text-sm">
          <thead><tr className="text-xs text-gray-500 text-left"><th className="py-1">#</th><th>Cliente</th><th>Enviada</th><th>Vence</th><th className="text-right">Efectivo</th><th>Estado</th></tr></thead>
          <tbody>{rows.map(r => (
            <tr key={r.id} onClick={() => show(r.id)} className="border-t dark:border-gray-700 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800">
              <td className="py-2">{r.id}</td><td>{r.customer?.name} <span className="text-xs text-gray-500">{r.customer?.email}</span></td>
              <td>{r.created_at ? WHEN.format(utc(r.created_at)) : '—'}</td>
              <td className={r.valid ? '' : 'text-gray-500'}>{WHEN.format(utc(r.valid_until))}</td>
              <td className="text-right">{formatMXN(r.cash_total_cents)}</td><td>{QUOTE_STATUS[r.status] ?? r.status}</td>
            </tr>))}</tbody>
        </table>
      )}
    </div>
  )
}
