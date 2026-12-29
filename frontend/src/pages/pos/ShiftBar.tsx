// Cash drawer bar for the POS (E1 task 7): open, cash in/out, close with count.
import { useState } from 'react'
import { api } from '../../services/api'
import { formatMXN, parseMXN } from '../../services/money'
import { useToast } from '../../components/Toast'
import { errorText, methodLabel } from './util'

export interface ShiftReport {
  id: number; status: string; opened_at: string | null; opening_cash_cents: number; expected_cash_cents: number
  counted_cash_cents: number | null; difference_cents: number | null; sales_count: number; sales_total_cents: number
  by_method_cents: Record<string, number>; by_category_cents: Record<string, number>; voided_count: number
  refunds: { method: string; count: number; total_cents: number }[]
  cash: { sales_cents: number; refunds_cents: number; movements_cents: number }
  movements: { id: number; amount_cents: number; reason: string; created_at: string | null }[]
}

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: React.ReactNode; wide?: boolean }) {
  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div className={`bg-white dark:bg-gray-800 border dark:border-gray-700 rounded-lg shadow-xl w-full ${wide ? 'max-w-2xl' : 'max-w-md'} max-h-[90vh] overflow-y-auto`}
           onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-3 border-b dark:border-gray-700">
          <h3 className="font-bold">{title}</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-200" aria-label="Cerrar">✕</button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

const field = 'w-full bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm disabled:opacity-50'

export function ShiftBar({ shift, onChange }: { shift: ShiftReport | null; onChange: (s: ShiftReport | null) => void }) {
  const toast = useToast()
  const [dialog, setDialog] = useState<'open' | 'move' | 'close' | null>(null)
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const [direction, setDirection] = useState<'out' | 'in'>('out')
  const [busy, setBusy] = useState(false)
  const [closed, setClosed] = useState<ShiftReport | null>(null)

  const run = async (fn: () => Promise<void>) => {
    setBusy(true)
    try { await fn(); setDialog(null); setAmount(''); setReason('') } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  const cents = parseMXN(amount)

  const openShift = () => run(async () => {
    const { data } = await api.post<ShiftReport>('/shifts', { opening_cash_cents: cents ?? 0 })
    onChange(data); toast('Caja abierta')
  })
  const move = () => run(async () => {
    const { data } = await api.post<ShiftReport>('/shifts/current/cash-movements',
      { amount_cents: (direction === 'out' ? -1 : 1) * (cents ?? 0), reason })
    onChange(data); toast(direction === 'out' ? 'Salida registrada' : 'Entrada registrada')
  })
  const close = () => run(async () => {
    const { data } = await api.post<ShiftReport>('/shifts/current/close', { counted_cash_cents: cents ?? 0 })
    onChange(null); setClosed(data)
  })

  return (
    <>
      {shift ? (
        <div className="flex flex-wrap items-center gap-3 text-sm bg-white dark:bg-gray-800 border dark:border-gray-700 rounded px-4 py-2">
          <span className="w-2 h-2 rounded-full bg-green-500" />
          <span className="font-semibold">Caja abierta</span>
          <span className="text-gray-500">Efectivo esperado <span className="text-gray-900 dark:text-white font-semibold">{formatMXN(shift.expected_cash_cents)}</span></span>
          <span className="text-gray-500">{shift.sales_count} ventas · {formatMXN(shift.sales_total_cents)}</span>
          <span className="ml-auto flex gap-2">
            <button onClick={() => setDialog('move')} className="text-indigo-600 hover:underline">Entrada / salida</button>
            <button onClick={() => setDialog('close')} className="text-indigo-600 hover:underline">Cerrar caja</button>
          </span>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-3 text-sm bg-amber-50 border border-amber-200 rounded px-4 py-2">
          <span className="font-semibold text-amber-700">Caja cerrada</span>
          <span className="text-gray-500">Puedes cobrar con tarjeta o transferencia; para efectivo abre la caja.</span>
          <button onClick={() => setDialog('open')} className={`${btn} ml-auto`}>Abrir caja</button>
        </div>
      )}

      {dialog === 'open' && (
        <Modal title="Abrir caja" onClose={() => setDialog(null)}>
          <label className="text-xs text-gray-500">Fondo inicial (efectivo en el cajón)</label>
          <input autoFocus inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)} placeholder="$0" className={`${field} mt-1 text-lg`}
                 onKeyDown={e => e.key === 'Enter' && openShift()} />
          <button disabled={busy} onClick={openShift} className={`${btn} w-full mt-4`}>Abrir caja</button>
        </Modal>
      )}
      {dialog === 'move' && shift && (
        <Modal title="Movimiento de efectivo" onClose={() => setDialog(null)}>
          <div className="flex gap-2 mb-3">
            {(['out', 'in'] as const).map(d => (
              <button key={d} onClick={() => setDirection(d)} className={`flex-1 py-2 rounded text-sm border dark:border-gray-700 ${direction === d ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>
                {d === 'out' ? 'Salida (pago, compra)' : 'Entrada (cambio)'}
              </button>
            ))}
          </div>
          <input autoFocus inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)} placeholder="Monto" className={field} />
          <input value={reason} onChange={e => setReason(e.target.value)} placeholder="Motivo (ej. pago a proveedor)" className={`${field} mt-2`} />
          <button disabled={busy || !cents || !reason.trim()} onClick={move} className={`${btn} w-full mt-4`}>Registrar</button>
        </Modal>
      )}
      {dialog === 'close' && shift && (
        <Modal title="Cerrar caja" onClose={() => setDialog(null)}>
          <dl className="text-sm space-y-1 mb-4">
            <Row k="Fondo inicial" v={formatMXN(shift.opening_cash_cents)} />
            <Row k="Ventas en efectivo" v={formatMXN(shift.cash.sales_cents)} />
            <Row k="Reembolsos en efectivo" v={`−${formatMXN(shift.cash.refunds_cents)}`} />
            <Row k="Entradas / salidas" v={formatMXN(shift.cash.movements_cents)} />
            <Row k="Efectivo esperado" v={formatMXN(shift.expected_cash_cents)} strong />
          </dl>
          <label className="text-xs text-gray-500">Efectivo contado</label>
          <input autoFocus inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)} placeholder="$0" className={`${field} mt-1 text-lg`} />
          {cents !== null && (
            <p className={`text-sm mt-2 ${cents - shift.expected_cash_cents === 0 ? 'text-green-700' : 'text-amber-700'}`}>
              Diferencia: {formatMXN(cents - shift.expected_cash_cents)}
            </p>
          )}
          <button disabled={busy || cents === null} onClick={close} className={`${btn} w-full mt-4`}>Cerrar caja</button>
        </Modal>
      )}
      {closed && <ShiftSummary report={closed} onClose={() => setClosed(null)} />}
    </>
  )
}

function Row({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return <div className={`flex justify-between ${strong ? 'font-bold border-t dark:border-gray-700 pt-1' : ''}`}><dt>{k}</dt><dd>{v}</dd></div>
}

export function ShiftSummary({ report, onClose }: { report: ShiftReport; onClose: () => void }) {
  return (
    <Modal title={`Corte de caja #${report.id}`} onClose={onClose}>
      <dl className="text-sm space-y-1">
        <Row k="Ventas" v={`${report.sales_count} · ${formatMXN(report.sales_total_cents)}`} />
        {Object.entries(report.by_method_cents).map(([m, c]) => <Row key={m} k={`  ${methodLabel(m)}`} v={formatMXN(c)} />)}
        {report.refunds.map(r => <Row key={r.method} k={`Devoluciones (${methodLabel(r.method)})`} v={`−${formatMXN(r.total_cents)}`} />)}
        <Row k="Anuladas" v={String(report.voided_count)} />
        <Row k="Efectivo esperado" v={formatMXN(report.expected_cash_cents)} />
        <Row k="Efectivo contado" v={formatMXN(report.counted_cash_cents)} />
        <Row k="Diferencia" v={formatMXN(report.difference_cents)} strong />
      </dl>
      <button onClick={() => window.print()} className="mt-4 text-sm text-indigo-600 hover:underline">Imprimir</button>
    </Modal>
  )
}
