// Customers (E2 task 7, staff side): search, balances, ledger, purchases,
// profile edit, manual adjustments and privacy deletion.
import { useCallback, useEffect, useState } from 'react'
import { TournamentHistoryTable } from '../../components/TournamentHistory'
import { useTournamentHistory } from '../../services/tournamentHistory'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN, parseMXN } from '../../services/money'
import { useToast } from '../../components/Toast'
import { useConfirm } from '../../components/ConfirmDialog'
import { MascotEmpty } from '../../components/Mascot'
import type { CustomerHit } from '../../components/CustomerPicker'
import { Modal } from '../pos/ShiftBar'
import { errorText, utc } from '../pos/util'

interface Detail extends CustomerHit {
  birthday_month: number | null; birthday_day: number | null; notes: string | null; marketing_opt_in: boolean; anonymized: boolean
  created_at: string | null; last_activity_at: string | null; sales_total_cents: number
  sales: { id: number; number: string; status: string; total_cents: number; points_earned_cents: number; created_at: string | null }[]
}
interface Entry { id: number; account: 'credit' | 'points'; delta_cents: number; balance_after_cents: number; reason_label: string; ref_type: string | null; ref_id: number | null; note: string | null; staff_name: string | null; created_at: string | null }

const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })
const DAY = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium' })
const pts = (c: number) => Math.trunc(c / 100)

export default function Customers() {
  const [params, setParams] = useSearchParams()
  const id = params.get('id')
  const [q, setQ] = useState('')
  const [rows, setRows] = useState<CustomerHit[] | null>(null)
  useEffect(() => {
    const t = setTimeout(() => api.get<CustomerHit[]>('/customers', { params: { q, limit: 100 } }).then(r => setRows(r.data)).catch(() => setRows([])), 200)
    return () => clearTimeout(t)
  }, [q, id])
  if (id) return <CustomerView id={Number(id)} onBack={() => setParams({})} />
  return (
    <div className="p-6">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Clientes</h1>
        <input autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder="Teléfono, correo, nombre o código" className={`${field} w-80`} />
      </div>
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">Cliente</th><th className="p-3">Contacto</th><th className="p-3">Código</th>
            <th className="p-3 text-right">Crédito</th><th className="p-3 text-right">Puntos</th></tr></thead>
          <tbody>
            {rows?.map(c => (
              <tr key={c.id} onClick={() => setParams({ id: String(c.id) })} className="border-t dark:border-gray-700 hover:bg-gray-50 cursor-pointer">
                <td className="p-3 font-medium">{c.name}</td><td className="p-3 text-gray-500">{c.phone ?? ''} {c.email}</td>
                <td className="p-3 font-mono">{c.code}</td><td className="p-3 text-right">{c.credit_cents ? formatMXN(c.credit_cents) : '—'}</td>
                <td className="p-3 text-right">{c.points || '—'}</td>
              </tr>
            ))}
            {rows?.length === 0 && <tr><td colSpan={5}><MascotEmpty pose="welcome" title={q ? 'Nadie con esa búsqueda' : 'Todavía no hay clientes'} hint="Se crean desde Caja o Compras con “+ Nuevo”, o cuando se registran en la tienda en línea." /></td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function CustomerView({ id, onBack }: { id: number; onBack: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [c, setC] = useState<Detail | null>(null)
  const [ledger, setLedger] = useState<Entry[]>([])
  const [adjust, setAdjust] = useState<'credit' | 'points' | null>(null)
  const [edit, setEdit] = useState(false)
  const load = useCallback(() => Promise.all([
    api.get<Detail>(`/customers/${id}`).then(r => setC(r.data)),
    api.get<Entry[]>(`/customers/${id}/ledger`).then(r => setLedger(r.data)),
  ]).catch(e => toast(errorText(e), 'error')), [id, toast])
  useEffect(() => { load() }, [load])
  if (!c) return <p className="p-6 text-gray-500">Cargando…</p>

  const remove = async () => {
    const money = c.credit_cents > 0 || c.points_cents > 0
    if (!await confirm({ title: `Eliminar datos de ${c.name}`, danger: true, confirmText: 'Eliminar datos',
      message: `Se borran nombre, correo, teléfono y cumpleaños; las ventas y movimientos se conservan sin datos personales.${money ? ` Pierde ${formatMXN(c.credit_cents)} de crédito y ${pts(c.points_cents)} puntos.` : ''}` })) return
    try { await api.post(`/customers/${id}/anonymize`, { confirm_balance: true }); toast('Datos eliminados'); onBack() } catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <div className="p-6 max-w-6xl">
      <button onClick={onBack} className="text-sm text-indigo-400 hover:underline mb-3">← Clientes</button>
      <div className="flex flex-wrap items-start gap-6 mb-6">
        <div className="mr-auto">
          <h1 className="text-2xl font-bold">{c.name} <span className="text-base font-mono text-gray-500">{c.code}</span></h1>
          <p className="text-sm text-gray-500">{c.email}{c.phone && ` · ${c.phone}`}{c.birthday_month && ` · cumple ${c.birthday_day}/${c.birthday_month}`}</p>
          <p className="text-xs text-gray-500 mt-1">Cliente desde {c.created_at ? DAY.format(utc(c.created_at)) : '—'} · última visita {c.last_activity_at ? DAY.format(utc(c.last_activity_at)) : '—'} · compras {formatMXN(c.sales_total_cents)}
            {c.marketing_opt_in ? ' · acepta correos' : ''}</p>
          {c.notes && <p className="text-sm mt-2 bg-gray-50 dark:bg-gray-900 rounded px-3 py-2">{c.notes}</p>}
          {!c.anonymized && <div className="flex gap-3 mt-2 text-sm"><button onClick={() => setEdit(true)} className="text-indigo-400 hover:underline">Editar</button>
            <button onClick={remove} className="text-red-400 hover:underline">Eliminar datos (privacidad)</button></div>}
        </div>
        <Balance label="Crédito de tienda" value={formatMXN(c.credit_cents)} onAdjust={c.anonymized ? undefined : () => setAdjust('credit')} />
        <Balance label="Puntos" value={String(pts(c.points_cents))} sub={`= ${formatMXN(Math.max(0, c.points_cents))}`} onAdjust={c.anonymized ? undefined : () => setAdjust('points')} />
      </div>
      <div className="grid lg:grid-cols-[3fr_2fr] gap-4">
        <section className="bg-white dark:bg-gray-800 rounded p-4">
          <h2 className="text-xs font-semibold text-gray-500 uppercase mb-2">Movimientos</h2>
          <table className="w-full text-sm">
            <tbody>
              {ledger.map(e => (
                <tr key={e.id} className="border-t dark:border-gray-700 first:border-0">
                  <td className="py-1.5 text-gray-500 whitespace-nowrap">{e.created_at && WHEN.format(utc(e.created_at))}</td>
                  <td className="py-1.5">{e.reason_label}{e.note && <span className="text-xs text-gray-500"> · {e.note}</span>}{e.staff_name && <span className="text-xs text-gray-500"> · {e.staff_name}</span>}</td>
                  <td className={`py-1.5 text-right whitespace-nowrap ${e.delta_cents < 0 ? 'text-red-400' : 'text-green-400'}`}>
                    {e.account === 'credit' ? `${e.delta_cents > 0 ? '+' : ''}${formatMXN(e.delta_cents)}` : `${e.delta_cents > 0 ? '+' : ''}${(e.delta_cents / 100).toFixed(2)} pts`}
                  </td>
                  <td className="py-1.5 text-right text-xs text-gray-500 whitespace-nowrap">{e.account === 'credit' ? formatMXN(e.balance_after_cents) : `${pts(e.balance_after_cents)} pts`}</td>
                </tr>
              ))}
              {ledger.length === 0 && <tr><td className="py-3 text-gray-500">Sin movimientos todavía.</td></tr>}
            </tbody>
          </table>
        </section>
        <section className="bg-white dark:bg-gray-800 rounded p-4">
          <h2 className="text-xs font-semibold text-gray-500 uppercase mb-2">Compras recientes</h2>
          {c.sales.map(s => (
            <div key={s.id} className={`flex justify-between text-sm border-t dark:border-gray-700 first:border-0 py-1.5 ${s.status === 'voided' ? 'opacity-50 line-through' : ''}`}>
              <span><span className="font-mono">{s.number}</span> <span className="text-xs text-gray-500">{s.created_at && WHEN.format(utc(s.created_at))}</span></span>
              <span>{formatMXN(s.total_cents)}{s.points_earned_cents > 0 && <span className="text-xs text-amber-400"> +{pts(s.points_earned_cents)}</span>}</span>
            </div>
          ))}
          {c.sales.length === 0 && <p className="text-sm text-gray-500">Sin compras.</p>}
        </section>
        <section className="bg-white dark:bg-gray-800 rounded p-4 lg:col-span-2">
          <h2 className="text-xs font-semibold text-gray-500 uppercase mb-2">Torneos</h2>
          <CustomerTournaments id={id} />
        </section>
      </div>
      {adjust && <AdjustDialog id={id} account={adjust} onClose={() => setAdjust(null)} onDone={() => { setAdjust(null); load() }} />}
      {edit && <EditDialog c={c} onClose={() => setEdit(false)} onDone={() => { setEdit(false); load() }} />}
    </div>
  )
}

function CustomerTournaments({ id }: { id: number }) {
  const rows = useTournamentHistory(`/customers/${id}/tournaments`)
  if (!rows) return <p className="text-sm text-gray-500">Cargando…</p>
  if (!rows.length) return <p className="text-sm text-gray-500">No ha jugado torneos.</p>
  return <TournamentHistoryTable rows={rows} link={r => `/tienda/torneos?id=${r.tournament_id}`} />
}

function Balance({ label, value, sub, onAdjust }: { label: string; value: string; sub?: string; onAdjust?: () => void }) {
  return (
    <div className="bg-white dark:bg-gray-800 rounded p-4 min-w-44">
      <p className="text-xs text-gray-500">{label}</p><p className="text-2xl font-bold">{value}</p>
      {sub && <p className="text-xs text-gray-500">{sub}</p>}
      {onAdjust && <button onClick={onAdjust} className="text-xs text-indigo-400 hover:underline mt-1">Ajustar</button>}
    </div>
  )
}

function AdjustDialog({ id, account, onClose, onDone }: { id: number; account: 'credit' | 'points'; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [sign, setSign] = useState<1 | -1>(1)
  const [amount, setAmount] = useState('')
  const [note, setNote] = useState('')
  const cents = account === 'credit' ? parseMXN(amount) : (Number(amount) > 0 ? Math.round(Number(amount) * 100) : null)
  const save = async () => {
    try { await api.post(`/customers/${id}/${account}-adjustments`, { delta_cents: sign * (cents ?? 0), note }); toast('Ajuste registrado'); onDone() }
    catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <Modal title={account === 'credit' ? 'Ajustar crédito de tienda' : 'Ajustar puntos'} onClose={onClose}>
      <div className="grid grid-cols-2 gap-2 mb-2">
        {([1, -1] as const).map(s => <button key={s} onClick={() => setSign(s)} className={`py-2 rounded border dark:border-gray-700 text-sm ${sign === s ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>{s > 0 ? 'Agregar' : 'Quitar'}</button>)}
      </div>
      <input autoFocus value={amount} onChange={e => setAmount(e.target.value)} inputMode="decimal" placeholder={account === 'credit' ? 'Monto $' : 'Puntos'} className={`${field} w-full mb-2`} />
      <input value={note} onChange={e => setNote(e.target.value)} placeholder="Motivo (obligatorio, lo ve el dueño)" className={`${field} w-full mb-2`} />
      <p className="text-xs text-gray-500 mb-3">Los ajustes grandes de crédito solo los hace el dueño (Configuración → Lealtad).</p>
      <button disabled={!cents || note.trim().length < 3} onClick={save} className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded py-2 disabled:opacity-50">Registrar</button>
    </Modal>
  )
}

function EditDialog({ c, onClose, onDone }: { c: Detail; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [f, setF] = useState({ name: c.name, email: c.email, phone: c.phone ?? '', birthday_month: c.birthday_month ?? '', birthday_day: c.birthday_day ?? '', notes: c.notes ?? '' })
  const save = async () => {
    try {
      await api.patch(`/customers/${c.id}`, { name: f.name, email: f.email, phone: f.phone || null, notes: f.notes || null,
        birthday_month: f.birthday_month === '' ? null : Number(f.birthday_month), birthday_day: f.birthday_day === '' ? null : Number(f.birthday_day) })
      toast(f.email !== c.email ? 'Guardado. Le enviamos un enlace al correo nuevo.' : 'Guardado'); onDone()
    } catch (e) { toast(errorText(e), 'error') }
  }
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value })
  return (
    <Modal title="Editar cliente" onClose={onClose}>
      <div className="space-y-2">
        <input value={f.name} onChange={set('name')} placeholder="Nombre" className={`${field} w-full`} />
        <input value={f.email} onChange={set('email')} placeholder="Correo" className={`${field} w-full`} />
        <input value={f.phone} onChange={set('phone')} placeholder="Teléfono" className={`${field} w-full`} />
        <div className="flex gap-2 items-center text-sm"><span className="text-gray-500">Cumpleaños</span>
          <input value={f.birthday_day} onChange={set('birthday_day')} placeholder="día" inputMode="numeric" className={`${field} w-16`} />
          <input value={f.birthday_month} onChange={set('birthday_month')} placeholder="mes" inputMode="numeric" className={`${field} w-16`} /></div>
        <textarea value={f.notes} onChange={set('notes')} placeholder="Notas (solo personal)" rows={2} className={`${field} w-full`} />
        <button onClick={save} className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded py-2">Guardar</button>
      </div>
    </Modal>
  )
}
