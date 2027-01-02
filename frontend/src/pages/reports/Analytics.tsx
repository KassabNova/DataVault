// E23 sales analytics (owner): best sellers and channels, stock without sales, stock value over time, buylist
// turnover and customers. Shares the date range of the Reportes page; every table downloads as CSV.
import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { useGames } from '../../services/games'
import { PriceChart } from '../../components/PriceChart'

type Range = { start: string; end: string }
interface Top { name: string; category_id: string; game_id: string | null; game_name: string | null; category_name: string; units: number; total_cents: number; margin_cents: number | null }
interface Channel { tickets: number; units: number; total_cents: number; margin_cents: number; margin_pct: number | null }
interface Dead { sku_id: number; code: string; name: string; category_id: string; category_name: string; game_id: string | null; game_name: string | null; quantity: number; days: number; last_sale: string | null; cost_cents: number | null; shelf_cents: number }
interface StockVal { series: { day: string; units: number; cost_cents: number; shelf_cents: number }[]
  now: { game_id: string | null; category_id: string; game_name: string | null; category_name: string; units: number; cost_cents: number; uncosted_units: number; shelf_cents: number }[]
  total: { units: number; cost_cents: number; uncosted_units: number; shelf_cents: number } }
interface Buy { trade_ins: number; units_bought: number; paid_by_method_cents: Record<string, number>; units_sold_again: number; sold_pct: number | null
  revenue_net_cents: number; cost_cents: number; profit_cents: number; avg_days_to_sell: number | null }
interface Cust { with_account: { customers: number; tickets: number; total_cents: number }; anonymous: { tickets: number; total_cents: number }
  new_customers: number; returning_customers: number; top: { customer_id: number; name: string | null; tickets: number; total_cents: number }[]
  liability: { total_cents: number; credit: { outstanding_cents: number }; points: { outstanding_cents: number } } }

const TABS: [string, string][] = [['top', 'Más vendidos'], ['dead', 'Sin venta'], ['value', 'Valor del inventario'], ['buy', 'Compras de cartas'], ['cust', 'Clientes']]
const th = 'text-xs text-gray-500 text-right'
const PAY: Record<string, string> = { cash: 'Efectivo', transfer: 'Transferencia', credit: 'Crédito de tienda' }

function Box({ title, csv, children }: { title: string; csv?: string; children: React.ReactNode }) {
  return (
    <section className="bg-white dark:bg-gray-800 rounded p-4">
      <div className="flex items-center mb-2"><h2 className="text-xs font-semibold text-gray-500 uppercase mr-auto">{title}</h2>
        {csv && <a href={csv} className="text-xs text-indigo-400 hover:underline">CSV</a>}</div>
      {children}
    </section>
  )
}

function TopTable({ rows, gameName }: { rows: Top[]; gameName: (g: string | null, n?: string | null) => string }) {
  if (!rows.length) return <p className="text-sm text-gray-500">Sin ventas.</p>
  return (
    <table className="w-full text-sm"><thead><tr className={th}><th className="text-left">Producto</th><th>Unid.</th><th>Venta</th><th>Margen</th></tr></thead>
      <tbody>{rows.map((r, i) => (
        <tr key={i} className="border-t dark:border-gray-700 text-right"><td className="text-left py-1.5">{r.name}<span className="block text-[11px] text-gray-500">{gameName(r.game_id, r.game_name)} · {r.category_name}</span></td>
          <td>{r.units}</td><td>{formatMXN(r.total_cents)}</td><td className="text-gray-500">{r.margin_cents == null ? '—' : formatMXN(r.margin_cents)}</td></tr>))}</tbody></table>
  )
}

export default function Analytics({ range }: { range: Range }) {
  const games = useGames()
  const gameName = (id: string | null, name?: string | null) => (id ? games.find(g => g.id === id)?.label ?? name ?? id : 'Sin juego')
  const [tab, setTab] = useState('top')
  const [days, setDays] = useState(90)
  const [game, setGame] = useState('')
  const [data, setData] = useState<Record<string, unknown>>({})
  const q = `start=${range.start}&end=${range.end}`
  useEffect(() => {
    const url = { top: `/admin/reports/analytics/top?${q}`, dead: `/admin/reports/analytics/dead-stock?days=${days}${game ? `&game=${game}` : ''}`,
      value: `/admin/reports/analytics/stock-value?days=180${game ? `&game=${game}` : ''}`, buy: `/admin/reports/analytics/buylist?${q}`,
      cust: `/admin/reports/analytics/customers?${q}` }[tab]!
    api.get(url).then(r => setData(d => ({ ...d, [tab]: r.data }))).catch(() => setData(d => ({ ...d, [tab]: null })))
  }, [tab, q, days, game])
  const d = data[tab]
  const base = '/api/v1/admin/reports/analytics'

  return (
    <div className="mt-8">
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <h2 className="text-xl font-bold mr-3">Análisis</h2>
        {TABS.map(([k, l]) => <button key={k} onClick={() => setTab(k)} className={`px-3 py-1.5 rounded text-sm border dark:border-gray-700 ${tab === k ? 'bg-indigo-600 border-indigo-600 text-white' : ''}`}>{l}</button>)}
        {(tab === 'dead' || tab === 'value') && <select value={game} onChange={e => setGame(e.target.value)} className="border dark:border-gray-700 dark:bg-gray-900 rounded px-2 py-1.5 text-sm">
          <option value="">Todos los juegos</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}</select>}
        {tab === 'dead' && <select value={days} onChange={e => setDays(Number(e.target.value))} className="border dark:border-gray-700 dark:bg-gray-900 rounded px-2 py-1.5 text-sm">
          {[30, 60, 90, 180, 365].map(n => <option key={n} value={n}>{n}+ días sin venta</option>)}</select>}
      </div>
      {d === undefined ? <p className="text-gray-500 text-sm">Cargando…</p> : d === null ? <p className="text-red-400 text-sm">No se pudo cargar.</p> : (
        <>
          {tab === 'top' && (() => { const r = d as { channels: Record<string, Channel>; top_products: Top[]; top_cards: Top[] }; return (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-2 text-sm">{(['tienda', 'en_linea'] as const).map(k => (
                <div key={k} className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">{k === 'tienda' ? 'En tienda' : 'En línea (pedidos)'}</div>
                  <div className="font-semibold text-lg">{formatMXN(r.channels[k].total_cents)}</div>
                  <div className="text-[11px] text-gray-500">{r.channels[k].tickets} tickets · {r.channels[k].units} unid. · margen {r.channels[k].margin_pct == null ? '—' : `${r.channels[k].margin_pct} %`}</div></div>))}</div>
              <div className="grid lg:grid-cols-2 gap-4">
                <Box title="Productos más vendidos" csv={`${base}/top?${q}&format=csv`}><TopTable rows={r.top_products} gameName={gameName} /></Box>
                <Box title="Cartas más vendidas"><TopTable rows={r.top_cards} gameName={gameName} /></Box>
              </div>
            </div>) })()}
          {tab === 'dead' && (() => { const r = d as { count: number; units: number; cost_cents: number; shelf_cents: number; items: Dead[] }; return (
            <Box title={`${r.count} productos · ${r.units} unidades sin venta en ${days}+ días · costo ${formatMXN(r.cost_cents)} · en anaquel ${formatMXN(r.shelf_cents)}`}
                 csv={`${base}/dead-stock?days=${days}${game ? `&game=${game}` : ''}&format=csv`}>
              {!r.items.length ? <p className="text-sm text-gray-500">Nada parado. 🎉</p> : (
                <table className="w-full text-sm"><thead><tr className={th}><th className="text-left">SKU</th><th>Exist.</th><th>Días</th><th>Última venta</th><th>Costo</th><th>Anaquel</th></tr></thead>
                  <tbody>{r.items.map(i => (
                    <tr key={i.sku_id} className="border-t dark:border-gray-700 text-right"><td className="text-left py-1.5">{i.name}<span className="block text-[11px] text-gray-500">{i.code} · {gameName(i.game_id, i.game_name)} · {i.category_name}</span></td>
                      <td>{i.quantity}</td><td className={i.days >= 180 ? 'text-red-400' : 'text-amber-400'}>{i.days}</td><td className="text-gray-500">{i.last_sale ?? 'nunca'}</td>
                      <td>{i.cost_cents == null ? '—' : formatMXN(i.cost_cents)}</td><td>{formatMXN(i.shelf_cents)}</td></tr>))}</tbody></table>)}
            </Box>) })()}
          {tab === 'value' && (() => { const r = d as StockVal; return (
            <div className="space-y-4">
              <div className="grid grid-cols-3 gap-2 text-sm">
                <div className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">Unidades</div><div className="font-semibold text-lg">{r.total.units.toLocaleString('es-MX')}</div></div>
                <div className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">A costo</div><div className="font-semibold text-lg">{formatMXN(r.total.cost_cents)}</div>
                  {r.total.uncosted_units > 0 && <div className="text-[11px] text-amber-400">{r.total.uncosted_units} unidades sin costo registrado</div>}</div>
                <div className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">A precio de anaquel</div><div className="font-semibold text-lg">{formatMXN(r.total.shelf_cents)}</div></div>
              </div>
              <Box title="Valor en anaquel por día (últimos 180 días)" csv={`${base}/stock-value?days=180${game ? `&game=${game}` : ''}&format=csv`}>
                {r.series.length < 2 ? <p className="text-sm text-gray-500">Se guarda una foto cada noche; la gráfica aparece desde el segundo día.</p>
                  : <PriceChart points={r.series.map(s => ({ day: s.day, usd_cents: s.shelf_cents }))} rate={1} today={r.series[r.series.length - 1].day} pesos />}
              </Box>
              <Box title="Por juego y categoría (ahora)" csv={`${base}/stock-value${game ? `?game=${game}&` : '?'}format=csv-now`}>
                <table className="w-full text-sm"><thead><tr className={th}><th className="text-left">Juego · categoría</th><th>Unid.</th><th>Costo</th><th>Anaquel</th></tr></thead>
                  <tbody>{r.now.map((n, i) => (
                    <tr key={i} className="border-t dark:border-gray-700 text-right"><td className="text-left py-1.5">{gameName(n.game_id, n.game_name)} · {n.category_name}</td><td>{n.units}</td>
                      <td>{formatMXN(n.cost_cents)}</td><td>{formatMXN(n.shelf_cents)}</td></tr>))}</tbody></table>
              </Box>
            </div>) })()}
          {tab === 'buy' && (() => { const r = d as Buy; return (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-sm">
              {[['Compras', `${r.trade_ins}`, `${r.units_bought} cartas`],
                ['Pagado', formatMXN(Object.values(r.paid_by_method_cents).reduce((a, b) => a + b, 0)), Object.entries(r.paid_by_method_cents).map(([k, v]) => `${PAY[k] ?? k} ${formatMXN(v)}`).join(' · ') || '—'],
                ['Ya vendidas', `${r.units_sold_again}`, r.sold_pct == null ? '—' : `${r.sold_pct} % · ${r.avg_days_to_sell ?? '—'} días en promedio`],
                ['Ganancia de lo vendido', formatMXN(r.profit_cents), `vendido ${formatMXN(r.revenue_net_cents)} s/IVA − pagado ${formatMXN(r.cost_cents)}`]].map(([k, v, s]) => (
                <div key={k} className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">{k}</div><div className="font-semibold text-lg">{v}</div><div className="text-[11px] text-gray-500">{s}</div></div>))}
              <p className="col-span-full text-xs text-gray-500">Cartas compradas en el periodo y cuántas ya se vendieron después (por SKU, en orden de llegada).</p>
            </div>) })()}
          {tab === 'cust' && (() => { const r = d as Cust; return (
            <div className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-sm">
                <div className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">Con cuenta</div><div className="font-semibold text-lg">{formatMXN(r.with_account.total_cents)}</div><div className="text-[11px] text-gray-500">{r.with_account.customers} clientes · {r.with_account.tickets} tickets</div></div>
                <div className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">Sin cuenta</div><div className="font-semibold text-lg">{formatMXN(r.anonymous.total_cents)}</div><div className="text-[11px] text-gray-500">{r.anonymous.tickets} tickets</div></div>
                <div className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">Nuevos / que regresan</div><div className="font-semibold text-lg">{r.new_customers} / {r.returning_customers}</div></div>
                <div className="bg-white dark:bg-gray-800 rounded p-3"><div className="text-xs text-gray-500">Saldo de clientes</div><div className="font-semibold text-lg">{formatMXN(r.liability.total_cents)}</div><div className="text-[11px] text-gray-500">crédito {formatMXN(r.liability.credit.outstanding_cents)} · puntos {formatMXN(r.liability.points.outstanding_cents)}</div></div>
              </div>
              <Box title="Mejores clientes" csv={`${base}/customers?${q}&format=csv`}>
                {!r.top.length ? <p className="text-sm text-gray-500">Sin ventas con cuenta en el periodo.</p> : (
                  <table className="w-full text-sm"><thead><tr className={th}><th className="text-left">Cliente</th><th>Tickets</th><th>Total</th></tr></thead>
                    <tbody>{r.top.map(c => <tr key={c.customer_id} className="border-t dark:border-gray-700 text-right"><td className="text-left py-1.5"><a href={`/tienda/clientes?id=${c.customer_id}`} className="hover:text-indigo-400">{c.name ?? `#${c.customer_id}`}</a></td><td>{c.tickets}</td><td>{formatMXN(c.total_cents)}</td></tr>)}</tbody></table>)}
              </Box>
            </div>) })()}
        </>
      )}
    </div>
  )
}
