// Sales history (E1 task 10, R8): tickets by day, shift or payment method;
// reprint, return and void from the ticket.
import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { useToast } from '../../components/Toast'
import { useSession } from '../../app/session'
import type { ReceiptData, SaleOut } from '../pos/Receipt'
import { ReceiptModal } from '../pos/ReceiptModal'
import { ReturnDialog } from '../pos/ReturnDialog'
import { Modal } from '../pos/ShiftBar'
import { errorText, methodLabel, utc } from '../pos/util'

interface Row {
  id: number; number: string; status: string; shift_id: number | null; order_id: number | null; total_cents: number
  created_at: string | null; methods: string[]; item_count: number; refunded_cents: number; staff_name: string | null; void_reason: string | null
}
interface Daily {
  sales_count: number; total_cents: number; tax_cents: number; by_method_cents: Record<string, number>
  voided_count: number; returns_count: number; returns_cents: number; net_total_cents: number
}

const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const TIME = new Intl.DateTimeFormat('es-MX', { hour: '2-digit', minute: '2-digit' })
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })
const localDay = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

export default function SalesHistory() {
  const [params, setParams] = useSearchParams()
  const shiftId = params.get('turno')
  const [day, setDay] = useState<string | null>(null)  // store day, from the server (the browser's clock may differ)
  const [status, setStatus] = useState('')
  const [method, setMethod] = useState('')
  const [q, setQ] = useState('')
  const [rows, setRows] = useState<Row[]>([])
  const [total, setTotal] = useState(0)
  const [daily, setDaily] = useState<Daily | null>(null)
  const [open, setOpen] = useState<number | null>(null)

  useEffect(() => { api.get<{ date: string }>('/sales/reports/daily').then(r => setDay(r.data.date)).catch(() => setDay(localDay())) }, [])

  const load = useCallback(async () => {
    if (day === null) return
    const filters = { status: status || undefined, method: method || undefined, q: q.trim() || undefined, per_page: 200 }
    const { data } = await api.get('/sales', { params: shiftId ? { ...filters, shift_id: shiftId } : { ...filters, day: q.trim() ? undefined : day } })
    setRows(data.items); setTotal(data.total)
    if (!shiftId) setDaily((await api.get<Daily>('/sales/reports/daily', { params: { day } })).data)
  }, [day, status, method, q, shiftId])
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t) }, [load])

  return (
    <div className="p-6">
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Ventas</h1>
        {shiftId ? (
          <span className="text-sm">Turno #{shiftId} · <button onClick={() => setParams({})} className="text-indigo-400 hover:underline">ver por día</button></span>
        ) : (
          <input type="date" value={day ?? ''} onChange={e => setDay(e.target.value)} className={field} />
        )}
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Número de ticket" className={`${field} w-44`} />
        <select value={method} onChange={e => setMethod(e.target.value)} className={field}>
          <option value="">Todos los pagos</option>
          {['cash', 'card', 'transfer'].map(m => <option key={m} value={m}>{methodLabel(m)}</option>)}
        </select>
        <select value={status} onChange={e => setStatus(e.target.value)} className={field}>
          <option value="">Todas</option><option value="completed">Completadas</option><option value="voided">Anuladas</option>
        </select>
      </div>

      {daily && !shiftId && !q.trim() && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-2 mb-4 text-sm">
          <Stat k="Ventas" v={`${daily.sales_count} · ${formatMXN(daily.total_cents)}`} />
          {(['cash', 'card', 'transfer'] as const).map(m => <Stat key={m} k={methodLabel(m)} v={formatMXN(daily.by_method_cents[m] ?? 0)} />)}
          <Stat k="Devoluciones" v={daily.returns_count ? `−${formatMXN(daily.returns_cents)}` : '—'} />
          <Stat k="Neto del día" v={formatMXN(daily.net_total_cents)} strong />
          <Stat k="IVA" v={formatMXN(daily.tax_cents)} />
          <Stat k="Anuladas" v={String(daily.voided_count)} />
        </div>
      )}

      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase">
            <th className="p-3">Ticket</th><th className="p-3">Hora</th><th className="p-3">Atendió</th><th className="p-3 text-right">Artículos</th>
            <th className="p-3">Pago</th><th className="p-3 text-right">Total</th><th className="p-3"></th>
          </tr></thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.id} onClick={() => setOpen(r.id)} className={`border-t dark:border-gray-700 hover:bg-gray-50 cursor-pointer ${r.status === 'voided' ? 'opacity-50' : ''}`}>
                <td className="p-3 font-mono">{r.number}</td>
                <td className="p-3">{r.created_at && (shiftId || q.trim() ? WHEN : TIME).format(utc(r.created_at))}</td>
                <td className="p-3">{r.staff_name ?? '—'}</td>
                <td className="p-3 text-right">{r.item_count}</td>
                <td className="p-3">{r.methods.map(methodLabel).join(' + ')}</td>
                <td className={`p-3 text-right font-semibold ${r.status === 'voided' ? 'line-through' : ''}`}>{formatMXN(r.total_cents)}</td>
                <td className="p-3 text-xs">
                  {r.status === 'voided' && <span className="text-red-400">Anulada</span>}
                  {r.refunded_cents > 0 && <span className="text-amber-400">Devuelto {formatMXN(r.refunded_cents)}</span>}
                  {r.order_id && <span className="text-sky-400 ml-1">Pedido #{r.order_id}</span>}
                </td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={7} className="p-6 text-center text-gray-500">Sin ventas.</td></tr>}
          </tbody>
        </table>
      </div>
      {total > rows.length && <p className="text-xs text-gray-500 mt-2">Mostrando {rows.length} de {total}.</p>}
      {open !== null && <SaleDialog id={open} onClose={() => setOpen(null)} onChanged={load} />}
    </div>
  )
}

function Stat({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return <div className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">{k}</div><div className={strong ? 'font-bold text-lg' : 'font-semibold'}>{v}</div></div>
}

function SaleDialog({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const toast = useToast()
  const { isOwner } = useSession()
  const [sale, setSale] = useState<SaleOut & { shift_id: number | null; order_id: number | null; void_reason: string | null } | null>(null)
  const [shiftId, setShiftId] = useState<number | null>(null)
  const [mode, setMode] = useState<'view' | 'receipt' | 'return' | 'void'>('view')
  const [receipt, setReceipt] = useState<ReceiptData | null>(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => Promise.all([
    api.get(`/sales/${id}`).then(r => setSale(r.data)),
    api.get('/shifts/current').then(r => setShiftId(r.data.shift?.id ?? null)),
  ]).catch(e => toast(errorText(e), 'error')), [id, toast])
  useEffect(() => { load() }, [load])

  const reprint = async () => { setReceipt((await api.get<ReceiptData>(`/sales/${id}/receipt`)).data); setMode('receipt') }
  const doVoid = async () => {
    setBusy(true)
    try {
      await api.post(`/sales/${id}/void`, { reason: reason.trim() || null })
      toast('Venta anulada; el inventario regresó'); onChanged(); await load(); setMode('view')
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }

  if (mode === 'receipt' && receipt) return <ReceiptModal data={receipt} title={`Reimprimir ${receipt.sale.number}`} onClose={() => setMode('view')} />
  if (mode === 'return' && sale) {
    return <ReturnDialog initial={sale} shiftOpen={shiftId !== null} onClose={() => setMode('view')}
                         onDone={async () => { onChanged(); await load(); setMode('view') }} />
  }
  if (!sale) return <Modal title="Venta" onClose={onClose}><p className="text-sm text-gray-500">Cargando…</p></Modal>

  const voided = sale.status === 'voided'
  const sameShift = sale.shift_id !== null && sale.shift_id === shiftId
  const canVoid = !voided && sale.returns.length === 0 && (isOwner || sameShift)
  const canReturn = !voided && sale.lines.some(l => l.quantity > l.returned_quantity)
  return (
    <Modal title={`Venta ${sale.number}`} onClose={onClose} wide>
      <p className="text-sm text-gray-500 mb-3">
        {sale.created_at && WHEN.format(utc(sale.created_at))} · {sale.staff_name ?? '—'}
        {sale.shift_id && <> · <Link to={`/sales/history?turno=${sale.shift_id}`} onClick={onClose} className="text-indigo-400 hover:underline">turno #{sale.shift_id}</Link></>}
        {sale.order_id && <> · pedido #{sale.order_id}</>}
      </p>
      {voided && <p className="text-sm text-red-400 mb-3">Anulada{sale.void_reason ? `: ${sale.void_reason}` : ''}</p>}
      <table className="w-full text-sm mb-3">
        <tbody>
          {sale.lines.map(l => (
            <tr key={l.id} className="border-t dark:border-gray-700">
              <td className="py-2">{l.quantity} × {l.description}
                {l.returned_quantity > 0 && <span className="text-xs text-amber-400"> (devueltos {l.returned_quantity})</span>}
                {l.line_discount_cents + l.ticket_discount_cents > 0 && <div className="text-xs text-gray-500">Descuento −{formatMXN(l.line_discount_cents + l.ticket_discount_cents)}</div>}
              </td>
              <td className="text-right">{formatMXN(l.total_cents)}</td>
            </tr>
          ))}
          <tr className="border-t dark:border-gray-700"><td className="py-1 text-gray-500">IVA</td><td className="text-right text-gray-500">{formatMXN(sale.tax_cents)}</td></tr>
          <tr className="font-bold"><td className="py-1">Total</td><td className="text-right">{formatMXN(sale.total_cents)}</td></tr>
          {sale.payments.map((p, i) => (
            <tr key={i} className="text-gray-500"><td>{methodLabel(p.method)}{p.reference && ` · ${p.reference}`}</td><td className="text-right">{formatMXN(p.amount_cents)}</td></tr>
          ))}
          {sale.change_cents > 0 && <tr className="text-gray-500"><td>Cambio</td><td className="text-right">{formatMXN(sale.change_cents)}</td></tr>}
          {sale.returns.map(r => (
            <tr key={r.id} className="text-amber-400"><td>Devolución #{r.id} ({methodLabel(r.refund_method)})</td><td className="text-right">−{formatMXN(r.refund_cents)}</td></tr>
          ))}
        </tbody>
      </table>

      {mode === 'void' ? (
        <div className="border border-red-500/40 rounded p-3">
          <p className="text-sm mb-2">Anular devuelve todo al inventario y quita la venta de los totales. Si ya se cobró, regresa el dinero por el mismo medio.</p>
          <input autoFocus value={reason} onChange={e => setReason(e.target.value)} placeholder="Motivo" className={`${field} w-full mb-2`} />
          <div className="flex gap-2">
            <button disabled={busy} onClick={doVoid} className="bg-red-600 hover:bg-red-700 text-white font-semibold rounded px-4 py-2 text-sm">Anular venta</button>
            <button onClick={() => setMode('view')} className="border dark:border-gray-700 rounded px-4 py-2 text-sm">Volver</button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          <button onClick={reprint} className="bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm">Reimprimir</button>
          {canReturn && <button onClick={() => setMode('return')} className="border dark:border-gray-700 rounded px-4 py-2 text-sm">Devolución</button>}
          {canVoid && <button onClick={() => setMode('void')} className="ml-auto text-sm text-red-400 hover:underline">Anular</button>}
          {!voided && !canVoid && sale.returns.length === 0 && <span className="ml-auto text-xs text-gray-500 self-center">Solo el dueño anula ventas de otro turno; usa una devolución.</span>}
        </div>
      )}
    </Modal>
  )
}
