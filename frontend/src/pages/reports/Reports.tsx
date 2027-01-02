// Sales report (E1 task 11, R13): any range of days, with returns, IVA by
// rate, payment methods, categories, games and margin; CSV download. Owner only.
import Analytics from './Analytics'
import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { useGames } from '../../services/games'
import { errorText, methodLabel } from '../pos/util'
import Liability from './Liability'

interface Group { id: string | null; name?: string; units: number; total_cents: number; returned_cents: number; net_cents: number; cost_cents: number; margin_cents: number; margin_pct: number | null }
interface Report {
  from: string; to: string; sales_count: number; voided_count: number; gross_cents: number; discount_cents: number
  returns_count: number; returns_cents: number; net_total_cents: number; net_before_tax_cents: number; tax_cents: number
  average_ticket_cents: number; margin: { cost_cents: number; margin_cents: number; margin_pct: number | null; coverage_pct: number | null }
  by_method_cents: Record<string, number>; refunds_by_method_cents: Record<string, number>
  mercadopago?: { payments: number; paid_cents: number; refunded_cents: number; fee_cents: number; fee_unknown: number }
  tax_by_rate: { rate_bp: number; total_cents: number; net_cents: number; tax_cents: number }[]
  by_category: Group[]; by_game: Group[]; by_day: { date: string; sales_count: number; total_cents: number; returns_cents: number; net_cents: number }[]
}

const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const parse = (s: string) => new Date(`${s}T12:00:00`)
const DAY = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', month: 'short' })

function presets(today: string): { id: string; label: string; start: string; end: string }[] {
  const t = parse(today)
  const shift = (n: number) => { const d = new Date(t); d.setDate(d.getDate() + n); return iso(d) }
  const monday = shift(-((t.getDay() + 6) % 7))
  const first = iso(new Date(t.getFullYear(), t.getMonth(), 1))
  const prevFirst = iso(new Date(t.getFullYear(), t.getMonth() - 1, 1))
  const prevLast = iso(new Date(t.getFullYear(), t.getMonth(), 0))
  return [
    { id: 'today', label: 'Hoy', start: today, end: today }, { id: 'yesterday', label: 'Ayer', start: shift(-1), end: shift(-1) },
    { id: 'week', label: 'Esta semana', start: monday, end: today }, { id: 'month', label: 'Este mes', start: first, end: today },
    { id: 'prev', label: 'Mes pasado', start: prevFirst, end: prevLast }, { id: '30', label: 'Últimos 30 días', start: shift(-29), end: today },
  ]
}

export default function Reports() {
  const games = useGames()
  const [today, setToday] = useState<string | null>(null)
  const [range, setRange] = useState<{ start: string; end: string } | null>(null)
  const [rep, setRep] = useState<Report | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.get<Report>('/admin/reports/sales').then(r => { setToday(r.data.to); setRange({ start: r.data.from, end: r.data.to }); setRep(r.data) })
      .catch(e => setError(errorText(e)))
  }, [])
  useEffect(() => {
    if (!range) return
    api.get<Report>('/admin/reports/sales', { params: range }).then(r => { setRep(r.data); setError(null) }).catch(e => setError(errorText(e)))
  }, [range])

  const gameName = (id: string | null) => (id ? games.find(g => g.id === id)?.label ?? id : 'Sin juego')
  const maxDay = Math.max(1, ...(rep?.by_day.map(d => d.total_cents) ?? [1]))
  return (
    <div className="p-6">
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Reportes</h1>
        {today && presets(today).map(p => (
          <button key={p.id} onClick={() => setRange({ start: p.start, end: p.end })}
                  className={`px-3 py-1.5 rounded text-sm border dark:border-gray-700 ${range?.start === p.start && range?.end === p.end ? 'bg-indigo-600 border-indigo-600 text-white' : ''}`}>{p.label}</button>
        ))}
        {range && (
          <>
            <input type="date" value={range.start} onChange={e => e.target.value && setRange(r => ({ ...r!, start: e.target.value }))} className={field} />
            <span className="text-gray-500">a</span>
            <input type="date" value={range.end} onChange={e => e.target.value && setRange(r => ({ ...r!, end: e.target.value }))} className={field} />
            <a href={`/api/v1/admin/reports/sales.csv?start=${range.start}&end=${range.end}`} className="text-sm text-indigo-400 hover:underline ml-2">Descargar CSV</a>
          </>
        )}
      </div>
      {error && <p className="text-red-400 text-sm mb-3">{error}</p>}
      {!rep ? <p className="text-gray-500">Cargando…</p> : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mb-6 text-sm">
            <Stat k="Ventas" v={formatMXN(rep.gross_cents)} sub={`${rep.sales_count} tickets · promedio ${formatMXN(rep.average_ticket_cents)}`} />
            <Stat k="Devoluciones" v={rep.returns_count ? `−${formatMXN(rep.returns_cents)}` : '—'} sub={`${rep.returns_count} · ${rep.voided_count} anuladas`} />
            <Stat k="Neto" v={formatMXN(rep.net_total_cents)} sub={`${formatMXN(rep.net_before_tax_cents)} sin IVA · IVA ${formatMXN(rep.tax_cents)}`} strong />
            <Stat k="Margen" v={rep.margin.margin_pct !== null ? `${formatMXN(rep.margin.margin_cents)} · ${rep.margin.margin_pct} %` : '—'}
                  sub={rep.margin.coverage_pct !== null ? `sobre ${rep.margin.coverage_pct} % de la venta con costo conocido` : 'sin costos registrados'} />
          </div>

          <div className="grid lg:grid-cols-2 gap-6 mb-6">
            <Panel title="Formas de pago">
              <table className="w-full text-sm">
                <thead><tr className="text-xs text-gray-500 text-right"><th className="text-left py-1"></th><th>Cobrado</th><th>Reembolsado</th></tr></thead>
                <tbody>
                  {[...new Set([...Object.keys(rep.by_method_cents), ...Object.keys(rep.refunds_by_method_cents)])].map(m => (
                    <tr key={m} className="border-t dark:border-gray-700 text-right">
                      <td className="text-left py-1.5">{methodLabel(m)}</td><td>{formatMXN(rep.by_method_cents[m] ?? 0)}</td>
                      <td className="text-amber-400">{rep.refunds_by_method_cents[m] ? `−${formatMXN(rep.refunds_by_method_cents[m])}` : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
            {rep.mercadopago && rep.mercadopago.payments > 0 && (
              <Panel title="Pagos en línea (Mercado Pago)">
                <table className="w-full text-sm"><tbody>
                  <tr className="text-right"><td className="text-left py-1.5">Pagos aprobados</td><td>{rep.mercadopago.payments} · {formatMXN(rep.mercadopago.paid_cents)}</td></tr>
                  <tr className="border-t dark:border-gray-700 text-right"><td className="text-left py-1.5">Comisiones de Mercado Pago</td><td className="text-amber-400">−{formatMXN(rep.mercadopago.fee_cents)}{rep.mercadopago.paid_cents ? ` (${(100 * rep.mercadopago.fee_cents / rep.mercadopago.paid_cents).toFixed(1)} %)` : ''}</td></tr>
                  <tr className="border-t dark:border-gray-700 text-right"><td className="text-left py-1.5">Reembolsado</td><td>{rep.mercadopago.refunded_cents ? `−${formatMXN(rep.mercadopago.refunded_cents)}` : '—'}</td></tr>
                  <tr className="border-t dark:border-gray-700 text-right font-semibold"><td className="text-left py-1.5">Te queda</td><td>{formatMXN(rep.mercadopago.paid_cents - rep.mercadopago.fee_cents - rep.mercadopago.refunded_cents)}</td></tr>
                </tbody></table>
                {rep.mercadopago.fee_unknown > 0 && <p className="text-xs text-gray-500 mt-2">{rep.mercadopago.fee_unknown} pago(s) sin comisión todavía; se completa cada 30 min.</p>}
              </Panel>
            )}
            <Panel title="IVA por tasa (ventas menos devoluciones)">
              <table className="w-full text-sm">
                <thead><tr className="text-xs text-gray-500 text-right"><th className="text-left py-1">Tasa</th><th>Base</th><th>IVA</th><th>Total</th></tr></thead>
                <tbody>
                  {rep.tax_by_rate.map(t => (
                    <tr key={t.rate_bp} className="border-t dark:border-gray-700 text-right">
                      <td className="text-left py-1.5">{t.rate_bp / 100} %</td><td>{formatMXN(t.net_cents)}</td><td>{formatMXN(t.tax_cents)}</td><td>{formatMXN(t.total_cents)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          </div>

          <div className="grid lg:grid-cols-2 gap-6 mb-6">
            <Panel title="Por categoría"><GroupTable rows={rep.by_category} name={g => g.name ?? g.id ?? '—'} /></Panel>
            <Panel title="Por juego"><GroupTable rows={rep.by_game} name={g => gameName(g.id)} /></Panel>
          </div>

          {rep.by_day.length > 1 && (
            <Panel title="Por día">
              <div className="space-y-1 text-sm">
                {rep.by_day.map(d => (
                  <div key={d.date} className="flex items-center gap-3">
                    <span className="w-28 text-gray-500">{DAY.format(parse(d.date))}</span>
                    <div className="flex-1 bg-gray-100 dark:bg-gray-900 rounded h-4 overflow-hidden">
                      <div className="h-full bg-indigo-600" style={{ width: `${(100 * d.total_cents) / maxDay}%` }} />
                    </div>
                    <span className="w-28 text-right tabular-nums">{formatMXN(d.net_cents)}</span>
                    <span className="w-16 text-right text-xs text-gray-500">{d.sales_count} tk</span>
                  </div>
                ))}
              </div>
            </Panel>
          )}
        </>
      )}
      {range && <Analytics range={range} />}
      <Liability />
    </div>
  )
}

function Stat({ k, v, sub, strong }: { k: string; v: string; sub?: string; strong?: boolean }) {
  return (
    <div className="bg-white dark:bg-gray-800 rounded p-3">
      <div className="text-xs text-gray-500">{k}</div>
      <div className={strong ? 'font-bold text-xl' : 'font-semibold text-lg'}>{v}</div>
      {sub && <div className="text-[11px] text-gray-500 mt-0.5">{sub}</div>}
    </div>
  )
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="bg-white dark:bg-gray-800 rounded p-4"><h2 className="text-xs font-semibold text-gray-500 uppercase mb-2">{title}</h2>{children}</section>
}

function GroupTable({ rows, name }: { rows: Group[]; name: (g: Group) => string }) {
  if (!rows.length) return <p className="text-sm text-gray-500">Sin ventas.</p>
  return (
    <table className="w-full text-sm">
      <thead><tr className="text-xs text-gray-500 text-right"><th className="text-left py-1"></th><th>Unid.</th><th>Venta</th><th>Neto s/IVA</th><th>Margen</th></tr></thead>
      <tbody>
        {rows.map(g => (
          <tr key={g.id ?? 'none'} className="border-t dark:border-gray-700 text-right">
            <td className="text-left py-1.5">{name(g)}</td>
            <td>{g.units}{g.returned_cents > 0 && <span className="text-xs text-amber-400"> (−{formatMXN(g.returned_cents)})</span>}</td>
            <td>{formatMXN(g.total_cents)}</td><td>{formatMXN(g.net_cents)}</td>
            <td className={g.margin_pct === null ? 'text-gray-500' : g.margin_pct < 15 ? 'text-amber-400' : 'text-green-400'}>{g.margin_pct === null ? '—' : `${g.margin_pct} %`}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
