// Staff ludoteca (E10): En mesa, Visitas de hoy, Juegos, Copias, Estadísticas.
import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { useToast } from '../../components/Toast'
import { errorText } from '../pos/util'

interface Loan { id: number; code: string; title: string; table: string | null; visit_id: number; out_at: string; overdue: boolean }
interface Visit { id: number; table_label: string | null; people: number; paid: boolean; sale_id: number | null; opened_at: string | null; closed_at: string | null; notes: string | null
  loans: { id: number; code: string; title: string; out_at: string; back_at: string | null; complete: boolean | null; overdue: boolean }[] }
interface Game { id: number; title: string; slug: string; cover_url: string | null; summary: string | null; description_md: string | null; players_min: number | null; players_max: number | null
  players_best: number[]; minutes_min: number | null; minutes_max: number | null; age_min: number | null; complexity: number | null; text_dependence: string | null
  tags: string[]; bgg_id: number | null; sale_sku_id: number | null; active: boolean; availability?: { available: number; on_loan: number; out_of_service: number; lendable: number } }
interface Copy { id: number; game_id: number; title: string | null; code: string; language: string; edition: string | null; condition_notes: string | null; shelf: string | null; status: string }

const TABS = [['mesa', 'En mesa'], ['reservas', 'Mesas apartadas'], ['visitas', 'Visitas de hoy'], ['juegos', 'Juegos'], ['copias', 'Copias'], ['stats', 'Estadísticas']] as const
const STATUS: Record<string, string> = { available: 'Disponible', on_loan: 'En mesa', missing_pieces: 'Faltan piezas', in_repair: 'En reparación', retired: 'Retirada' }
const LANG: Record<string, string> = { es: 'Español', en: 'Inglés', multi: 'Multi', other: 'Otro' }
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1.5 text-sm disabled:opacity-40'
const since = (iso: string) => { const m = Math.max(0, Math.round((Date.now() - new Date(`${iso}Z`).getTime()) / 60000)); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min` }

export default function StaffLudoteca() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') ?? 'mesa'
  return (
    <div className="p-6 max-w-6xl">
      <div className="flex flex-wrap items-center gap-2 mb-5">
        <h1 className="text-2xl font-bold mr-4">Ludoteca</h1>
        {TABS.map(([k, v]) => <button key={k} onClick={() => setParams(k === 'mesa' ? {} : { tab: k })} className={`px-3 py-1.5 text-sm rounded border dark:border-gray-700 ${tab === k ? 'bg-indigo-600 border-indigo-600 text-white' : ''}`}>{v}</button>)}
        <Link to="/ludoteca" className="ml-auto text-sm text-indigo-500 hover:underline">Ver página pública ↗</Link>
      </div>
      {tab === 'mesa' && <EnMesa />}
      {tab === 'reservas' && <Reservas />}
      {tab === 'visitas' && <Visitas />}
      {tab === 'juegos' && <Juegos />}
      {tab === 'copias' && <Copias />}
      {tab === 'stats' && <Stats />}
    </div>
  )
}

function ReturnButtons({ loanId, onDone }: { loanId: number; onDone: () => void }) {
  const toast = useToast()
  const back = async (complete: boolean) => {
    const note = complete ? null : prompt('¿Qué falta o qué pasó?')
    if (!complete && !note) return
    try { await api.post(`/library/loans/${loanId}/return`, { complete, note }); toast(complete ? 'Regresado completo' : 'Regresado: faltan piezas'); onDone() } catch (e) { toast(errorText(e), 'error') }
  }
  return <span className="space-x-2 whitespace-nowrap"><button onClick={() => back(true)} className="text-xs text-green-600 hover:underline">✔ Completo</button><button onClick={() => back(false)} className="text-xs text-amber-600 hover:underline">Faltan piezas</button></span>
}

function EnMesa() {
  const toast = useToast()
  const [loans, setLoans] = useState<Loan[] | null>(null)
  const [visits, setVisits] = useState<Visit[]>([])
  const [f, setF] = useState({ visit: '', code: '' })
  const load = useCallback(() => {
    api.get<Loan[]>('/library/loans/open').then(r => setLoans(r.data))
    api.get<Visit[]>('/library/visits').then(r => setVisits(r.data.filter(v => !v.closed_at)))
  }, [])
  useEffect(() => { load(); const t = setInterval(load, 60_000); return () => clearInterval(t) }, [load])
  const lend = async (override = false) => {
    try { await api.post('/library/loans', { visit_id: Number(f.visit), code: f.code, override }); toast(`Prestado ${f.code.toUpperCase()}`); setF(x => ({ ...x, code: '' })); load() }
    catch (e) {
      const msg = errorText(e)
      if (!override && msg.includes('un juego') && confirm(`${msg}\n\n¿Autorizar un segundo juego para esta mesa?`)) return lend(true)
      toast(msg, 'error')
    }
  }
  const overdue = loans?.filter(l => l.overdue).length ?? 0
  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-gray-800 rounded p-4 flex flex-wrap items-end gap-2">
        <label className="text-xs text-gray-500">Mesa (visita abierta)
          <select value={f.visit} onChange={e => setF({ ...f, visit: e.target.value })} className={`${field} block mt-1 min-w-48`}>
            <option value="">— Elige —</option>{visits.map(v => <option key={v.id} value={v.id}>{v.table_label || `Visita #${v.id}`} · {v.people} pers.{v.paid ? '' : ' · sin pagar'}</option>)}
          </select></label>
        <label className="text-xs text-gray-500">Código de la copia
          <input value={f.code} onChange={e => setF({ ...f, code: e.target.value })} onKeyDown={e => e.key === 'Enter' && f.visit && f.code && lend()} placeholder="Escanea o escribe L001" className={`${field} block mt-1 w-44`} autoFocus /></label>
        <button disabled={!f.visit || !f.code} onClick={() => lend()} className={btn}>Prestar</button>
        <span className="text-xs text-gray-500">Un juego a la vez por mesa; si piden otro, te pregunta si lo autorizas.</span>
      </div>
      {overdue > 0 && <p className="text-sm bg-red-500/15 text-red-500 border border-red-500/40 rounded px-3 py-2">⚠ {overdue} juego{overdue > 1 ? 's siguen' : ' sigue'} en mesa después del cierre o desde otro día: revísalos.</p>}
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">Copia</th><th className="p-3">Juego</th><th className="p-3">Mesa</th><th className="p-3">Tiempo</th><th className="p-3" /></tr></thead>
          <tbody>
            {(loans ?? []).map(l => (
              <tr key={l.id} className={`border-t dark:border-gray-700 ${l.overdue ? 'bg-red-500/10' : ''}`}>
                <td className="p-3 font-mono">{l.code}</td><td className="p-3">{l.title}</td><td className="p-3">{l.table || `#${l.visit_id}`}</td>
                <td className="p-3 text-gray-500">{since(l.out_at)}{l.overdue && <span className="text-red-500"> · revisar</span>}</td>
                <td className="p-3 text-right"><ReturnButtons loanId={l.id} onDone={load} /></td>
              </tr>
            ))}
            {loans?.length === 0 && <tr><td colSpan={5} className="p-6 text-center text-gray-500">Ningún juego en mesa.</td></tr>}
          </tbody></table>
      </div>
    </div>
  )
}

function Visitas() {
  const toast = useToast()
  const [rows, setRows] = useState<Visit[] | null>(null)
  const [f, setF] = useState({ people: '2', table: '' })
  const load = useCallback(() => api.get<Visit[]>('/library/visits').then(r => setRows(r.data)), [])
  useEffect(() => { load() }, [load])
  const open = async () => {
    try { await api.post('/library/visits', { people: Number(f.people) || 1, table_label: f.table || null }); setF({ people: '2', table: '' }); load() } catch (e) { toast(errorText(e), 'error') }
  }
  const close = async (v: Visit) => { try { await api.patch(`/library/visits/${v.id}`, { close: true }); load() } catch (e) { toast(errorText(e), 'error') } }
  const people = rows?.reduce((n, v) => n + v.people, 0) ?? 0
  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-gray-800 rounded p-4 flex flex-wrap items-end gap-2">
        <label className="text-xs text-gray-500">Personas<input type="number" min={1} max={50} value={f.people} onChange={e => setF({ ...f, people: e.target.value })} className={`${field} block mt-1 w-20`} /></label>
        <label className="text-xs text-gray-500">Mesa<input value={f.table} onChange={e => setF({ ...f, table: e.target.value })} placeholder="Mesa 3" className={`${field} block mt-1 w-32`} /></label>
        <button onClick={open} className={btn}>Abrir visita sin cobrar</button>
        <Link to="/tienda/caja?ludoteca=1" className="border dark:border-gray-700 rounded px-3 py-1.5 text-sm hover:border-indigo-500">Cobrar en Caja y abrir visita →</Link>
        <span className="text-xs text-gray-500 ml-auto">Hoy: {rows?.length ?? 0} visitas · {people} personas</span>
      </div>
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">Mesa</th><th className="p-3">Personas</th><th className="p-3">Pago</th><th className="p-3">Juegos</th><th className="p-3">Desde</th><th className="p-3" /></tr></thead>
          <tbody>
            {(rows ?? []).map(v => (
              <tr key={v.id} className={`border-t dark:border-gray-700 ${v.closed_at ? 'opacity-50' : ''}`}>
                <td className="p-3">{v.table_label || `#${v.id}`}</td><td className="p-3">{v.people}</td>
                <td className="p-3">{v.paid ? <Link to={`/tienda/ventas`} className="text-green-600">Pagado</Link> : <span className="text-amber-600">Sin pagar</span>}</td>
                <td className="p-3 text-xs">{v.loans.map(l => <span key={l.id} className={`mr-2 ${l.back_at ? 'text-gray-500 line-through' : ''}`}>{l.title}</span>)}</td>
                <td className="p-3 text-xs text-gray-500">{v.opened_at && since(v.opened_at)}</td>
                <td className="p-3 text-right">{!v.closed_at && <button onClick={() => close(v)} className="text-xs text-gray-500 hover:underline">Cerrar</button>}</td>
              </tr>
            ))}
            {rows?.length === 0 && <tr><td colSpan={6} className="p-6 text-center text-gray-500">Sin visitas hoy.</td></tr>}
          </tbody></table>
      </div>
    </div>
  )
}

const emptyGame = (): Partial<Game> => ({ title: '', players_best: [], tags: [], active: true })

function Juegos() {
  const toast = useToast()
  const [rows, setRows] = useState<Game[] | null>(null)
  const [edit, setEdit] = useState<Partial<Game> | null>(null)
  const [bgg, setBgg] = useState<{ q: string; hits: { bgg_id: number; title: string; year: number | null }[] }>({ q: '', hits: [] })
  const load = useCallback(() => api.get<Game[]>('/library/games').then(r => setRows(r.data)), [])
  useEffect(() => { load() }, [load])
  const save = async () => {
    if (!edit?.title?.trim()) return
    const body = { ...edit, players_best: edit.players_best ?? [], tags: edit.tags ?? [] }
    try { if (edit.id) await api.put(`/library/games/${edit.id}`, body); else await api.post('/library/games', body); toast('Juego guardado'); setEdit(null); load() } catch (e) { toast(errorText(e), 'error') }
  }
  const searchBgg = async () => { try { const { data } = await api.get('/library/bgg/search', { params: { q: bgg.q || edit?.title } }); setBgg(b => ({ ...b, hits: data })) } catch (e) { toast(errorText(e), 'error') } }
  const fill = async (id: number) => { try { const { data } = await api.get(`/library/bgg/thing/${id}`); setEdit(g => ({ ...g, ...data, title: g?.title || data.title })); setBgg({ q: '', hits: [] }) } catch (e) { toast(errorText(e), 'error') } }
  const importCsv = async (file?: File) => {
    if (!file) return
    const body = new FormData(); body.append('file', file)
    try { const { data } = await api.post('/library/import', body); toast(`Importados ${data.games} juegos y ${data.copies} copias${data.errors.length ? ` (${data.errors.length} filas con error)` : ''}`); load() } catch (e) { toast(errorText(e), 'error') }
  }
  const n = (k: keyof Game) => (e: React.ChangeEvent<HTMLInputElement>) => setEdit(g => ({ ...g, [k]: e.target.value === '' ? null : Number(e.target.value) }))
  const s = (k: keyof Game) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setEdit(g => ({ ...g, [k]: e.target.value || null }))
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 items-center">
        <button onClick={() => setEdit(emptyGame())} className={btn}>+ Nuevo juego</button>
        <label className="border dark:border-gray-700 rounded px-3 py-1.5 text-sm cursor-pointer">Importar CSV<input type="file" accept=".csv,text/csv" className="hidden" onChange={e => { importCsv(e.target.files?.[0]); e.target.value = '' }} /></label>
        <span className="text-xs text-gray-500">CSV: titulo, idioma (es/en/multi), copias, jugadores_min, jugadores_max, minutos, edad, estante</span>
      </div>
      {edit && (
        <div className="bg-white dark:bg-gray-800 rounded p-4 space-y-3 text-sm">
          <div className="flex flex-wrap gap-2 items-end">
            <label className="text-xs text-gray-500 flex-1 min-w-60">Título<input value={edit.title ?? ''} onChange={s('title')} className={`${field} block w-full mt-1`} /></label>
            <input value={bgg.q} onChange={e => setBgg(b => ({ ...b, q: e.target.value }))} placeholder="Buscar en BoardGameGeek" className={`${field} w-56`} />
            <button onClick={searchBgg} className="border dark:border-gray-700 rounded px-3 py-1.5">Buscar BGG</button>
          </div>
          {bgg.hits.length > 0 && <div className="flex flex-wrap gap-2">{bgg.hits.map(h => <button key={h.bgg_id} onClick={() => fill(h.bgg_id)} className="text-xs border dark:border-gray-700 rounded px-2 py-1 hover:border-indigo-500">{h.title}{h.year ? ` (${h.year})` : ''}</button>)}</div>}
          <div className="flex flex-wrap gap-3">
            <label className="text-xs text-gray-500">Jugadores<span className="flex gap-1 mt-1"><input type="number" value={edit.players_min ?? ''} onChange={n('players_min')} className={`${field} w-14`} /><input type="number" value={edit.players_max ?? ''} onChange={n('players_max')} className={`${field} w-14`} /></span></label>
            <label className="text-xs text-gray-500">Mejor con (ej. 2,4)<input value={(edit.players_best ?? []).join(',')} onChange={e => setEdit(g => ({ ...g, players_best: e.target.value.split(/[ ,]+/).map(Number).filter(Boolean) }))} className={`${field} block mt-1 w-24`} /></label>
            <label className="text-xs text-gray-500">Minutos<span className="flex gap-1 mt-1"><input type="number" value={edit.minutes_min ?? ''} onChange={n('minutes_min')} className={`${field} w-16`} /><input type="number" value={edit.minutes_max ?? ''} onChange={n('minutes_max')} className={`${field} w-16`} /></span></label>
            <label className="text-xs text-gray-500">Edad<input type="number" value={edit.age_min ?? ''} onChange={n('age_min')} className={`${field} block mt-1 w-16`} /></label>
            <label className="text-xs text-gray-500">Complejidad (1–5)<input type="number" step="0.1" min={1} max={5} value={edit.complexity ?? ''} onChange={n('complexity')} className={`${field} block mt-1 w-20`} /></label>
            <label className="text-xs text-gray-500">Texto<select value={edit.text_dependence ?? ''} onChange={s('text_dependence')} className={`${field} block mt-1`}><option value="">—</option><option value="none">Sin texto</option><option value="some">Algo</option><option value="heavy">Mucho</option></select></label>
            <label className="text-xs text-gray-500">Producto a la venta (id)<input type="number" value={edit.sale_sku_id ?? ''} onChange={n('sale_sku_id')} className={`${field} block mt-1 w-24`} /></label>
          </div>
          <label className="text-xs text-gray-500 block">Portada (URL)<input value={edit.cover_url ?? ''} onChange={s('cover_url')} className={`${field} block w-full mt-1`} /></label>
          <label className="text-xs text-gray-500 block">Resumen<input value={edit.summary ?? ''} onChange={s('summary')} className={`${field} block w-full mt-1`} /></label>
          <label className="text-xs text-gray-500 block">Descripción<textarea rows={3} value={edit.description_md ?? ''} onChange={s('description_md')} className={`${field} block w-full mt-1`} /></label>
          <label className="text-xs text-gray-500 block">Etiquetas (separadas por coma)<input value={(edit.tags ?? []).join(', ')} onChange={e => setEdit(g => ({ ...g, tags: e.target.value.split(',').map(t => t.trim()).filter(Boolean) }))} className={`${field} block w-full mt-1`} /></label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={edit.active ?? true} onChange={e => setEdit(g => ({ ...g, active: e.target.checked }))} /> Visible en la ludoteca</label>
          <div className="flex gap-2"><button onClick={save} className={btn}>Guardar</button><button onClick={() => setEdit(null)} className="border dark:border-gray-700 rounded px-3 py-1.5">Cancelar</button></div>
        </div>
      )}
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">Juego</th><th className="p-3">Jugadores</th><th className="p-3">Copias</th><th className="p-3" /></tr></thead>
          <tbody>{(rows ?? []).map(g => (
            <tr key={g.id} className={`border-t dark:border-gray-700 ${g.active ? '' : 'opacity-50'}`}>
              <td className="p-3">{g.title}</td><td className="p-3 text-gray-500">{g.players_min ?? '—'}–{g.players_max ?? '—'}</td>
              <td className="p-3 text-xs">{g.availability ? `${g.availability.available} libres · ${g.availability.on_loan} en mesa · ${g.availability.out_of_service} fuera` : ''}</td>
              <td className="p-3 text-right space-x-3"><button onClick={() => setEdit(g)} className="text-xs text-indigo-500 hover:underline">Editar</button>
                <Link to={`?tab=copias&juego=${g.id}`} className="text-xs text-gray-500 hover:underline">Copias</Link></td>
            </tr>))}
            {rows?.length === 0 && <tr><td colSpan={4} className="p-6 text-center text-gray-500">Agrega el primer juego o importa un CSV.</td></tr>}
          </tbody></table>
      </div>
    </div>
  )
}

function Copias() {
  const toast = useToast()
  const [params] = useSearchParams()
  const [games, setGames] = useState<Game[]>([])
  const [rows, setRows] = useState<Copy[] | null>(null)
  const [f, setF] = useState({ game_id: params.get('juego') ?? '', language: 'es', shelf: '', edition: '' })
  const [hist, setHist] = useState<{ code: string; loans: { out_at: string; back_at: string | null; complete: boolean | null; note: string | null; table: string | null }[] } | null>(null)
  const load = useCallback(() => api.get<Copy[]>('/library/copies').then(r => setRows(r.data)), [])
  useEffect(() => { load(); api.get<Game[]>('/library/games').then(r => setGames(r.data)) }, [load])
  const add = async () => { try { const { data } = await api.post('/library/copies', { ...f, game_id: Number(f.game_id), shelf: f.shelf || null, edition: f.edition || null }); toast(`Copia ${data.code}`); load() } catch (e) { toast(errorText(e), 'error') } }
  const status = async (c: Copy, st: string) => { try { await api.patch(`/library/copies/${c.id}`, { status: st }); load() } catch (e) { toast(errorText(e), 'error') } }
  const history = async (c: Copy) => { const { data } = await api.get(`/library/copies/${c.id}/history`); setHist({ code: c.code, loans: data.loans }) }
  const shown = (rows ?? []).filter(c => !params.get('juego') || String(c.game_id) === params.get('juego'))
  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-gray-800 rounded p-4 flex flex-wrap items-end gap-2">
        <label className="text-xs text-gray-500">Juego<select value={f.game_id} onChange={e => setF({ ...f, game_id: e.target.value })} className={`${field} block mt-1 min-w-48`}><option value="">—</option>{games.map(g => <option key={g.id} value={g.id}>{g.title}</option>)}</select></label>
        <label className="text-xs text-gray-500">Idioma<select value={f.language} onChange={e => setF({ ...f, language: e.target.value })} className={`${field} block mt-1`}>{Object.entries(LANG).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="text-xs text-gray-500">Edición<input value={f.edition} onChange={e => setF({ ...f, edition: e.target.value })} className={`${field} block mt-1 w-32`} /></label>
        <label className="text-xs text-gray-500">Estante<input value={f.shelf} onChange={e => setF({ ...f, shelf: e.target.value })} className={`${field} block mt-1 w-24`} /></label>
        <button disabled={!f.game_id} onClick={add} className={btn}>+ Copia (código automático)</button>
      </div>
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">Código</th><th className="p-3">Juego</th><th className="p-3">Idioma</th><th className="p-3">Estante</th><th className="p-3">Estado</th><th className="p-3" /></tr></thead>
          <tbody>{shown.map(c => (
            <tr key={c.id} className="border-t dark:border-gray-700">
              <td className="p-3 font-mono">{c.code}</td><td className="p-3">{c.title}{c.condition_notes && <p className="text-xs text-amber-600">{c.condition_notes}</p>}</td>
              <td className="p-3">{LANG[c.language]}</td><td className="p-3 text-gray-500">{c.shelf ?? '—'}</td>
              <td className="p-3">{c.status === 'on_loan' ? <span className="text-amber-600">En mesa</span> : (
                <select value={c.status} onChange={e => status(c, e.target.value)} className={field}>{['available', 'missing_pieces', 'in_repair', 'retired'].map(s => <option key={s} value={s}>{STATUS[s]}</option>)}</select>)}</td>
              <td className="p-3 text-right"><button onClick={() => history(c)} className="text-xs text-indigo-500 hover:underline">Historial</button></td>
            </tr>))}
            {shown.length === 0 && <tr><td colSpan={6} className="p-6 text-center text-gray-500">Sin copias.</td></tr>}
          </tbody></table>
      </div>
      {hist && (
        <div className="bg-white dark:bg-gray-800 rounded p-4 text-sm">
          <div className="flex justify-between mb-2"><p className="font-semibold">Historial de {hist.code}</p><button onClick={() => setHist(null)}>✕</button></div>
          {hist.loans.length === 0 ? <p className="text-gray-500">Nunca se ha prestado.</p> : <ul className="space-y-1">{hist.loans.map((l, i) => (
            <li key={i}>{new Date(`${l.out_at}Z`).toLocaleString('es-MX')} · {l.table ?? 'mesa'} · {l.back_at ? (l.complete ? 'completo' : `faltan piezas: ${l.note}`) : 'en mesa'}</li>))}</ul>}
        </div>
      )}
    </div>
  )
}

function Stats() {
  const [days, setDays] = useState(30)
  const [s, setS] = useState<{ visits: number; people: number; most_played: { id: number; title: string; plays: number }[]; never_played: { id: number; title: string }[] } | null>(null)
  useEffect(() => { api.get('/library/stats', { params: { days } }).then(r => setS(r.data)) }, [days])
  return (
    <div className="space-y-4">
      <div className="flex gap-2">{[30, 90].map(d => <button key={d} onClick={() => setDays(d)} className={`px-3 py-1.5 text-sm rounded border dark:border-gray-700 ${days === d ? 'bg-indigo-600 border-indigo-600 text-white' : ''}`}>Últimos {d} días</button>)}</div>
      {s && <>
        <p className="text-sm text-gray-500">{s.visits} visitas · {s.people} personas</p>
        <div className="grid md:grid-cols-2 gap-4">
          <div className="bg-white dark:bg-gray-800 rounded p-4"><p className="font-semibold mb-2">Más jugados</p>
            {s.most_played.length === 0 ? <p className="text-sm text-gray-500">Sin préstamos en este periodo.</p> : <ol className="text-sm space-y-1 list-decimal pl-5">{s.most_played.map(g => <li key={g.id}>{g.title} <span className="text-gray-500">· {g.plays}</span></li>)}</ol>}</div>
          <div className="bg-white dark:bg-gray-800 rounded p-4"><p className="font-semibold mb-2">Nunca jugados <span className="text-xs font-normal text-gray-500">(¿retirar o poner a la venta?)</span></p>
            {s.never_played.length === 0 ? <p className="text-sm text-gray-500">Todos se jugaron.</p> : <ul className="text-sm space-y-1">{s.never_played.map(g => <li key={g.id}>{g.title}</li>)}</ul>}</div>
        </div>
      </>}
    </div>
  )
}


interface Res { id: number; day: string; start_time: string; hours: number; people: number; note: string | null; status: string; customer_name: string | null; visit_id: number | null }
const RES_STATUS: Record<string, string> = { booked: 'Por llegar', arrived: 'Llegaron', no_show: 'No llegaron', cancelled: 'Cancelada' }

/** E12 R2: today's reserved tables. «Llegaron» opens (or links) their ludoteca visit, so games and time get recorded. */
function Reservas() {
  const toast = useToast()
  const [day, setDay] = useState(() => new Date().toLocaleDateString('en-CA'))
  const [rows, setRows] = useState<Res[]>([])
  const [stats, setStats] = useState<{ arrived: number; no_show: number; show_rate_pct: number | null; avg_visit_minutes: number | null; games: { title: string; plays: number; avg_minutes: number }[] } | null>(null)
  const load = useCallback(() => {
    api.get<Res[]>('/library/tables', { params: { day } }).then(r => setRows(r.data)).catch(() => setRows([]))
    api.get('/library/tables/stats').then(r => setStats(r.data)).catch(() => {})
  }, [day])
  useEffect(() => { load() }, [load])
  const act = async (id: number, what: 'arrive' | 'no-show') => {
    const table = what === 'arrive' ? window.prompt('¿En qué mesa? (opcional)') ?? '' : ''
    try { await api.post(`/library/tables/${id}/${what}`, what === 'arrive' ? { table_label: table || null } : {}); toast(what === 'arrive' ? 'Visita abierta en «En mesa»' : 'Marcada como no llegaron'); load() } catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3"><input type="date" value={day} onChange={e => setDay(e.target.value)} className="border dark:border-gray-700 dark:bg-gray-800 rounded px-2 py-1.5 text-sm" />
        <span className="text-sm text-gray-500">Es un aviso del cliente, no una garantía; a los 15 minutos sin llegar se marca sola como «no llegaron».</span></div>
      {rows.length === 0 ? <p className="text-sm text-gray-500">Nadie apartó mesa este día.</p> : (
        <table className="w-full text-sm bg-white dark:bg-gray-800 rounded"><tbody>{rows.map(r => (
          <tr key={r.id} className="border-t dark:border-gray-700">
            <td className="p-2 font-mono">{r.start_time}</td><td className="p-2">{r.customer_name}<span className="block text-xs text-gray-500">{r.people} personas · {r.hours} h{r.note ? ` · ${r.note}` : ''}</span></td>
            <td className="p-2 text-xs">{RES_STATUS[r.status] ?? r.status}</td>
            <td className="p-2 text-right whitespace-nowrap">{r.status === 'booked' && <>
              <button onClick={() => act(r.id, 'arrive')} className="text-indigo-500 text-xs mr-3 hover:underline">Llegaron</button>
              <button onClick={() => act(r.id, 'no-show')} className="text-gray-500 text-xs hover:underline">No llegaron</button></>}</td>
          </tr>))}</tbody></table>
      )}
      {stats && (stats.arrived + stats.no_show > 0) && (
        <div className="bg-white dark:bg-gray-800 rounded p-3 text-sm">
          <p><b>Últimos 30 días:</b> {stats.arrived} llegaron, {stats.no_show} no llegaron{stats.show_rate_pct != null ? ` (${stats.show_rate_pct} % llega)` : ''}{stats.avg_visit_minutes != null ? ` · se quedan ${stats.avg_visit_minutes} min en promedio` : ''}.</p>
          {stats.games.length > 0 && <p className="text-xs text-gray-500 mt-1">Lo que juegan: {stats.games.map(g => `${g.title} (${g.plays}, ~${g.avg_minutes} min)`).join(' · ')}</p>}
        </div>
      )}
    </div>
  )
}
