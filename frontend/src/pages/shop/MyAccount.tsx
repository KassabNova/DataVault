// "Mi cuenta" (E2 R8.1, R11.1): the customer's store credit, points, history
// and customer code with its QR, to show at the counter.
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { useSession } from '../../app/session'
import { Mascot } from '../../components/Mascot'
import { TournamentHistoryTable } from '../../components/TournamentHistory'
import { useTournamentHistory } from '../../services/tournamentHistory'
import { cardPath } from '../../services/cardPath'

interface Me {
  id: number; name: string; email: string; code: string; credit_cents: number; points_cents: number; points: number
  marketing_opt_in: boolean; birthday_month: number | null; birthday_day: number | null; qr_svg: string
  privacy_accepted_at: string | null; terms_version_accepted: string | null
  history: { id: number; account: 'credit' | 'points'; delta_cents: number; balance_after_cents: number; reason: string; note: string | null; created_at: string | null }[]
}
interface Terms { privacy: string; terms: string; version: string }

const DAY = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium' })
const MONTHS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
const utc = (iso: string) => new Date(iso.endsWith('Z') ? iso : `${iso}Z`)
const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line p-5'

export default function MyAccount() {
  const { account, ready } = useSession()
  const navigate = useNavigate()
  const [me, setMe] = useState<Me | null>(null)
  const [terms, setTerms] = useState<Terms | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const load = useCallback(() => api.get<Me>('/public/me/loyalty').then(r => setMe(r.data)).catch(() => navigate('/entrar?from=/cuenta')), [navigate])
  useEffect(() => {
    if (!ready) return
    if (account === null) { navigate('/entrar?from=/cuenta'); return }
    load()
    api.get<Terms>('/public/loyalty/terms').then(r => setTerms(r.data)).catch(() => {})
  }, [account, ready, load, navigate])
  const save = async (body: object, msg: string) => {
    try { await api.patch('/public/me/loyalty', body); setSaved(msg); load() } catch { setSaved('No se pudo guardar; pídelo en tienda.') }
  }
  if (!me) return <p className="max-w-5xl mx-auto px-4 py-16 text-gray-400">Cargando tu cuenta…</p>
  const needsTerms = !!terms && me.terms_version_accepted !== terms.version

  return (
    <div className="max-w-5xl mx-auto px-4 py-10">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// mi cuenta</p>
      <h1 className="text-3xl sm:text-4xl font-bold text-white mb-6">Hola, {me.name.split(' ')[0]}</h1>

      {needsTerms && terms && (
        <div className={`${panel} mb-6 border-s7-neon`}>
          <p className="text-white font-semibold mb-2">Antes de seguir: aviso de privacidad y términos de puntos</p>
          <details className="text-sm text-gray-300 mb-2"><summary className="cursor-pointer text-s7-neon">Aviso de privacidad</summary><p className="mt-2 whitespace-pre-line">{terms.privacy}</p></details>
          <details className="text-sm text-gray-300 mb-3"><summary className="cursor-pointer text-s7-neon">Términos del programa</summary><p className="mt-2 whitespace-pre-line">{terms.terms}</p></details>
          <button onClick={() => save({ accept_terms: true }, 'Gracias. Quedó registrado.')} className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-5 py-2">Leí y acepto</button>
        </div>
      )}

      <div className="grid md:grid-cols-[1fr_1fr_auto] gap-4 mb-6">
        <div className={panel}>
          <p className="text-xs uppercase tracking-widest text-gray-400">Crédito de tienda</p>
          <p className="text-4xl font-bold text-white mt-1">{formatMXN(me.credit_cents)}</p>
          <p className="text-sm text-gray-400 mt-2">Se usa como dinero en caja. Lo ganas vendiéndonos cartas, en premios de torneo o en devoluciones. No vence.</p>
        </div>
        <div className={panel}>
          <p className="text-xs uppercase tracking-widest text-gray-400">Puntos</p>
          <p className="text-4xl font-bold text-s7-neon mt-1">{me.points}</p>
          <p className="text-sm text-gray-400 mt-2">1 punto = $1 de descuento en caja, en múltiplos de 50. Ganas puntos en cada compra con tu cuenta. No vencen.</p>
        </div>
        <div className={`${panel} text-center`}>
          <div className="bg-white p-2 rounded inline-block w-40 [&>svg]:w-full [&>svg]:h-auto" dangerouslySetInnerHTML={{ __html: me.qr_svg }} />
          <p className="font-s7-mono text-2xl tracking-[0.3em] text-white mt-2">{me.code}</p>
          <p className="text-xs text-gray-400">Muéstralo en caja</p>
        </div>
      </div>

      <MySales />
      <MyAlerts />
      <MyEvents />
      <MyTournaments />
      <MyPrivate />

      <div className="grid md:grid-cols-[3fr_2fr] gap-4">
        <section className={panel}>
          <h2 className="text-xs uppercase tracking-widest text-gray-400 mb-3">Movimientos</h2>
          {me.history.length === 0 ? (
            <div className="flex items-center gap-4"><Mascot pose="wink" className="w-20" /><p className="text-gray-300 text-sm">Todavía no hay movimientos. Tu primera compra en tienda con tu código ya suma puntos.</p></div>
          ) : (
            <table className="w-full text-sm">
              <tbody>
                {me.history.map(h => (
                  <tr key={h.id} className="border-t border-s7-line first:border-0">
                    <td className="py-2 text-gray-400 whitespace-nowrap">{h.created_at && DAY.format(utc(h.created_at))}</td>
                    <td className="py-2 text-gray-200">{h.reason}{h.note && <span className="text-gray-500"> · {h.note}</span>}</td>
                    <td className={`py-2 text-right whitespace-nowrap ${h.delta_cents < 0 ? 'text-gray-400' : 'text-green-400'}`}>
                      {h.account === 'credit' ? `${h.delta_cents > 0 ? '+' : ''}${formatMXN(h.delta_cents)}` : `${h.delta_cents > 0 ? '+' : ''}${Math.trunc(h.delta_cents / 100)} pts`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section className={`${panel} space-y-4 text-sm`}>
          <h2 className="text-xs uppercase tracking-widest text-gray-400">Preferencias</h2>
          <label className="flex items-start gap-3 text-gray-200">
            <input type="checkbox" checked={me.marketing_opt_in} onChange={e => save({ marketing_opt_in: e.target.checked }, e.target.checked ? 'Te avisaremos de torneos y novedades.' : 'Ya no te mandaremos noticias.')} className="mt-1" />
            <span>Quiero recibir noticias de torneos, producto nuevo y recordatorios de mis puntos.</span>
          </label>
          <div className="text-gray-200">
            <p className="mb-1">Cumpleaños {me.birthday_month ? <b>{me.birthday_day} de {MONTHS[me.birthday_month - 1]}</b> : <span className="text-gray-400">(te regalamos puntos ese mes)</span>}</p>
            {!me.birthday_month && <BirthdayForm onSave={(d, m) => save({ birthday_day: d, birthday_month: m }, '¡Anotado!')} />}
          </div>
          {saved && <p className="text-s7-cyan">{saved}</p>}
          <p className="text-gray-400"><Link to="/mis-pedidos" className="text-s7-neon hover:underline">Mis pedidos →</Link></p>
        </section>
      </div>
    </div>
  )
}

function BirthdayForm({ onSave }: { onSave: (day: number, month: number) => void }) {
  const [d, setD] = useState('')
  const [m, setM] = useState('')
  const f = 'bg-s7-night border border-s7-line px-2 py-1.5 text-white'
  return (
    <div className="flex gap-2">
      <input value={d} onChange={e => setD(e.target.value.replace(/\D/g, '').slice(0, 2))} placeholder="día" inputMode="numeric" className={`${f} w-16`} />
      <select value={m} onChange={e => setM(e.target.value)} className={f}><option value="">mes</option>{MONTHS.map((x, i) => <option key={x} value={i + 1}>{x}</option>)}</select>
      <button disabled={!d || !m || +d < 1 || +d > 31} onClick={() => onSave(+d, +m)} className="s7-cut-sm bg-s7-violet text-white px-3 disabled:opacity-40">Guardar</button>
    </div>
  )
}

interface MyEvent { id: number; title: string; starts_at: string; status: string; space_name: string | null; signup_status: string }
const WHEN = new Intl.DateTimeFormat('es-MX', { timeZone: 'America/Mexico_City', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

interface PrivReq { id: number; when: string; space: string | null; people: number; occasion: string | null; status: string; staff_reply: string | null }
const PST: Record<string, string> = { new: 'En revisión', proposed: 'Te propusimos otra fecha', accepted: 'Confirmado', declined: 'No disponible', cancelled: 'Cancelado' }

function MyPrivate() {
  const [rows, setRows] = useState<PrivReq[] | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const load = useCallback(() => api.get<PrivReq[]>('/public/events/private/mine').then(r => setRows(r.data)).catch(() => setRows([])), [])
  useEffect(() => { load() }, [load])
  if (!rows || rows.length === 0) return null
  const call = async (id: number, what: string) => {
    setErr(null)
    try { await api.post(`/public/events/private/${id}/${what}`); load() } catch (e) { setErr((e as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? 'No se pudo') }
  }
  return (
    <section className={`${panel} mb-6`}>
      <h2 className="text-xs uppercase tracking-widest text-gray-400 mb-3">Mis eventos privados</h2>
      <ul className="divide-y divide-s7-line">{rows.map(r => (
        <li key={r.id} className="py-2 text-sm">
          <div className="flex flex-wrap items-center gap-2"><span className="text-white">{r.occasion || 'Evento privado'}</span><span className="text-gray-400">{r.when}{r.space ? ` · ${r.space}` : ''} · {r.people} personas</span>
            <span className={r.status === 'accepted' ? 'text-green-400' : r.status === 'proposed' ? 'text-amber-400' : 'text-s7-cyan'}>{PST[r.status] ?? r.status}</span></div>
          {r.staff_reply && <p className="text-gray-400 text-xs mt-1">{r.staff_reply}</p>}
          <div className="flex gap-3 mt-1 text-xs">
            {r.status === 'proposed' && <button onClick={() => call(r.id, 'accept-proposal')} className="text-s7-neon">Aceptar esta fecha</button>}
            {['new', 'proposed', 'accepted'].includes(r.status) && <button onClick={() => call(r.id, 'cancel')} className="text-s7-pink">Cancelar</button>}
          </div>
        </li>))}</ul>
      {err && <p className="text-s7-pink text-xs mt-2">{err}</p>}
    </section>
  )
}

function MyTournaments() {
  const rows = useTournamentHistory('/public/me/tournaments')
  if (!rows || rows.length === 0) return null
  return (
    <section className={`${panel} mb-6`}>
      <h2 className="text-xs uppercase tracking-widest text-gray-400 mb-3">Mis torneos</h2>
      <TournamentHistoryTable rows={rows} dark link={r => r.public_code && r.status !== 'registration' ? `/torneo/${r.public_code}` : `/eventos/${r.event_id}`} />
    </section>
  )
}

function MyEvents() {
  const [data, setData] = useState<{ upcoming: MyEvent[]; past: MyEvent[] } | null>(null)
  useEffect(() => { api.get('/public/events/mine').then(r => setData(r.data)).catch(() => setData({ upcoming: [], past: [] })) }, [])
  if (!data) return null
  const label = (e: MyEvent) => e.status === 'cancelled' ? <span className="text-s7-pink">Evento cancelado</span>
    : e.signup_status === 'waitlist' ? <span className="text-amber-400">En espera</span>
    : e.signup_status === 'attended' ? <span className="text-green-400">Asististe</span> : <span className="text-s7-cyan">Inscrito</span>
  return (
    <section className={`${panel} mb-6`}>
      <div className="flex items-baseline justify-between mb-3">
        <h2 className="text-xs uppercase tracking-widest text-gray-400">Mis eventos</h2>
        <Link to="/eventos" className="text-sm text-s7-neon">Ver cartelera →</Link>
      </div>
      {data.upcoming.length === 0 ? (
        <p className="text-sm text-gray-300">No tienes eventos próximos. Revisa la cartelera e inscríbete.</p>
      ) : (
        <ul className="divide-y divide-s7-line">
          {data.upcoming.map(e => (
            <li key={e.id} className="py-2 flex items-center gap-3 text-sm">
              <span className="text-gray-400 w-40 capitalize">{WHEN.format(utc(e.starts_at))}</span>
              <Link to={`/eventos/${e.id}`} className="flex-1 text-white hover:text-s7-neon">{e.title}</Link>
              {label(e)}
            </li>
          ))}
        </ul>
      )}
      {data.past.length > 0 && (
        <details className="mt-3 text-sm"><summary className="cursor-pointer text-gray-400">Eventos pasados</summary>
          <ul className="mt-2 space-y-1">{data.past.map(e => <li key={e.id} className="text-gray-400">{WHEN.format(utc(e.starts_at))} · {e.title} · {label(e)}</li>)}</ul>
        </details>
      )}
    </section>
  )
}


interface MyAlert { id: number; card_id: string; slug: string | null; finish: string | null; any_printing: boolean; name: string; set_code: string | null
  collector_number: string | null; treatment: string | null; image_url: string | null; max_price_cents: number | null; notified_at: string | null }

/** E11 R6: «Avísame» alerts; a sent alert stays listed (closed) until removed or asked again. */
function MyAlerts() {
  const [rows, setRows] = useState<MyAlert[] | null>(null)
  const load = useCallback(() => api.get<MyAlert[]>('/public/me/alerts').then(r => setRows(r.data)).catch(() => setRows([])), [])
  useEffect(() => { load() }, [load])
  if (!rows || rows.length === 0) return null
  const remove = (id: number) => api.delete(`/public/me/alerts/${id}`).then(load)
  return (
    <section id="avisos" className={`${panel} mb-6`}>
      <h2 className="text-xs uppercase tracking-widest text-gray-400 mb-3">Mis avisos</h2>
      <ul className="divide-y divide-s7-line text-sm">
        {rows.map(a => (
          <li key={a.id} className="py-2 flex items-center gap-3">
            {a.image_url ? <img src={a.image_url} alt="" className="w-8 rounded-sm" loading="lazy" /> : <span className="w-8" />}
            <Link to={cardPath(a.slug, a.card_id, a.finish)} className="flex-1 min-w-0 hover:text-s7-neon text-white">
              <span className="block truncate">{a.name}{a.any_printing ? ' · cualquier impresión' : ` (${(a.set_code ?? '').toUpperCase()} ${a.collector_number ?? ''}${a.finish && a.finish !== 'normal' ? ` / ${a.finish}` : ''})`}</span>
              <span className="block text-xs text-gray-400">{a.notified_at ? `Te avisamos el ${new Date(a.notified_at + 'Z').toLocaleDateString('es-MX')}` : 'Esperando'}{a.max_price_cents ? ` · hasta ${formatMXN(a.max_price_cents)}` : ''}</span>
            </Link>
            <button onClick={() => remove(a.id)} className="text-xs text-gray-400 hover:text-s7-pink">Quitar</button>
          </li>
        ))}
      </ul>
    </section>
  )
}

interface SaleQuote { id: number; status: string; valid_until: string; valid: boolean; cash_total_cents: number; credit_total_cents: number; units: number; created_at: string | null }
const QST: Record<string, string> = { sent: 'Enviada: tráela a la tienda', opened: 'En revisión en tienda', accepted: 'Pagada', cancelled: 'Cancelada', expired: 'Vencida' }

function MySales() {
  const [rows, setRows] = useState<SaleQuote[] | null>(null)
  const load = useCallback(() => api.get<SaleQuote[]>('/public/buylist/quotes').then(r => setRows(r.data)).catch(() => setRows([])), [])
  useEffect(() => { load() }, [load])
  if (!rows || rows.length === 0) return null
  const cancel = async (id: number) => { try { await api.post(`/public/buylist/quotes/${id}/cancel`); load() } catch { /* shown by the status */ } }
  const when = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
  return (
    <section id="ventas" className={`${panel} mb-6`}>
      <div className="flex items-baseline justify-between mb-3"><h2 className="text-xs uppercase tracking-widest text-gray-400">Mis ventas</h2><Link to="/vende" className="text-xs text-s7-neon">Nueva lista</Link></div>
      <ul className="divide-y divide-s7-line">{rows.map(r => (
        <li key={r.id} className="py-2 text-sm flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-white">Cotización #{r.id}</span>
          <span className="text-gray-400">{r.units} {r.units === 1 ? 'carta' : 'cartas'} · {formatMXN(r.cash_total_cents)} efectivo o {formatMXN(r.credit_total_cents)} crédito</span>
          <span className={r.status === 'accepted' ? 'text-green-400' : r.status === 'sent' ? 'text-s7-cyan' : 'text-gray-500'}>{QST[r.status] ?? r.status}</span>
          {r.status === 'sent' && <span className="text-gray-500 text-xs">vence {when.format(new Date(r.valid_until + 'Z'))}</span>}
          {r.status === 'sent' && <button onClick={() => cancel(r.id)} className="text-xs text-s7-pink ml-auto">Cancelar</button>}
        </li>))}</ul>
    </section>
  )
}
