// Payment (E1 R6): one or more payments; cash shows change; completes the sale.
import { useState } from 'react'
import { formatMXN, parseMXN } from '../../services/money'
import { balance, type PaymentDraft } from './cart'
import { Modal } from './ShiftBar'
import { methodLabel } from './util'

const METHODS: PaymentDraft['method'][] = ['cash', 'card', 'transfer', 'store_credit']

/** Cash quick amounts: exact, next $50/$100/$500 bills above the amount. */
function quickCash(amount: number) {
  const out = new Set<number>([amount])
  for (const step of [5000, 10000, 20000, 50000, 100000]) out.add(Math.ceil(amount / step) * step)
  return [...out].filter(v => v >= amount).sort((a, b) => a - b).slice(0, 5)
}

export function PaymentDialog({ total, shiftOpen, busy, onPay, onClose, creditCents = 0 }: {
  total: number; shiftOpen: boolean; busy: boolean; creditCents?: number
  onPay: (payments: PaymentDraft[]) => void; onClose: () => void
}) {
  const [payments, setPayments] = useState<PaymentDraft[]>([])
  const [method, setMethod] = useState<PaymentDraft['method']>(shiftOpen ? 'cash' : 'card')
  const [amount, setAmount] = useState('')
  const [tendered, setTendered] = useState('')
  const [reference, setReference] = useState('')
  const { remaining, change } = balance(total, payments)
  const creditLeft = creditCents - payments.filter(p => p.method === 'store_credit').reduce((s, p) => s + p.amount_cents, 0)
  const methods = METHODS.filter(m => m !== 'store_credit' || creditCents > 0)

  const add = (override?: Partial<PaymentDraft>) => {
    const amt = Math.min(override?.amount_cents ?? parseMXN(amount) ?? remaining, method === 'store_credit' ? creditLeft : Infinity)
    if (amt <= 0) return
    const applied = Math.min(amt, remaining)
    const tend = method === 'cash' ? (override?.tendered_cents ?? (parseMXN(tendered) ?? amt)) : null
    const next = [...payments, { method, amount_cents: applied, tendered_cents: tend && tend >= applied ? tend : null, reference: reference.trim() || undefined }]
    setPayments(next); setAmount(''); setTendered(''); setReference('')
    if (balance(total, next).remaining === 0) setTimeout(() => onPay(next), 0)
  }

  const field = 'w-full bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2'
  return (
    <Modal title="Cobrar" onClose={onClose}>
      <div className="text-center mb-4">
        <p className="text-xs text-gray-500 uppercase">{payments.length ? 'Falta por cobrar' : 'Total'}</p>
        <p className="text-4xl font-bold">{formatMXN(remaining)}</p>
        {payments.length > 0 && <p className="text-xs text-gray-500">de {formatMXN(total)}</p>}
      </div>
      {payments.length > 0 && (
        <ul className="text-sm mb-4 space-y-1">
          {payments.map((p, i) => (
            <li key={i} className="flex justify-between">
              <span>{methodLabel(p.method)}{p.reference ? ` · ${p.reference}` : ''}</span>
              <span>{formatMXN(p.amount_cents)} <button onClick={() => setPayments(payments.filter((_, j) => j !== i))} className="text-gray-400 ml-2">✕</button></span>
            </li>
          ))}
          {change > 0 && <li className="flex justify-between font-semibold text-green-700"><span>Cambio</span><span>{formatMXN(change)}</span></li>}
        </ul>
      )}
      {remaining > 0 && (
        <>
          <div className={`grid ${methods.length === 4 ? 'grid-cols-4' : 'grid-cols-3'} gap-2 mb-3`}>
            {methods.map(m => (
              <button key={m} disabled={m === 'cash' && !shiftOpen} onClick={() => setMethod(m)}
                      title={m === 'cash' && !shiftOpen ? 'Abre la caja para cobrar en efectivo' : undefined}
                      className={`py-3 rounded border dark:border-gray-700 font-semibold disabled:opacity-40 ${method === m ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>
                {methodLabel(m)}
              </button>
            ))}
          </div>
          {method === 'cash' ? (
            <>
              <p className="text-xs text-gray-500 mb-1">Recibido</p>
              <div className="flex flex-wrap gap-2 mb-2">
                {quickCash(remaining).map(v => (
                  <button key={v} onClick={() => add({ amount_cents: remaining, tendered_cents: v })}
                          className="px-3 py-2 rounded border dark:border-gray-700 hover:border-indigo-500 text-sm">{formatMXN(v, { round: v % 100 === 0 })}</button>
                ))}
              </div>
              <div className="flex gap-2">
                <input autoFocus inputMode="decimal" value={tendered} onChange={e => setTendered(e.target.value)} placeholder="Otro monto recibido"
                       onKeyDown={e => e.key === 'Enter' && add({ amount_cents: Math.min(parseMXN(tendered) ?? remaining, remaining) })} className={field} />
                <button disabled={busy} onClick={() => add({ amount_cents: Math.min(parseMXN(tendered) ?? remaining, remaining) })}
                        className="bg-indigo-600 text-white rounded px-4 font-semibold">OK</button>
              </div>
              {parseMXN(tendered) !== null && parseMXN(tendered)! > remaining && (
                <p className="text-sm text-green-700 mt-1">Cambio: {formatMXN(parseMXN(tendered)! - remaining)}</p>
              )}
            </>
          ) : (
            <div className="space-y-2">
              {method === 'store_credit' && <p className="text-xs text-gray-500">Crédito disponible: {formatMXN(creditLeft)}</p>}
              <input inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)}
                     placeholder={`Monto (${formatMXN(method === 'store_credit' ? Math.min(remaining, creditLeft) : remaining)})`} className={field} />
              {method !== 'store_credit' && <input value={reference} onChange={e => setReference(e.target.value)}
                     placeholder={method === 'card' ? 'Últimos 4 dígitos (opcional)' : 'Referencia (opcional)'} className={field} />}
              <button disabled={busy} onClick={() => add()} className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded py-3">
                Cobrar {formatMXN(Math.min(parseMXN(amount) ?? remaining, method === 'store_credit' ? creditLeft : Infinity))} con {methodLabel(method).toLowerCase()}
              </button>
            </div>
          )}
          {payments.length === 0 && <p className="text-xs text-gray-500 mt-3">Para pago dividido, cobra una parte con un método y el resto con otro.</p>}
        </>
      )}
      {remaining === 0 && (
        <button disabled={busy} onClick={() => onPay(payments)} className="w-full bg-green-600 hover:bg-green-700 text-white font-semibold rounded py-3">
          {busy ? 'Registrando…' : 'Completar venta'}
        </button>
      )}
    </Modal>
  )
}
