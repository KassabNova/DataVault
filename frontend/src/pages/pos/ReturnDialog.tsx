// Returns at the counter (E1 task 6): find a ticket, pick lines and quantities,
// choose the refund method.
import { useEffect, useState } from 'react'
import { useSession } from '../../app/session'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { useToast } from '../../components/Toast'
import type { SaleOut } from './Receipt'
import { Modal } from './ShiftBar'
import { errorText, methodLabel } from './util'

export function ReturnDialog({ shiftOpen, onDone, onClose, initial }: { shiftOpen: boolean; onDone: () => void; onClose: () => void; initial?: SaleOut }) {
  const toast = useToast()
  const [number, setNumber] = useState(initial?.number ?? '')
  const [sale, setSale] = useState<SaleOut | null>(initial ?? null)
  const [qty, setQty] = useState<Record<number, number>>({})
  const [damaged, setDamaged] = useState<Record<number, boolean>>({})
  const [method, setMethod] = useState<'cash' | 'card' | 'transfer' | 'store_credit' | 'mercadopago'>(shiftOpen ? 'cash' : 'card')
  const { isOwner } = useSession()
  const [policy, setPolicy] = useState<{ window_days: number; damaged_only: boolean } | null>(null)
  useEffect(() => { api.get('/sales/return-policy').then(r => setPolicy(r.data)).catch(() => {}) }, [])
  const paidMp = Boolean(sale?.payments?.some(p => p.method === 'mercadopago'))
  const onlyDamaged = Boolean(policy?.damaged_only && !isOwner)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  const find = async () => {
    try {
      const q = number.trim()
      const { data } = await api.get('/sales', { params: { q, per_page: 5 } })
      const hit = data.items.find((s: SaleOut) => s.number === q || s.number.endsWith(q.padStart(6, '0'))) ?? data.items[0]
      if (!hit) { toast('No encontramos ese ticket', 'error'); return }
      const full = await api.get<SaleOut>(`/sales/${hit.id}`)
      setSale(full.data); setQty({}); setDamaged({})
      if (full.data.payments?.some(p => p.method === 'mercadopago')) setMethod('mercadopago')
    } catch (e) { toast(errorText(e), 'error') }
  }

  const lines = sale ? sale.lines.filter(l => l.quantity - l.returned_quantity > 0) : []
  // Estimate only; the server computes the exact pro-rated refund.
  const estimate = sale ? sale.lines.reduce((s, l) => s + Math.floor(l.total_cents * (qty[l.id] ?? 0) / l.quantity), 0) : 0
  const chosen = Object.entries(qty).filter(([, q]) => q > 0)

  const submit = async () => {
    if (!sale) return
    setBusy(true)
    try {
      const { data } = await api.post(`/sales/${sale.id}/returns`, {
        refund_method: method, reason: reason || null,
        lines: chosen.map(([id, q]) => ({ sale_line_id: Number(id), quantity: q, restock: !damaged[Number(id)] })),
      })
      toast(`Devolución registrada: reembolsa ${formatMXN(data.refund_cents)} en ${methodLabel(method).toLowerCase()}`)
      onDone()
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }

  const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
  return (
    <Modal title="Devolución" onClose={onClose} wide>
      {!initial && <div className="flex gap-2 mb-4">
        <input autoFocus value={number} onChange={e => setNumber(e.target.value)} onKeyDown={e => e.key === 'Enter' && find()}
               placeholder="Número de ticket (ej. 2026-000123 o 123)" className={`${field} flex-1`} />
        <button onClick={find} className="bg-indigo-600 text-white rounded px-4 text-sm font-semibold">Buscar</button>
      </div>}
      {sale && (
        <>
          <p className="text-sm mb-2">Ticket <b>{sale.number}</b> · {formatMXN(sale.total_cents)} {sale.status === 'voided' && <span className="text-red-500">(anulado)</span>}</p>
          {lines.length === 0 ? <p className="text-sm text-gray-500">No queda nada por devolver en este ticket.</p> : (
            <table className="w-full text-sm mb-4">
              <thead><tr className="text-xs text-gray-500 text-left"><th className="py-1">Artículo</th><th>Pagado</th><th>Devolver</th><th>Dañado</th></tr></thead>
              <tbody>
                {lines.map(l => {
                  const left = l.quantity - l.returned_quantity
                  return (
                    <tr key={l.id} className="border-t dark:border-gray-700">
                      <td className="py-2">{l.description}{l.returned_quantity > 0 && <span className="text-xs text-gray-500"> (ya devueltos {l.returned_quantity})</span>}</td>
                      <td>{formatMXN(l.total_cents)}</td>
                      <td>
                        <select value={qty[l.id] ?? 0} onChange={e => setQty(q => ({ ...q, [l.id]: Number(e.target.value) }))} className={field}>
                          {Array.from({ length: left + 1 }, (_, i) => <option key={i} value={i}>{i}</option>)}
                        </select>
                      </td>
                      <td><input type="checkbox" checked={!!damaged[l.id]} onChange={e => setDamaged(d => ({ ...d, [l.id]: e.target.checked }))} /></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
          {chosen.length > 0 && (
            <>
              <div className={`grid ${sale.customer ? 'grid-cols-4' : 'grid-cols-3'} gap-2 mb-2`}>
                {(paidMp ? ['mercadopago' as const, ...(sale.customer ? ['store_credit' as const] : [])]
                  : ['cash' as const, 'card' as const, 'transfer' as const, ...(sale.customer ? ['store_credit' as const] : [])]).map(m => (
                  <button key={m} disabled={m === 'cash' && !shiftOpen} onClick={() => setMethod(m)}
                          className={`py-2 rounded border dark:border-gray-700 text-sm disabled:opacity-40 ${method === m ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>
                    {m === 'mercadopago' ? 'A su tarjeta (Mercado Pago)' : methodLabel(m)}
                  </button>
                ))}
              </div>
              <input value={reason} onChange={e => setReason(e.target.value)} placeholder="Motivo (opcional)" className={`${field} w-full mb-3`} />
              {onlyDamaged && chosen.some(([id]) => !damaged[Number(id)]) && <p className="text-xs text-red-400 mb-2">Regla de la tienda: solo se devuelve producto dañado. Marca «Dañado» o pide al dueño que la autorice.</p>}
              {paidMp && !isOwner && <p className="text-xs text-red-400 mb-2">Esta venta se pagó con Mercado Pago: las devoluciones las aprueba el dueño. Toma los datos del cliente y avísale.</p>}
              {paidMp && isOwner && <p className="text-xs text-gray-500 mb-2">Se pagó con Mercado Pago: el reembolso va a su tarjeta (puede tardar días en verlo) o como crédito de tienda.</p>}
              <p className="text-xs text-gray-500 mb-2">Lo marcado como dañado no regresa al inventario.{sale.customer && ` Los puntos que ganó con esto se le descuentan a ${sale.customer.name}.`}</p>
              <button disabled={busy || (paidMp && !isOwner)} onClick={submit} className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded py-3">
                Reembolsar ≈ {formatMXN(estimate)}
              </button>
            </>
          )}
        </>
      )}
    </Modal>
  )
}
