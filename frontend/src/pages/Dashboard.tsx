import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../services/api'
import JobAlerts from '../components/JobAlerts'
import { useSession } from '../app/session'
import { formatMXN } from '../services/money'

interface PriceSummary {
  count: number; up: number; down: number; no_price: number; checked_at: string | null; alert_pct: number
  top: { id: number; code: string; name: string; current_cents: number | null; suggested_cents: number; diff_pct: number | null; flag: string }[]
}
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })

interface DashboardData {
  events_today?: TodayEvents
  visits_today?: { period: string; count: number }[]
  images?: { failed: number; source_gone: number; disk_low: boolean; hosts_paused: string[] } | null
  binders?: Record<string, number>
  prices?: PriceSummary
  inventory: { total_items: number; total_cards: number; estimated_value: number; low_stock_count: number; low_stock?: { id: number; code: string; name: string; quantity: number; threshold: number }[]; breakdown?: Record<'singles' | 'sealed' | 'other', { skus: number; units: number; value_cents: number; cost_cents: number }> }
  catalog: { total_cards: number; by_game: Record<string, number> }
  sales: { today_count: number; today_revenue: number; all_time_count: number; all_time_revenue: number }
}

const GAME_NAMES: Record<string, string> = {
  mtg: 'Magic: The Gathering',
  pokemon: 'Pokémon TCG',
  lorcana: 'Disney Lorcana',
  fab: 'Flesh and Blood',
  riftbound: 'Riftbound',
}

export default function Dashboard() {
  const { t } = useTranslation()
  const [data, setData] = useState<DashboardData | null>(null)

  useEffect(() => {
    api.get('/dashboard').then(r => setData(r.data)).catch(() => {})
  }, [])

  if (!data) return <div className="p-8 text-gray-400"><JobAlerts />{t('dashboard.loading')}</div>

  return (
    <div className="p-6">
      <JobAlerts />
      <h1 className="text-2xl font-bold mb-6">{t('dashboard.title')}</h1>
      <Compare />

      {/* Top stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <StatCard label={t('dashboard.today_revenue')} value={`$${data.sales.today_revenue.toFixed(2)}`} sub={`${data.sales.today_count} ${t('dashboard.sales')}`} color="green" />
        <InventoryCard inv={data.inventory} />
        <StatCard label={t('dashboard.catalog_size')} value={data.catalog.total_cards.toLocaleString()} sub={t('dashboard.cards_indexed')} color="blue" />
        <StatCard label={t('dashboard.low_stock')} value={String(data.inventory.low_stock_count)} sub={t('dashboard.items_low')} color="amber" />
      </div>

      {(data.inventory.low_stock?.length ?? 0) > 0 && (
        <div className="bg-white dark:bg-gray-800 rounded shadow p-4 mb-6">
          <div className="flex justify-between mb-2"><h2 className="font-bold">Por reabastecer</h2><a href="/tienda/productos" className="text-sm text-indigo-600">Ver productos →</a></div>
          <ul className="text-sm divide-y dark:divide-gray-700">
            {data.inventory.low_stock!.map(i => (
              <li key={i.id} className="flex justify-between py-1.5"><span>{i.name} <span className="text-xs text-gray-500">{i.code}</span></span>
                <span className="text-red-500 font-semibold">{i.quantity} <span className="text-xs text-gray-500 font-normal">/ mín. {i.threshold}</span></span></li>
            ))}
          </ul>
        </div>
      )}

      {data.images && (
        <a href="/tienda/sistema" className="block bg-white dark:bg-gray-800 rounded shadow p-3 mb-6 text-sm border-l-4 border-amber-500 hover:ring-1 hover:ring-indigo-500">
          <b>Imágenes:</b> {[data.images.disk_low && 'poco espacio en disco, descargas detenidas', data.images.failed && `${data.images.failed} con error`,
            data.images.source_gone && `${data.images.source_gone} ya no están en la fuente`, data.images.hosts_paused.length && `en pausa: ${data.images.hosts_paused.join(', ')}`].filter(Boolean).join(' · ')} <span className="text-indigo-500">→ Sistema</span>
        </a>
      )}
      {data.events_today && <TodayCard d={data.events_today} />}
      {(data.visits_today ?? []).some(v => v.count > 0) && (
        <p className="bg-white dark:bg-gray-800 rounded shadow p-3 mb-6 text-sm"><b>Dijeron que vienen hoy («Voy a ir»):</b> {data.visits_today!.map(v => `${({ manana: 'mañana', tarde: 'tarde', noche: 'noche' } as Record<string, string>)[v.period]} ${v.count}`).join(' · ')}</p>
      )}
      <WantedCard />
      {data.prices && <PricesCard p={data.prices} />}
      {data.binders && Object.values(data.binders).some(n => n > 0) && (
        <a href="/tienda/ubicaciones" className="block bg-white dark:bg-gray-800 rounded shadow p-4 mb-6 text-sm hover:ring-1 hover:ring-indigo-500">
          <b>Carpetas por actualizar:</b> {data.binders.to_binder ? `${data.binders.to_binder} a carpeta · ` : ''}{data.binders.upgrade ? `${data.binders.upgrade} a súper · ` : ''}{data.binders.downgrade ? `${data.binders.downgrade} a especial · ` : ''}{data.binders.to_stacks ? `${data.binders.to_stacks} de regreso a las pilas` : ''} <span className="text-indigo-500">→ Ubicaciones</span>
        </a>
      )}

      {/* Two columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Catalog by game */}
        <div className="bg-white dark:bg-gray-800 rounded shadow p-4">
          <h2 className="font-bold mb-3">{t('dashboard.catalog_by_game')}</h2>
          <div className="space-y-2">
            {Object.entries(data.catalog.by_game).sort((a, b) => b[1] - a[1]).map(([game, count]) => (
              <div key={game} className="flex items-center gap-3">
                <span className="text-sm w-40 truncate">{GAME_NAMES[game] || game}</span>
                <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded h-5 relative overflow-hidden">
                  <div className="bg-indigo-500 h-full rounded" style={{ width: `${(count / data.catalog.total_cards) * 100}%` }} />
                </div>
                <span className="text-xs text-gray-500 w-16 text-right">{count.toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Sales summary */}
        <div className="bg-white dark:bg-gray-800 rounded shadow p-4">
          <h2 className="font-bold mb-3">{t('dashboard.sales_summary')}</h2>
          <div className="grid grid-cols-2 gap-4">
            <div className="text-center p-3 bg-green-50 rounded">
              <div className="text-2xl font-bold text-green-700">{data.sales.today_count}</div>
              <div className="text-xs text-gray-500">{t('dashboard.sales_today')}</div>
            </div>
            <div className="text-center p-3 bg-green-50 rounded">
              <div className="text-2xl font-bold text-green-700">${data.sales.today_revenue.toFixed(2)}</div>
              <div className="text-xs text-gray-500">{t('dashboard.revenue_today')}</div>
            </div>
            <div className="text-center p-3 bg-gray-50 dark:bg-gray-700/50 rounded">
              <div className="text-2xl font-bold">{data.sales.all_time_count}</div>
              <div className="text-xs text-gray-500">{t('dashboard.total_sales')}</div>
            </div>
            <div className="text-center p-3 bg-gray-50 dark:bg-gray-700/50 rounded">
              <div className="text-2xl font-bold">${data.sales.all_time_revenue.toFixed(2)}</div>
              <div className="text-xs text-gray-500">{t('dashboard.total_revenue')}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function StatCard({ label, value, sub, color }: { label: string; value: string; sub: string; color: string }) {
  const colors: Record<string, string> = {
    green: 'bg-green-50 border-green-200',
    indigo: 'bg-indigo-50 border-indigo-200',
    blue: 'bg-blue-50 border-blue-200',
    amber: 'bg-amber-50 border-amber-200',
  }
  return (
    <div className={`rounded border p-4 ${colors[color] || ''}`}>
      <div className="text-xs text-gray-500 mb-1">{label}</div>
      <div className="text-2xl font-bold">{value}</div>
      <div className="text-xs text-gray-400 mt-1">{sub}</div>
    </div>
  )
}

function PricesCard({ p }: { p: PriceSummary }) {
  return (
    <div className="bg-white dark:bg-gray-800 rounded shadow p-4 mb-6">
      <div className="flex flex-wrap items-baseline gap-3 mb-2">
        <h2 className="font-bold">Precios por revisar</h2>
        {p.count > 0 && <span className="text-sm text-gray-500">{p.up > 0 && <span className="text-red-500">▲ {p.up} abajo del mercado</span>}{p.up > 0 && p.down > 0 && ' · '}{p.down > 0 && <span className="text-amber-500">▼ {p.down} arriba del mercado</span>}{p.no_price > 0 && ` · ${p.no_price} sin precio`}</span>}
        <span className="text-xs text-gray-500 ml-auto">{p.checked_at ? `Revisión: ${WHEN.format(new Date(`${p.checked_at}Z`))} · ±${p.alert_pct} %` : 'Se revisa cada noche (20:00) después de bajar los precios'}</span>
        <a href="/tienda/repreciar" className="text-sm text-indigo-600">Repreciar →</a>
      </div>
      {p.count === 0 ? <p className="text-sm text-gray-500">{p.checked_at ? 'Todo en rango: ningún precio se aleja más del ' + p.alert_pct + ' % del sugerido.' : 'Aún no hay revisión.'}</p> : (
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="py-1">Producto</th><th className="text-right">Precio</th><th className="text-right">Sugerido</th><th className="text-right w-24">Diferencia</th></tr></thead>
          <tbody>
            {p.top.map(r => (
              <tr key={r.id} className="border-t dark:border-gray-700">
                <td className="py-1.5">{r.name} <span className="text-xs text-gray-500">{r.code}</span></td>
                <td className="text-right">{r.current_cents ? formatMXN(r.current_cents) : '—'}</td>
                <td className="text-right font-semibold">{formatMXN(r.suggested_cents)}</td>
                <td className={`text-right ${r.flag === 'up' ? 'text-red-500' : r.flag === 'down' ? 'text-amber-500' : 'text-indigo-400'}`}>
                  {r.flag === 'no_price' ? 'sin precio' : `${r.flag === 'up' ? '▲' : '▼'} ${r.diff_pct! > 0 ? '+' : ''}${r.diff_pct!.toLocaleString('es-MX')} %`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {p.count > p.top.length && <p className="text-xs text-gray-500 mt-2">y {p.count - p.top.length} más.</p>}
    </div>
  )
}

const GROUP_LABEL = { singles: ['Cartas sueltas', 'cartas'], sealed: ['Sellado', 'piezas'], other: ['Otros productos', 'piezas'] } as const

function InventoryCard({ inv }: { inv: DashboardData['inventory'] }) {
  const b = inv.breakdown
  return (
    <div className="rounded border p-4 bg-indigo-50 border-indigo-200">
      <div className="text-xs text-gray-500 mb-1">Valor del inventario · a precio de venta</div>
      <p className="text-2xl font-bold">{formatMXN(Math.round(inv.estimated_value * 100))}</p>
      {b ? (
        <ul className="mt-2 text-xs space-y-0.5">
          {(Object.keys(GROUP_LABEL) as (keyof typeof GROUP_LABEL)[]).map(k => (
            <li key={k} className="flex justify-between gap-2">
              <span className="text-gray-500">{GROUP_LABEL[k][0]} · {b[k].units.toLocaleString('es-MX')} {GROUP_LABEL[k][1]}</span>
              <span className="font-semibold" title={b[k].cost_cents ? `Costo ${formatMXN(b[k].cost_cents)}` : 'Sin costo registrado'}>{formatMXN(b[k].value_cents)}</span>
            </li>
          ))}
        </ul>
      ) : <p className="text-xs text-gray-500">{inv.total_items} productos en existencia</p>}
    </div>
  )
}

interface TodayEvent { id: number; title: string; starts_at: string; ends_at: string; space: string | null; capacity: number | null; signup_mode: string
  entry_fee_cents: number; signed_up: number; waitlist: number; tournament_id?: number; tournament_status?: string; checked_in?: number; unpaid?: number }
interface TodayEvents { date: string; events: TodayEvent[]; next: { id: number; title: string; starts_at: string } | null; tomorrow_count: number; pending_private_requests: number | null }

const HM = new Intl.DateTimeFormat('es-MX', { timeZone: 'America/Mexico_City', hour: 'numeric', minute: '2-digit' })
const DAYHM = new Intl.DateTimeFormat('es-MX', { timeZone: 'America/Mexico_City', weekday: 'long', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
const z = (s: string) => new Date(s.endsWith('Z') ? s : `${s}Z`)

/** E9 task 10: today's events, sign-ups and what still needs doing. */
function TodayCard({ d }: { d: TodayEvents }) {
  return (
    <div className="bg-white dark:bg-gray-800 rounded shadow p-4 mb-6 text-sm">
      <div className="flex items-baseline justify-between mb-2"><h2 className="font-semibold">Eventos de hoy</h2><a href="/tienda/eventos" className="text-xs text-indigo-500">Calendario →</a></div>
      {d.events.length === 0 ? <p className="text-gray-500">No hay eventos hoy.{d.next ? ` El próximo: ${d.next.title}, ${DAYHM.format(z(d.next.starts_at))}.` : ''}</p> : (
        <ul className="divide-y dark:divide-gray-700">{d.events.map(e => (
          <li key={e.id} className="py-2 flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="font-mono text-xs text-gray-500 w-24">{HM.format(z(e.starts_at))}–{HM.format(z(e.ends_at))}</span>
            <a href={e.tournament_id ? `/tienda/torneos?id=${e.tournament_id}` : '/tienda/eventos'} className="font-medium hover:text-indigo-500 flex-1 min-w-40">{e.title}{e.space ? <span className="text-xs text-gray-500"> · {e.space}</span> : null}</a>
            <span className="text-xs">{e.signed_up}{e.capacity ? `/${e.capacity}` : ''} inscritos{e.waitlist ? ` · ${e.waitlist} en espera` : ''}{e.tournament_id ? ` · ${e.checked_in} presentes` : ''}</span>
            {!!e.unpaid && <span className="text-xs text-amber-500">{e.unpaid} sin pagar</span>}
            {e.tournament_status && e.tournament_status !== 'registration' && <span className="text-xs text-indigo-400">{e.tournament_status === 'completed' ? 'terminado' : 'en juego'}</span>}
          </li>))}</ul>)}
      {!!d.pending_private_requests && <a href="/tienda/privados" className="block text-xs text-amber-500 mt-2">{d.pending_private_requests} {d.pending_private_requests === 1 ? 'solicitud de evento privado' : 'solicitudes de eventos privados'} por responder →</a>}
      {d.tomorrow_count > 0 && <p className="text-xs text-gray-500 mt-2">Mañana: {d.tomorrow_count} {d.tomorrow_count === 1 ? 'evento' : 'eventos'}.</p>}
    </div>
  )
}


interface Wanted { card_id: string; finish: string | null; any_printing: boolean; name: string; set_code: string | null; collector_number: string | null; customers: number }

/** E11 R6.4: the most wanted cards (open «Avísame» alerts), to guide buying. Hidden when nobody is waiting. */
function WantedCard() {
  const [rows, setRows] = useState<Wanted[]>([])
  useEffect(() => { api.get<Wanted[]>('/customers/stock-alerts/demand').then(r => setRows(r.data)).catch(() => {}) }, [])
  if (rows.length === 0) return null
  return (
    <div className="bg-white dark:bg-gray-800 rounded shadow p-4 mb-6 text-sm">
      <h2 className="font-semibold mb-2">Más buscadas <span className="text-xs font-normal text-gray-500">· clientes esperando aviso de existencia</span></h2>
      <ul className="divide-y dark:divide-gray-700">{rows.slice(0, 10).map(w => (
        <li key={`${w.card_id}|${w.finish}`} className="py-1.5 flex justify-between gap-3">
          <span>{w.name} <span className="text-xs text-gray-500">{w.any_printing ? 'cualquier impresión' : `${(w.set_code ?? '').toUpperCase()} ${w.collector_number ?? ''}${w.finish && w.finish !== 'normal' ? ` · ${w.finish}` : ''}`}</span></span>
          <span className="font-semibold">{w.customers}</span>
        </li>))}</ul>
    </div>
  )
}


interface CmpSide { total_cents: number; tickets: number; average_ticket_cents: number; margin_cents: number; margin_pct: number | null }
type Cmp = Record<'today' | 'week', { now: CmpSide; before: CmpSide; label: string }>

/** E23 R2 (owner): today and this week against the same days last week. */
function Compare() {
  const { isOwner } = useSession()
  const [c, setC] = useState<Cmp | null>(null)
  useEffect(() => { if (isOwner) api.get<Cmp>('/admin/reports/analytics/compare').then(r => setC(r.data)).catch(() => {}) }, [isOwner])
  if (!c) return null
  const delta = (a: number, b: number) => {
    if (!b) return a ? <span className="text-green-400">nuevo</span> : <span className="text-gray-500">—</span>
    const p = Math.round((100 * (a - b)) / b)
    return <span className={p > 0 ? 'text-green-400' : p < 0 ? 'text-red-400' : 'text-gray-500'}>{p > 0 ? '▲' : p < 0 ? '▼' : '·'} {Math.abs(p)} %</span>
  }
  return (
    <div className="grid md:grid-cols-2 gap-4 mb-6">
      {(['today', 'week'] as const).map(k => (
        <div key={k} className="bg-white dark:bg-gray-800 rounded p-4">
          <div className="text-xs text-gray-500 mb-2">{k === 'today' ? 'Hoy' : 'Esta semana'} · {c[k].label}</div>
          <div className="grid grid-cols-3 gap-2 text-sm">
            <div><div className="text-[11px] text-gray-500">Ventas</div><div className="font-semibold">{formatMXN(c[k].now.total_cents)}</div>{delta(c[k].now.total_cents, c[k].before.total_cents)}</div>
            <div><div className="text-[11px] text-gray-500">Tickets · promedio</div><div className="font-semibold">{c[k].now.tickets} · {formatMXN(c[k].now.average_ticket_cents)}</div>{delta(c[k].now.tickets, c[k].before.tickets)}</div>
            <div><div className="text-[11px] text-gray-500">Margen</div><div className="font-semibold">{formatMXN(c[k].now.margin_cents)}{c[k].now.margin_pct != null ? ` · ${c[k].now.margin_pct} %` : ''}</div>{delta(c[k].now.margin_cents, c[k].before.margin_cents)}</div>
          </div>
          <a href="/tienda/reportes" className="text-xs text-indigo-400 mt-2 inline-block">Ver reportes →</a>
        </div>
      ))}
    </div>
  )
}
