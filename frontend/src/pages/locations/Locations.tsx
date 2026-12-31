// Staff: drawers, stacks and binders (E5) with the "Acomodar" planner that files «Sin ubicar» into stacks.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../../services/api'
import { useGames } from '../../services/games'
import { useToast } from '../../components/Toast'
import { useConfirm } from '../../components/ConfirmDialog'
import { errorText } from '../pos/util'
import { CardLabel, LocationLabel } from '../products/Label'
import { Modal } from '../pos/ShiftBar'

interface Loc { id: number; kind: string; parent_id: number | null; code: string; label: string | null; game_id: string | null; tier: string | null; active: boolean; skus: number; units: number; state?: string }
interface Tree { locations: Loc[]; stack_capacity: number; stack_refill_below: number; drawer_capacity: number }
interface PlanStack { code: string; label: string | null; new: boolean; before: number; from: number; to: number; items: { sku_id: number; name: string; qty: number }[] }
interface AutoPlan {
  groups: { game_id: string | null; drawer: { code: string; label: string | null; new: boolean }; stacks: { code: string; new: boolean; before: number; from: number; to: number; cards: number; items: { sku_id: number; name: string; qty: number }[] }[]
            binders: { code: string | null; tier: string; qty: number; name: string }[]; units_to_stacks: number; units_to_binders: number; drawer_full: boolean }[]
  new_drawers: { code: string; label: string }[]; new_binders: { code: string; label: string; tier: string }[]; moved: number; left: number
}
interface Plan { drawer: { code: string; label: string | null }; stacks: PlanStack[]; binders: { sku_id: number; name: string; qty: number; tier: string; game_id: string | null; code: string | null; label: string | null }[]
  units_to_stacks: number; units_to_binders: number; missing_binders: string[]; drawer_full: boolean }

const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1.5 text-sm disabled:opacity-40'
const btn2 = 'border dark:border-gray-700 rounded px-3 py-1.5 text-sm hover:border-indigo-500'
const TIER: Record<string, string> = { special: 'Especial', super: 'Súper' }
const STATE: Record<string, string> = { full: 'llena', refill: 'por rellenar', ok: '' }

export default function Locations() {
  const toast = useToast()
  const confirm = useConfirm()
  const games = useGames()
  const [tree, setTree] = useState<Tree | null>(null)
  const [open, setOpen] = useState<Loc | null>(null)
  const [contents, setContents] = useState<{ sku_id: number; code: string; name: string; qty: number }[]>([])
  const [newDrawer, setNewDrawer] = useState({ label: '', game_id: '' })
  const [newBinder, setNewBinder] = useState({ label: '', game_id: '', tier: 'special' })
  const [pf, setPf] = useState({ drawer: '', game: '' })
  const [plan, setPlan] = useState<Plan | null>(null)
  const [auditing, setAuditing] = useState(false)
  const [print, setPrint] = useState<{ kind: 'places' | 'cards'; places: Loc[] } | null>(null)
  const load = useCallback(() => api.get<Tree>('/locations').then(r => setTree(r.data)), [])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (open) api.get(`/locations/${open.id}/contents`).then(r => setContents(r.data)) }, [open])
  const create = async (body: Record<string, unknown>) => { try { const { data } = await api.post('/locations', body); toast(`Creado ${data.code}`); load(); return data } catch (e) { toast(errorText(e), 'error') } }
  const ask = async () => { setPlan(null); try { const { data } = await api.post('/locations/plan', { drawer_id: Number(pf.drawer), game_id: pf.game || null }); setPlan(data) } catch (e) { toast(errorText(e), 'error') } }
  const apply = async () => {
    if (!plan || !(await confirm({ message: `¿Mover ${plan.units_to_stacks} cartas a las pilas y ${plan.binders.filter(b => b.code).reduce((n, b) => n + b.qty, 0)} a carpetas?`, confirmText: 'Acomodar' }))) return
    try { const { data } = await api.post('/locations/plan/apply', { drawer_id: Number(pf.drawer), game_id: pf.game || null }); toast(`Se acomodaron ${data.moved} cartas`); setPlan(null); load() } catch (e) { toast(errorText(e), 'error') }
  }
  if (!tree) return <p className="p-6 text-gray-500">Cargando…</p>
  const L = tree.locations
  const hold = L.find(l => l.kind === 'holding')
  const drawers = L.filter(l => l.kind === 'drawer' && l.active)
  const binders = L.filter(l => l.kind === 'binder' || l.kind === 'case')
  const gname = (id: string | null) => (id ? games.find(g => g.id === id)?.label ?? id : null)
  const row = (l: Loc) => (
    <button key={l.id} onClick={() => setOpen(l)} className={`w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left hover:bg-indigo-600/10 ${open?.id === l.id ? 'bg-indigo-600/15' : ''}`}>
      <span className="font-mono w-20">{l.code}</span><span className="flex-1 truncate">{l.label ?? ''}{l.tier && ` · ${TIER[l.tier]}`}{l.game_id && <span className="text-gray-500"> · {gname(l.game_id)}</span>}</span>
      <span className={`text-xs ${l.state === 'full' ? 'text-red-500' : l.state === 'refill' ? 'text-amber-500' : 'text-gray-500'}`}>{l.units}{l.kind === 'stack' ? `/${tree.stack_capacity}` : ''} {STATE[l.state ?? ''] ?? ''}</span>
    </button>
  )
  return (
    <div className="p-6 max-w-6xl space-y-5">
      <div className="flex flex-wrap items-baseline gap-3">
        <h1 className="text-2xl font-bold mr-auto">Ubicaciones</h1>
        <span className="text-sm text-gray-500">Pilas de {tree.stack_capacity} · rellenar con menos de {tree.stack_refill_below} · ajustes en Configuración → Ubicaciones</span>
      </div>

      <AutoSort waiting={hold?.units ?? 0} gname={gname} onDone={load} />

      <details className="bg-white dark:bg-gray-800 rounded p-4">
        <summary className="cursor-pointer font-semibold">Acomodar en un cajón específico <span className="text-sm font-normal text-gray-500">(manual)</span></summary>
      <section className="space-y-3 mt-3">
        <div className="flex flex-wrap items-end gap-2">
          <p className="font-semibold w-full">Acomodar «Sin ubicar» <span className="text-sm font-normal text-gray-500">({hold?.units ?? 0} cartas esperando)</span></p>
          <label className="text-xs text-gray-500">Cajón<select value={pf.drawer} onChange={e => setPf({ ...pf, drawer: e.target.value })} className={`${field} block mt-1 min-w-48`}>
            <option value="">— Elige —</option>{drawers.map(d => <option key={d.id} value={d.id}>{d.code}{d.label ? ` · ${d.label}` : ''}{d.game_id ? ` (${gname(d.game_id)})` : ''}</option>)}</select></label>
          <label className="text-xs text-gray-500">Solo un juego (opcional)<select value={pf.game} onChange={e => setPf({ ...pf, game: e.target.value })} className={`${field} block mt-1`}>
            <option value="">Todos mezclados</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}</select></label>
          <button disabled={!pf.drawer} onClick={ask} className={btn}>Ver plan</button>
          {plan && <button disabled={!plan.units_to_stacks && !plan.binders.some(b => b.code)} onClick={apply} className={btn}>Aplicar</button>}
        </div>
        {plan && (
          <div className="text-sm space-y-2">
            {plan.stacks.length === 0 && plan.binders.length === 0 && <p className="text-gray-500">No hay cartas por acomodar con este filtro.</p>}
            {plan.stacks.length > 0 && <p className="text-gray-500">Toma la pila en el orden de la lista (por juego y nombre) y córtala así:</p>}
            <ol className="space-y-1">{plan.stacks.map(s => (
              <li key={s.code} className="border dark:border-gray-700 rounded p-2">
                <b>Cartas {s.from}–{s.to}</b> → <span className="font-mono">{s.code}</span>{s.new && <span className="text-xs ml-1 text-indigo-400">(pila nueva)</span>}
                {s.before > 0 && <span className="text-xs text-gray-500"> · ya tiene {s.before}</span>}
                <details className="text-xs text-gray-500 mt-1"><summary className="cursor-pointer">{s.items.length} cartas distintas</summary>{s.items.map(i => <div key={i.sku_id}>{i.qty}× {i.name}</div>)}</details>
              </li>))}</ol>
            {plan.binders.length > 0 && <div className="border border-amber-500/40 rounded p-2">
              <p className="font-semibold">Aparta para carpetas ({plan.units_to_binders})</p>
              {plan.binders.map(b => <p key={b.sku_id} className="text-xs">{b.qty}× {b.name} → {b.code ? <span className="font-mono">{b.code}</span> : <span className="text-amber-500">falta carpeta {TIER[b.tier]} de {gname(b.game_id) ?? 'ese juego'} (se queda en Sin ubicar)</span>}</p>)}
            </div>}
            {plan.drawer_full && <p className="text-amber-500 text-xs">⚠ El cajón pasaría de {tree.drawer_capacity} pilas: considera otro cajón.</p>}
          </div>
        )}
      </section>
      </details>

      <BinderReport onMoved={load} />

      <div className="grid md:grid-cols-[1fr_1fr] gap-4 items-start">
        <section className="bg-white dark:bg-gray-800 rounded py-2">
          {hold && row(hold)}
          {drawers.map(d => (
            <div key={d.id} className="border-t dark:border-gray-700 mt-1 pt-1">
              {row(d)}
              <div className="pl-6">{L.filter(s => s.parent_id === d.id && s.active).map(row)}
                <button onClick={() => create({ kind: 'stack', parent_id: d.id })} className="text-xs text-indigo-500 px-3 py-1">+ pila</button></div>
            </div>))}
          <div className="border-t dark:border-gray-700 p-3 flex flex-wrap gap-2 items-end">
            <input value={newDrawer.label} onChange={e => setNewDrawer({ ...newDrawer, label: e.target.value })} placeholder="Nombre del cajón (ej. Mueble 1 arriba)" className={`${field} flex-1 min-w-40`} />
            <select value={newDrawer.game_id} onChange={e => setNewDrawer({ ...newDrawer, game_id: e.target.value })} className={field}><option value="">Juegos mezclados</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}</select>
            <button onClick={() => create({ kind: 'drawer', label: newDrawer.label || null, game_id: newDrawer.game_id || null }).then(() => setNewDrawer({ label: '', game_id: '' }))} className={btn2}>+ Cajón</button>
          </div>
        </section>

        <div className="space-y-4">
          <section className="bg-white dark:bg-gray-800 rounded py-2">
            <p className="px-3 py-1 text-xs text-gray-500 uppercase">Carpetas (una por juego y nivel)</p>
            {binders.map(row)}
            <div className="border-t dark:border-gray-700 p-3 flex flex-wrap gap-2">
              <input value={newBinder.label} onChange={e => setNewBinder({ ...newBinder, label: e.target.value })} placeholder="Nombre (ej. Riftbound especial)" className={`${field} flex-1 min-w-40`} />
              <select value={newBinder.game_id} onChange={e => setNewBinder({ ...newBinder, game_id: e.target.value })} className={field}><option value="">— Juego —</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}</select>
              <select value={newBinder.tier} onChange={e => setNewBinder({ ...newBinder, tier: e.target.value })} className={field}><option value="special">Especial</option><option value="super">Súper</option></select>
              <button disabled={!newBinder.game_id} onClick={() => create({ kind: 'binder', ...newBinder }).then(() => setNewBinder({ label: '', game_id: '', tier: 'special' }))} className={btn2}>+ Carpeta</button>
            </div>
          </section>
          {open && <section className="bg-white dark:bg-gray-800 rounded p-3 text-sm">
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <p className="font-semibold mr-auto"><span className="font-mono">{open.code}</span> {open.label} · {open.units} cartas</p>
              {open.kind !== 'holding' && <button onClick={() => setPrint({ kind: 'places', places: open.kind === 'drawer' ? [open, ...L.filter(x => x.parent_id === open.id && x.active)] : [open] })} className={btn2}>Etiqueta{open.kind === 'drawer' ? 's del cajón y sus pilas' : ''}</button>}
              {contents.length > 0 && <button onClick={() => setPrint({ kind: 'cards', places: [open] })} className={btn2}>Etiquetas de cartas ({open.units})</button>}
              {['stack', 'binder', 'case'].includes(open.kind) && <button onClick={() => setAuditing(a => !a)} className={btn2}>Auditar</button>}
              {['stack', 'binder', 'case'].includes(open.kind) && open.units > 0 && <button onClick={async () => {
                if (!(await confirm({ message: `¿Deshacer ${open.code}? Sus ${open.units} cartas pasan a «Sin ubicar» para acomodarlas de nuevo. La pila conserva su código.`, confirmText: 'Deshacer', danger: true }))) return
                try { const { data } = await api.post(`/locations/${open.id}/disband`); toast(`${data.moved} cartas a «Sin ubicar»`); setOpen({ ...open, units: 0 }); setContents([]); load() } catch (e) { toast(errorText(e), 'error') }
              }} className="text-xs text-red-500 hover:underline">Deshacer pila</button>}
            </div>
            {auditing && <Audit loc={open} onDone={() => { setAuditing(false); load(); api.get(`/locations/${open.id}/contents`).then(r => setContents(r.data)) }} />}
            {contents.length === 0 ? <p className="text-gray-500">Vacía.</p> : <ul className="max-h-80 overflow-y-auto space-y-0.5">{contents.map(c => <li key={c.sku_id}>{c.qty}× {c.name} <span className="text-xs text-gray-500">{c.code}</span></li>)}</ul>}
          </section>}
        </div>
      </div>
      {print && <PrintDialog kind={print.kind} places={print.places} cards={contents} drawers={L} onClose={() => setPrint(null)} />}
    </div>
  )
}

function PrintDialog({ kind, places, cards, drawers, onClose }: {
  kind: 'places' | 'cards'; places: Loc[]; cards: { sku_id: number; code: string; name: string; qty: number }[]; drawers: Loc[]; onClose: () => void
}) {
  const [tape, setTape] = useState<'62' | '102'>(() => (localStorage.getItem('s7_label_tape') as '62' | '102') || '62')
  const parent = (l: Loc) => drawers.find(d => d.id === l.parent_id)
  const items = kind === 'places'
    ? places.map(l => <LocationLabel key={l.id} code={l.code} label={l.label ?? (l.kind === 'stack' ? `Pila ${l.code.split('-S')[1]}` : null)} tape={tape}
        sub={l.kind === 'stack' ? `en ${parent(l)?.label ?? parent(l)?.code ?? ''}` : l.tier ? `Carpeta ${TIER[l.tier]}` : null} />)
    : cards.flatMap(c => Array.from({ length: c.qty }, (_, i) => <CardLabel key={`${c.sku_id}-${i}`} code={c.code} name={c.name} tape={tape} />))
  const go = () => { document.documentElement.dataset.printPaper = `label-${tape}`; window.print() }
  return (
    <Modal title={kind === 'places' ? 'Etiquetas de ubicación' : 'Etiquetas de cartas (sin precio)'} onClose={onClose} wide>
      <div className="flex flex-wrap items-center gap-3 mb-3 text-sm">
        <select value={tape} onChange={e => { setTape(e.target.value as '62' | '102'); localStorage.setItem('s7_label_tape', e.target.value) }} className={field}>
          <option value="62">Brother 62 mm continua</option><option value="102">Brother 102 mm continua</option></select>
        <button onClick={go} className={`${btn} ml-auto`}>Imprimir {items.length}</button>
      </div>
      {kind === 'cards' && <p className="text-xs text-gray-500 mb-2">Sin precio impreso: el código de barras es el código del producto y la caja cobra el precio vigente. Al cambiar precios no hay que reimprimir.</p>}
      <div className="flex flex-wrap gap-3 bg-gray-200 p-3 rounded max-h-[50vh] overflow-y-auto">{items.slice(0, 12)}</div>
      <p className="text-xs text-gray-500 mt-2">En el diálogo de impresión elige la QL-1110NWB, márgenes «ninguno» y escala 100 %.</p>
      <div id="s7-print" aria-hidden className="s7-labels">{items}</div>
    </Modal>
  )
}

interface AuditRow { sku_id: number; code: string; name: string; recorded: number; counted: number; diff: number; single: boolean }

/** Scan every card of the place (each scan = one card), see the differences, accept the ones that are real. */
function Audit({ loc, onDone }: { loc: Loc; onDone: () => void }) {
  const toast = useToast()
  const [codes, setCodes] = useState<string[]>([])
  const [input, setInput] = useState('')
  const [res, setRes] = useState<{ rows: AuditRow[]; unknown: string[]; scanned: number; differences: number } | null>(null)
  const [accept, setAccept] = useState<Set<number>>(new Set())
  const scan = (e: React.KeyboardEvent<HTMLInputElement>) => { if (e.key === 'Enter' && input.trim()) { setCodes(c => [...c, input.trim()]); setInput(''); setRes(null) } }
  const compare = async () => {
    try { const { data } = await api.post(`/locations/${loc.id}/audit`, { codes }); setRes(data); setAccept(new Set(data.rows.filter((r: AuditRow) => r.diff && r.single).map((r: AuditRow) => r.sku_id))) } catch (e) { toast(errorText(e), 'error') }
  }
  const apply = async () => {
    try { const { data } = await api.post(`/locations/${loc.id}/audit`, { codes, accept: [...accept] }); toast(`Auditoría aplicada: ${data.changed} cartas ajustadas`); onDone() } catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <div className="border dark:border-gray-700 rounded p-3 mb-3 space-y-2">
      <p className="text-xs text-gray-500">Escanea la etiqueta de cada carta de {loc.code} (una lectura = una carta) o escribe su código y Enter.</p>
      <div className="flex gap-2"><input autoFocus value={input} onChange={e => setInput(e.target.value)} onKeyDown={scan} placeholder="Escanea…" className={`${field} flex-1`} />
        <span className="text-sm self-center">{codes.length} leídas</span>
        {codes.length > 0 && <button onClick={() => { setCodes(c => c.slice(0, -1)); setRes(null) }} className="text-xs text-gray-500">↺ última</button>}</div>
      <button onClick={compare} className={btn}>Comparar con lo registrado</button>
      {res && <>
        {res.unknown.length > 0 && <p className="text-xs text-amber-500">Códigos que no reconocemos: {res.unknown.join(', ')}</p>}
        {res.differences === 0 ? <p className="text-sm text-green-600">Todo cuadra ({res.scanned} cartas).</p> : (
          <table className="w-full text-xs"><thead><tr className="text-left text-gray-500"><th /><th>Carta</th><th>Registro</th><th>Contadas</th><th>Diferencia</th></tr></thead>
            <tbody>{res.rows.filter(r => r.diff).map(r => (
              <tr key={r.sku_id} className="border-t dark:border-gray-700">
                <td><input type="checkbox" disabled={!r.single} checked={accept.has(r.sku_id)} onChange={() => setAccept(a => { const n = new Set(a); if (n.has(r.sku_id)) n.delete(r.sku_id); else n.add(r.sku_id); return n })} /></td>
                <td>{r.name} <span className="text-gray-500">{r.code}</span></td><td>{r.recorded}</td><td>{r.counted}</td>
                <td className={r.diff > 0 ? 'text-green-600' : 'text-red-500'}>{r.diff > 0 ? `+${r.diff} encontrada` : `${r.diff} faltante`}</td>
              </tr>))}</tbody></table>
        )}
        {res.differences > 0 && <button disabled={accept.size === 0} onClick={apply} className={btn}>Aceptar {accept.size} correcciones</button>}
        {res.differences > 0 && <p className="text-xs text-gray-500">Lo que no marques se queda como estaba. Lo aceptado cambia la existencia y queda en Actividad.</p>}
      </>}
    </div>
  )
}

interface Move { sku_id: number; code: string; name: string; qty: number; market_cents: number; from_id: number; from_code: string; to_tier: string | null; to_id: number | null; to_code: string | null }
type Report = Record<'to_binder' | 'upgrade' | 'downgrade' | 'to_stacks', Move[]> & { total: number }
const GROUPS: [keyof Omit<Report, 'total'>, string][] = [['to_binder', 'Subir a carpeta'], ['upgrade', 'Pasar a súper'], ['downgrade', 'Bajar a especial'], ['to_stacks', 'Regresar a las pilas']]

/** Weekly binder move report (E5 R11): what to move after the week's market changes. */
function BinderReport({ onMoved }: { onMoved: () => void }) {
  const toast = useToast()
  const [r, setR] = useState<Report | null>(null)
  const [open, setOpen] = useState(false)
  const load = useCallback(() => api.get<Report>('/locations/binder-report').then(x => setR(x.data)), [])
  useEffect(() => { load() }, [load])
  const hold = async () => (await api.get<Tree>('/locations')).data.locations.find(l => l.kind === 'holding')!.id
  const move = async (m: Move) => {
    try {
      const to = m.to_id ?? (m.to_tier === null ? await hold() : null)
      if (!to) return toast(`Falta una carpeta ${m.to_tier === 'super' ? 'súper' : 'especial'} de ese juego`, 'error')
      await api.post('/locations/move', { sku_id: m.sku_id, from_id: m.from_id, to_id: to, qty: m.qty }); toast(`Movida: ${m.name}`); load(); onMoved()
    } catch (e) { toast(errorText(e), 'error') }
  }
  if (!r || r.total === 0) return <p className="text-sm text-gray-500">Carpetas al día: ninguna carta tiene que cambiar de lugar por su precio de mercado.</p>
  return (
    <section className="bg-white dark:bg-gray-800 rounded p-4">
      <button onClick={() => setOpen(o => !o)} className="w-full flex justify-between font-semibold">
        <span>Movimientos de carpetas <span className="text-amber-500">· {r.total}</span> <span className="text-xs font-normal text-gray-500">(precio de mercado; se revisa cada lunes)</span></span><span>{open ? '▴' : '▾'}</span>
      </button>
      {open && <div className="grid md:grid-cols-2 gap-4 mt-3 text-sm">
        {GROUPS.map(([k, title]) => r[k].length > 0 && (
          <div key={k}><p className="text-xs text-gray-500 uppercase mb-1">{title} ({r[k].length})</p>
            <ul className="space-y-1">{r[k].map(m => (
              <li key={`${m.sku_id}-${m.from_id}`} className="flex items-center gap-2">
                <span className="flex-1 truncate">{m.qty}× {m.name} <span className="text-xs text-gray-500">${(m.market_cents / 100).toLocaleString('es-MX')}</span></span>
                <span className="font-mono text-xs">{m.from_code} → {m.to_code ?? (m.to_tier ? '¿carpeta?' : 'Sin ubicar')}</span>
                <button onClick={() => move(m)} className="text-xs text-indigo-500 hover:underline">Hecho</button>
              </li>))}</ul></div>))}
        <p className="text-xs text-gray-500 md:col-span-2">«Hecho» registra el cambio cuando ya moviste la carta. Las que regresan a las pilas quedan en «Sin ubicar» para acomodarlas con «Acomodar».</p>
      </div>}
    </section>
  )
}


/** «Acomodar todo»: one button that sorts every card in «Sin ubicar» the recommended way, with a preview first. */
function AutoSort({ waiting, gname, onDone }: { waiting: number; gname: (id: string | null) => string | null; onDone: () => void }) {
  const toast = useToast()
  const [p, setP] = useState<AutoPlan | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async (apply: boolean) => {
    setBusy(true)
    try {
      const { data } = await api.post<AutoPlan>(apply ? '/locations/auto-plan/apply' : '/locations/auto-plan')
      if (apply) { toast(`Listo: ${data.moved} cartas acomodadas`); setP(null); onDone() } else setP(data)
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  return (
    <section className="bg-white dark:bg-gray-800 rounded p-4 space-y-3 border-l-4 border-indigo-500">
      <div className="flex flex-wrap items-center gap-3">
        <div className="mr-auto">
          <p className="font-semibold">Acomodar todo <span className="text-sm font-normal text-gray-500">· {waiting} cartas en «Sin ubicar»</span></p>
          <p className="text-sm text-gray-500 max-w-2xl">Cuando recibes o escaneas cartas quedan en «Sin ubicar». Aquí se acomodan solas: un cajón por juego, pilas de 100 en orden alfabético y las caras a su carpeta. Si falta un cajón o una carpeta, se crea. Primero ves el plan; nada se mueve hasta que lo apliques.</p>
        </div>
        <button disabled={busy || !waiting} onClick={() => run(false)} className={btn}>{p ? 'Volver a calcular' : 'Ver cómo quedaría'}</button>
        {p && p.moved > 0 && <button disabled={busy} onClick={() => run(true)} className="bg-green-600 hover:bg-green-700 text-white rounded px-3 py-1.5 text-sm disabled:opacity-40">Aplicar y crear lo que falta</button>}
      </div>
      {p && (
        <div className="text-sm space-y-3">
          {p.moved === 0 && <p className="text-gray-500">No hay cartas por acomodar.</p>}
          {(p.new_drawers.length > 0 || p.new_binders.length > 0) && (
            <p className="text-indigo-500">Se crearán: {[...p.new_drawers.map(d => `cajón ${d.code} (${d.label})`), ...p.new_binders.map(b => `carpeta ${b.code} (${b.label})`)].join(' · ')}. Imprime sus etiquetas después.</p>
          )}
          {p.groups.map(g => (
            <div key={g.game_id ?? '-'} className="border dark:border-gray-700 rounded p-3">
              <p className="font-semibold">{gname(g.game_id) ?? 'Sin juego'} → cajón <span className="font-mono">{g.drawer.code}</span>{g.drawer.label ? ` · ${g.drawer.label}` : ''}{g.drawer.new && <span className="text-xs text-indigo-400 ml-1">(nuevo)</span>}
                <span className="font-normal text-gray-500"> · {g.units_to_stacks} a pilas{g.units_to_binders ? ` · ${g.units_to_binders} a carpeta` : ''}</span></p>
              {g.stacks.length > 0 && <>
                <p className="text-xs text-gray-500 mt-1">Saca estas cartas de la caja de «Sin ubicar» y ponlas en cada pila en este orden (alfabético). La etiqueta de cada carta trae su código.</p>
                <div className="mt-2 grid md:grid-cols-2 gap-2">{g.stacks.map(st => (
                  <div key={st.code} className="border dark:border-gray-700 rounded p-2">
                    <p className="text-xs"><span className="font-mono font-semibold">{st.code}</span>{st.new ? <span className="text-indigo-400"> · pila nueva</span> : st.before ? <span className="text-gray-500"> · ya tiene {st.before}, pon estas detrás</span> : null}
                      <span className="text-gray-500"> · {st.to - st.from + 1} cartas</span></p>
                    <ol className="mt-1 text-xs space-y-0.5 max-h-56 overflow-y-auto">{st.items.map((it, k) => (
                      <li key={`${it.sku_id}-${k}`} className="flex gap-2"><span className="font-mono text-gray-500 w-8 text-right">{it.qty}×</span><span className="truncate">{it.name}</span></li>
                    ))}</ol>
                  </div>
                ))}</div>
              </>}
              {g.binders.length > 0 && <p className="text-xs mt-1 text-amber-600">Aparta para carpeta: {g.binders.map(b => `${b.qty}× ${b.name} → ${b.code ?? 'carpeta nueva'}`).join(' · ')}</p>}
              {g.drawer_full && <p className="text-xs text-amber-500 mt-1">⚠ Este cajón quedaría muy lleno; después puedes mover pilas a otro cajón.</p>}
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
