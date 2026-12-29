// What the store owes in store credit and points (E2 R10). Owner only.
import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'

interface Totals { credit: { outstanding_cents: number; customers: number; negative_cents: number }; points: { outstanding_cents: number; customers: number; negative_cents: number }; total_cents: number }
interface Account { opening_cents: number; issued: Record<string, number>; used: Record<string, number>; adjustments_cents: number; closing_cents: number }
interface Roll { month: string; credit: Account; points: Account }

const LABEL: Record<string, string> = {
  trade_in: 'Compras de cartas', refund: 'Reembolsos', tournament_prize: 'Premios de torneo', sale_payment: 'Pagos en tienda',
  void_reversal: 'Anulaciones', return: 'Devoluciones', sale_earn: 'Compras', cash_bonus: 'Bono efectivo', redeem: 'Canjes',
  tournament_attendance: 'Torneos', birthday: 'Cumpleaños',
}
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'

export default function Liability() {
  const [t, setT] = useState<Totals | null>(null)
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7))
  const [roll, setRoll] = useState<Roll | null>(null)
  useEffect(() => { api.get<Totals>('/admin/reports/liability').then(r => setT(r.data)).catch(() => {}) }, [])
  useEffect(() => { api.get<Roll>('/admin/reports/liability/rollforward', { params: { month } }).then(r => setRoll(r.data)).catch(() => setRoll(null)) }, [month])
  if (!t) return null
  return (
    <section className="bg-white dark:bg-gray-800 rounded p-4 mt-6">
      <div className="flex flex-wrap items-center gap-3 mb-3">
        <h2 className="text-xs font-semibold text-gray-500 uppercase mr-auto">Lealtad: lo que la tienda debe</h2>
        <input type="month" value={month} onChange={e => e.target.value && setMonth(e.target.value)} className={field} />
        <a href={`/api/v1/admin/reports/liability/rollforward.csv?month=${month}`} className="text-sm text-indigo-400 hover:underline">Descargar CSV</a>
      </div>
      <div className="grid sm:grid-cols-3 gap-2 mb-4 text-sm">
        <div className="rounded p-3 bg-gray-50 dark:bg-gray-900"><div className="text-xs text-gray-500">Crédito de tienda</div><div className="text-lg font-semibold">{formatMXN(t.credit.outstanding_cents)}</div><div className="text-xs text-gray-500">{t.credit.customers} clientes</div></div>
        <div className="rounded p-3 bg-gray-50 dark:bg-gray-900"><div className="text-xs text-gray-500">Puntos ($1 c/u)</div><div className="text-lg font-semibold">{formatMXN(t.points.outstanding_cents)}</div><div className="text-xs text-gray-500">{t.points.customers} clientes{t.points.negative_cents < 0 && ` · ${formatMXN(t.points.negative_cents)} en negativo`}</div></div>
        <div className="rounded p-3 bg-gray-50 dark:bg-gray-900"><div className="text-xs text-gray-500">Total</div><div className="text-xl font-bold">{formatMXN(t.total_cents)}</div><div className="text-xs text-gray-500">no vencen</div></div>
      </div>
      {roll && (
        <div className="grid md:grid-cols-2 gap-6 text-sm">
          {(['credit', 'points'] as const).map(k => {
            const a = roll[k]
            return (
              <dl key={k} className="space-y-0.5">
                <dt className="font-semibold mb-1">{k === 'credit' ? 'Crédito de tienda' : 'Puntos'} · {roll.month}</dt>
                <Row k="Saldo inicial" v={a.opening_cents} />
                {Object.entries(a.issued).map(([r, v]) => <Row key={r} k={`+ ${LABEL[r] ?? r}`} v={v} />)}
                {Object.entries(a.used).map(([r, v]) => <Row key={r} k={`− ${LABEL[r] ?? r}`} v={v} />)}
                {a.adjustments_cents !== 0 && <Row k="± Ajustes" v={a.adjustments_cents} />}
                <Row k="Saldo final" v={a.closing_cents} strong />
              </dl>
            )
          })}
        </div>
      )}
    </section>
  )
}

function Row({ k, v, strong }: { k: string; v: number; strong?: boolean }) {
  return <div className={`flex justify-between ${strong ? 'font-bold border-t dark:border-gray-700 pt-1' : ''}`}><span>{k}</span><span className={v < 0 ? 'text-red-400' : ''}>{formatMXN(v)}</span></div>
}
