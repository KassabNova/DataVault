// Cash drawer shifts (E1 task 10, R9): the open shift with its controls, and
// past "cortes de caja" with expected vs counted cash.
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { Modal, ShiftBar, type ShiftReport } from '../pos/ShiftBar'
import { methodLabel } from '../pos/util'
import { utc } from '../pos/util'

interface ShiftRow {
  id: number; status: string; opened_at: string | null; closed_at: string | null; opened_by_name: string | null
  closed_by_name: string | null; opening_cash_cents: number; counted_cash_cents: number | null
  expected_cash_cents: number | null; difference_cents: number | null; sales_count: number; sales_total_cents: number
}
type Report = Omit<ShiftReport, 'movements'> & { closed_at: string | null; opened_by_name: string | null; closed_by_name: string | null; tax_cents: number; notes: string | null
  movements: (ShiftReport['movements'][number] & { staff_name: string | null })[] }

const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
const TIME = new Intl.DateTimeFormat('es-MX', { timeStyle: 'short' })
const fmt = (iso: string | null, f = WHEN) => (iso ? f.format(utc(iso)) : '—')
const diffTone = (d: number | null) => (d === null ? '' : d === 0 ? 'text-green-400' : Math.abs(d) <= 2000 ? 'text-amber-400' : 'text-red-400')

export default function Shifts() {
  const [current, setCurrent] = useState<ShiftReport | null>(null)
  const [rows, setRows] = useState<ShiftRow[]>([])
  const [open, setOpen] = useState<number | null>(null)
  const [cats, setCats] = useState<Record<string, string>>({})

  const load = useCallback(() => {
    api.get('/shifts/current').then(r => setCurrent(r.data.shift)).catch(() => {})
    api.get('/shifts', { params: { limit: 60 } }).then(r => setRows(r.data)).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    api.get<{ id: string; name: string }[]>('/sku-categories').then(r => setCats(Object.fromEntries(r.data.map(c => [c.id, c.name])))).catch(() => {})
  }, [])

  return (
    <div className="p-6">
      <div className="flex items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Cortes de caja</h1>
        {current && <button onClick={() => setOpen(current.id)} className="text-sm text-indigo-400 hover:underline">Ver turno abierto</button>}
      </div>
      <ShiftBar shift={current} onChange={() => load()} />
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto mt-4">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase">
            <th className="p-3">Turno</th><th className="p-3">Abrió</th><th className="p-3">Cerró</th>
            <th className="p-3 text-right">Ventas</th><th className="p-3 text-right">Fondo</th><th className="p-3 text-right">Esperado</th>
            <th className="p-3 text-right">Contado</th><th className="p-3 text-right">Diferencia</th>
          </tr></thead>
          <tbody>
            {rows.map(s => (
              <tr key={s.id} onClick={() => setOpen(s.id)} className="border-t dark:border-gray-700 hover:bg-gray-50 cursor-pointer">
                <td className="p-3 font-semibold">#{s.id}{s.status === 'open' && <span className="ml-2 text-xs bg-green-500/20 text-green-300 rounded px-1.5">abierto</span>}</td>
                <td className="p-3">{fmt(s.opened_at)}<div className="text-xs text-gray-500">{s.opened_by_name}</div></td>
                <td className="p-3">{s.closed_at ? fmt(s.closed_at, TIME) : '—'}<div className="text-xs text-gray-500">{s.closed_by_name}</div></td>
                <td className="p-3 text-right">{s.sales_count} · {formatMXN(s.sales_total_cents)}</td>
                <td className="p-3 text-right">{formatMXN(s.opening_cash_cents)}</td>
                <td className="p-3 text-right">{formatMXN(s.expected_cash_cents)}</td>
                <td className="p-3 text-right">{formatMXN(s.counted_cash_cents)}</td>
                <td className={`p-3 text-right font-semibold ${diffTone(s.difference_cents)}`}>{s.difference_cents === null ? '—' : formatMXN(s.difference_cents)}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={8} className="p-6 text-center text-gray-500">Todavía no hay turnos. Abre la caja para empezar.</td></tr>}
          </tbody>
        </table>
      </div>
      {open !== null && <ShiftDetail id={open} cats={cats} onClose={() => setOpen(null)} />}
    </div>
  )
}

function Row({ k, v, strong, tone }: { k: string; v: string; strong?: boolean; tone?: string }) {
  return <div className={`flex justify-between ${strong ? 'font-bold border-t dark:border-gray-700 pt-1 mt-1' : ''} ${tone ?? ''}`}><dt>{k}</dt><dd>{v}</dd></div>
}

function ShiftDetail({ id, cats, onClose }: { id: number; cats: Record<string, string>; onClose: () => void }) {
  const [r, setR] = useState<Report | null>(null)
  useEffect(() => { api.get<Report>(`/shifts/${id}`).then(x => setR(x.data)) }, [id])
  if (!r) return <Modal title={`Turno #${id}`} onClose={onClose}><p className="text-sm text-gray-500">Cargando…</p></Modal>
  const closed = r.status === 'closed'
  return (
    <Modal title={`${closed ? 'Corte de caja' : 'Turno abierto'} #${r.id}`} onClose={onClose} wide>
      <p className="text-sm text-gray-500 mb-4">
        Abrió {r.opened_by_name ?? '—'} · {fmt(r.opened_at)}{closed && <> · cerró {r.closed_by_name ?? '—'} · {fmt(r.closed_at)}</>}
      </p>
      <div className="grid md:grid-cols-2 gap-6 text-sm">
        <section>
          <h4 className="text-xs uppercase text-gray-500 mb-1">Ventas</h4>
          <dl className="space-y-0.5">
            <Row k={`${r.sales_count} tickets`} v={formatMXN(r.sales_total_cents)} />
            {Object.entries(r.by_method_cents).map(([m, c]) => <Row key={m} k={methodLabel(m)} v={formatMXN(c)} />)}
            {r.refunds.map(x => <Row key={x.method} k={`Devoluciones ${methodLabel(x.method).toLowerCase()} (${x.count})`} v={`−${formatMXN(x.total_cents)}`} tone="text-amber-400" />)}
            <Row k="IVA" v={formatMXN(r.tax_cents)} />
            <Row k="Anuladas" v={String(r.voided_count)} />
          </dl>
          <h4 className="text-xs uppercase text-gray-500 mt-4 mb-1">Por categoría</h4>
          <dl className="space-y-0.5">
            {Object.entries(r.by_category_cents).sort((a, b) => b[1] - a[1]).map(([c, v]) => <Row key={c} k={cats[c] ?? c} v={formatMXN(v)} />)}
            {Object.keys(r.by_category_cents).length === 0 && <p className="text-gray-500">—</p>}
          </dl>
        </section>
        <section>
          <h4 className="text-xs uppercase text-gray-500 mb-1">Efectivo</h4>
          <dl className="space-y-0.5">
            <Row k="Fondo inicial" v={formatMXN(r.opening_cash_cents)} />
            <Row k="+ Ventas en efectivo" v={formatMXN(r.cash.sales_cents)} />
            <Row k="− Devoluciones en efectivo" v={formatMXN(r.cash.refunds_cents)} />
            <Row k="± Entradas y salidas" v={formatMXN(r.cash.movements_cents)} />
            <Row k="Esperado" v={formatMXN(r.expected_cash_cents)} strong />
            {closed && <Row k="Contado" v={formatMXN(r.counted_cash_cents)} />}
            {closed && <Row k="Diferencia" v={formatMXN(r.difference_cents)} strong tone={diffTone(r.difference_cents)} />}
          </dl>
          {r.movements.length > 0 && (
            <>
              <h4 className="text-xs uppercase text-gray-500 mt-4 mb-1">Entradas y salidas</h4>
              {r.movements.map(m => (
                <div key={m.id} className="flex justify-between gap-2 border-t dark:border-gray-700 py-1">
                  <span>{fmt(m.created_at, TIME)} · {m.reason}<span className="text-xs text-gray-500"> {m.staff_name}</span></span>
                  <span className={m.amount_cents < 0 ? 'text-red-400' : 'text-green-400'}>{formatMXN(m.amount_cents)}</span>
                </div>
              ))}
            </>
          )}
          {r.notes && <p className="mt-3 text-gray-500 whitespace-pre-line">{r.notes}</p>}
        </section>
      </div>
      <div className="flex gap-3 mt-5">
        <Link to={`/sales/history?turno=${r.id}`} className="text-sm text-indigo-400 hover:underline">Ver las ventas del turno</Link>
      </div>
    </Modal>
  )
}
