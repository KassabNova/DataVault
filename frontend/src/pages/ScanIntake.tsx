// E5 task 11 (R6, R7): scanner intake. Start a batch for one sorted pile (game, condition, language),
// feed the fi-8170 with the «Cartas» profile (docs/SCANNER.md), review only the cards the system isn't
// sure about with the keyboard, then close (checks) and commit to stock. Filing into stacks is «Acomodar».
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../services/api'
import { useGames } from '../services/games'
import { useToast } from '../components/Toast'
import { useConfirm } from '../components/ConfirmDialog'
import { errorText } from './pos/util'

interface Cand { card_id: string; name: string | null }
interface Item {
  id: number; seq: number; original_name: string; status: string; decision: string | null; set_code: string | null; number: string | null
  candidates: Cand[]; card_id: string | null; card_name: string | null; condition: string; language: string; finish: string
  removed: boolean; error: string | null; image_score: number | null; reasons: string[]; image_url: string
}
interface Counts { files: number; cards: number; pending: number; accept: number; review: number; problems: number; removed: number }
interface Batch { id: number; status: string; kind: string; game_id: string; condition: string; language: string; finish: string; expected_count: number | null; counts: Counts; items?: Item[] }

const CONDS = ['NM', 'LP', 'MP', 'HP', 'DMG']
const LANGS: [string, string][] = [['en', 'Inglés'], ['es', 'Español'], ['ja', 'Japonés'], ['fr', 'Francés'], ['de', 'Alemán'], ['it', 'Italiano'], ['pt', 'Portugués'], ['ko', 'Coreano'], ['zhs', 'Chino']]
const STATUS: Record<string, string> = {
  pending: 'Reconociendo…', blank: 'Hoja en blanco', card_back: 'Reverso', no_card_detected: 'No se encontró la carta', multiple_cards: 'Dos cartas (doble alimentación)',
  bad_shape: 'Forma rara (¿cartas encimadas?)', unreadable: 'Archivo ilegible', error: 'Error',
}
const REASON: Record<string, string> = {
  no_code: 'no se leyó el código', code_not_found: 'código no está en el catálogo', image_mismatch: 'la imagen no coincide',
  image_unavailable: 'sin imagen del catálogo', ambiguous_printing: 'varias impresiones',
}
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1.5 text-sm disabled:opacity-40'
const btn2 = 'border dark:border-gray-700 rounded px-3 py-1.5 text-sm hover:border-indigo-500 disabled:opacity-40'
const needsLook = (i: Item) => !i.removed && (i.status === 'pending' ? false : i.status !== 'ok' ? !['blank', 'card_back', 'unreadable'].includes(i.status) : i.decision !== 'accept')

export default function ScanIntake() {
  const [list, setList] = useState<{ batches: Batch[]; unassigned_files: number } | null>(null)
  const load = useCallback(() => api.get('/scan-batches').then(r => setList(r.data)), [])
  useEffect(() => { load() }, [load])
  const open = list?.batches.find(b => b.status === 'open' || b.status === 'closed')
  if (!list) return <p className="p-6 text-gray-500">Cargando…</p>
  return (
    <div className="p-4 lg:p-6 max-w-7xl">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Escanear cartas</h1>
        <a href="https://github.com/KassabNova/DataVault/blob/main/docs/SCANNER.md" target="_blank" rel="noreferrer" className="text-xs text-indigo-500">Cómo configurar el escáner</a>
      </div>
      {list.unassigned_files > 0 && <p className="text-xs text-amber-500 mb-3">{list.unassigned_files} archivos llegaron sin lote abierto (en <code>scans/unassigned</code>). Vuelve a escanearlos con un lote abierto.</p>}
      <Progress key={list.batches.map(b => `${b.id}${b.status}`).join()} />
      {open ? <BatchView id={open.id} onDone={load} /> : <StartForm onStarted={load} />}
      <Recent batches={list.batches.filter(b => b.id !== open?.id)} />
    </div>
  )
}

interface Prog {
  initial_load: { committed: number; rejected: number; cards: number; by_game: Record<string, number> }
  intake: { committed: number; cards: number }
  unfiled: number; filed: number; stacks: number; drawers: number; stacks_needed_for_unfiled: number; stack_capacity: number; drawer_capacity: number
  calibration: Record<string, number>; calibration_target: number
}

/** E5 task 15 and task 1: how the initial load goes, what still needs filing, and the calibration set. */
function Progress() {
  const [p, setP] = useState<Prog | null>(null)
  const [showCal, setShowCal] = useState(false)
  const [goal, setGoal] = useState(() => localStorage.getItem('s7_initial_goal') ?? '15000')
  useEffect(() => { api.get<Prog>('/scan-batches/progress').then(r => setP(r.data)).catch(() => {}) }, [])
  if (!p) return null
  const il = p.initial_load
  const g = Number(goal) || 0
  const pct = g ? Math.min(100, Math.round(il.cards * 100 / g)) : 0
  const freeStacks = p.drawers * p.drawer_capacity - p.stacks
  return (
    <section className="grid md:grid-cols-3 gap-3 mb-4 text-sm">
      <div className="bg-white dark:bg-gray-800 rounded p-4">
        <p className="text-xs font-semibold text-gray-500 uppercase mb-1">Carga inicial</p>
        <p><b className="text-xl">{il.cards.toLocaleString('es-MX')}</b> de <input value={goal} onChange={e => { setGoal(e.target.value.replace(/\D/g, '')); localStorage.setItem('s7_initial_goal', e.target.value.replace(/\D/g, '')) }} className="w-20 bg-transparent border-b dark:border-gray-600 text-right" inputMode="numeric" /> cartas</p>
        <div className="h-2 bg-gray-200 dark:bg-gray-700 rounded mt-2"><div className="h-2 bg-indigo-500 rounded" style={{ width: `${pct}%` }} /></div>
        <p className="text-xs text-gray-500 mt-1">{pct} % · {il.committed} {il.committed === 1 ? "lote" : "lotes"}{il.rejected ? ` · ${il.rejected} rechazados` : ''}{Object.keys(il.by_game).length ? ' · ' + Object.entries(il.by_game).map(([k, v]) => `${k} ${v.toLocaleString('es-MX')}`).join(' · ') : ''}</p>
      </div>
      <div className="bg-white dark:bg-gray-800 rounded p-4">
        <p className="text-xs font-semibold text-gray-500 uppercase mb-1">Por acomodar</p>
        <p><b className="text-xl">{p.unfiled.toLocaleString('es-MX')}</b> cartas en «Sin ubicar» · {p.filed.toLocaleString('es-MX')} ya en pilas y carpetas</p>
        <p className="text-xs text-gray-500 mt-1">Necesitan ~{p.stacks_needed_for_unfiled} pilas de {p.stack_capacity}. Hay {p.stacks} pilas en {p.drawers} cajones{p.drawers ? ` (caben ${Math.max(0, freeStacks)} más)` : ''}.</p>
        {p.drawers > 0 && p.stacks_needed_for_unfiled > freeStacks && <p className="text-xs text-amber-500">No caben: agrega cajones en Ubicaciones.</p>}
        {p.unfiled > 0 && <Link to="/tienda/ubicaciones" className="text-xs text-indigo-500">Acomodar →</Link>}
      </div>
      <div className="bg-white dark:bg-gray-800 rounded p-4">
        <p className="text-xs font-semibold text-gray-500 uppercase mb-1">Calibración</p>
        {['riftbound', 'mtg', 'pokemon'].map(k => <p key={k} className="flex justify-between"><span>{k}</span><span className={(p.calibration[k] ?? 0) >= p.calibration_target ? 'text-green-600' : 'text-gray-500'}>{p.calibration[k] ?? 0} / {p.calibration_target}</span></p>)}
        <p className="text-xs text-gray-500 mt-1">Cartas revisadas con su carta correcta, para medir y ajustar el reconocimiento.</p>
        {Object.values(p.calibration).some(n => n > 0) && <button onClick={() => setShowCal(v => !v)} className="text-xs text-indigo-500 mt-1">{showCal ? 'Ocultar' : 'Ver y corregir'}</button>}
      </div>
      {showCal && <CalibrationList onChange={() => api.get<Prog>('/scan-batches/progress').then(r => setP(r.data))} />}
    </section>
  )
}

interface Sample { id: number; game_id: string; card_id: string; card_name: string | null; source: string; file: string; image_url: string }

/** E5 task 1: review saved samples and delete wrongly labeled ones. */
function CalibrationList({ onChange }: { onChange: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [game, setGame] = useState('riftbound')
  const [rows, setRows] = useState<Sample[] | null>(null)
  const load = useCallback(() => api.get<Sample[]>('/scan-batches/calibration', { params: { game } }).then(r => setRows(r.data)), [game])
  useEffect(() => { load() }, [load])
  const del = async (r: Sample) => {
    if (!(await confirm({ message: `¿Quitar esta muestra (${r.card_name ?? r.card_id}) de la calibración?`, danger: true, confirmText: 'Quitar' }))) return
    try { await api.delete(`/scan-batches/calibration/${r.id}`); toast('Muestra quitada'); load(); onChange() } catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <div className="md:col-span-3 bg-white dark:bg-gray-800 rounded p-4">
      <div className="flex items-center gap-2 mb-2"><p className="font-semibold mr-auto">Muestras de calibración</p>
        <select value={game} onChange={e => setGame(e.target.value)} className={field}><option value="riftbound">Riftbound</option><option value="mtg">MTG</option><option value="pokemon">Pokémon</option></select></div>
      <p className="text-xs text-gray-500 mb-2">Compara cada escaneo con el nombre. Si la carta está mal, quítala: una etiqueta equivocada empeora los umbrales.</p>
      {rows === null ? <p className="text-sm text-gray-500">Cargando…</p> : rows.length === 0 ? <p className="text-sm text-gray-500">Sin muestras de este juego.</p> : (
        <div className="grid grid-cols-3 sm:grid-cols-6 xl:grid-cols-10 gap-2 max-h-[60vh] overflow-y-auto">{rows.map(r => (
          <div key={r.id} className="text-[11px]">
            <img src={r.image_url} alt="" loading="lazy" className="w-full aspect-[63/88] object-cover rounded bg-gray-700" />
            <p className="truncate" title={`${r.card_id} · ${r.file}`}>{r.card_name ?? r.card_id}</p>
            <button onClick={() => del(r)} className="text-red-500">Quitar</button>
          </div>))}</div>)}
    </div>
  )
}

function StartForm({ onStarted }: { onStarted: () => void }) {
  const games = useGames()
  const toast = useToast()
  const last = JSON.parse(localStorage.getItem('s7_scan_defaults') || '{}')
  const [f, setF] = useState({ game_id: last.game_id ?? 'riftbound', condition: last.condition ?? 'NM', language: last.language ?? 'en', finish: 'normal', expected: '', kind: 'intake' })
  const start = async () => {
    try {
      localStorage.setItem('s7_scan_defaults', JSON.stringify({ game_id: f.game_id, condition: f.condition, language: f.language }))
      await api.post('/scan-batches', { game_id: f.game_id, condition: f.condition, language: f.language, finish: f.finish, kind: f.kind, expected_count: f.expected ? Number(f.expected) : null })
      onStarted()
    } catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <section className="bg-white dark:bg-gray-800 rounded p-4 mb-6">
      <p className="font-semibold mb-1">Nuevo lote</p>
      <p className="text-xs text-gray-500 mb-3">Un montón ya separado por juego, condición e idioma. Después mete las cartas boca abajo al fi-8170 con el perfil «Cartas».</p>
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label>Juego<select value={f.game_id} onChange={e => setF({ ...f, game_id: e.target.value })} className={`${field} block`}>{games.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}</select></label>
        <label>Condición<select value={f.condition} onChange={e => setF({ ...f, condition: e.target.value })} className={`${field} block`}>{CONDS.map(c => <option key={c}>{c}</option>)}</select></label>
        <label>Idioma<select value={f.language} onChange={e => setF({ ...f, language: e.target.value })} className={`${field} block`}>{LANGS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Acabado<select value={f.finish} onChange={e => setF({ ...f, finish: e.target.value })} className={`${field} block`}><option value="normal">Normal</option><option value="foil">Foil</option><option value="etched">Etched</option><option value="reverse">Reverse Holo</option><option value="first">1st Edition</option></select></label>
        <label>Cartas en el montón<input value={f.expected} onChange={e => setF({ ...f, expected: e.target.value.replace(/\D/g, '') })} placeholder="opcional" inputMode="numeric" className={`${field} block w-28`} /></label>
        <label className="flex items-center gap-2 pb-2"><input type="checkbox" checked={f.kind === 'initial_load'} onChange={e => setF({ ...f, kind: e.target.checked ? 'initial_load' : 'intake' })} /> Carga inicial</label>
        <button onClick={start} className={btn}>Empezar lote</button>
      </div>
    </section>
  )
}

function BatchView({ id, onDone }: { id: number; onDone: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [b, setB] = useState<Batch | null>(null)
  const [sel, setSel] = useState<number | null>(null)
  const [problems, setProblems] = useState<string[]>([])
  const [search, setSearch] = useState<string | null>(null)
  const [hits, setHits] = useState<{ id: string; name: string; set_id: string; collector_number?: string }[]>([])
  const [done, setDone] = useState<{ cards: number; skus: number; unpriced: number; labeled: number } | null>(null)
  const load = useCallback(() => api.get<Batch>(`/scan-batches/${id}`).then(r => setB(r.data)), [id])
  useEffect(() => { load(); const t = setInterval(load, 1500); return () => clearInterval(t) }, [load])
  const items = useMemo(() => b?.items ?? [], [b])
  const queue = useMemo(() => items.filter(needsLook), [items])
  const cur = items.find(i => i.id === sel) ?? queue[0] ?? null
  const patch = useCallback(async (i: Item, body: Record<string, unknown>) => {
    try { await api.patch(`/scan-batches/${id}/items/${i.id}`, body); await load() } catch (e) { toast(errorText(e), 'error') }
  }, [id, load, toast])
  const [labeled, setLabeled] = useState<Map<number, number>>(new Map())
  const [calib, setCalib] = useState(false)
  const label = useCallback(async (i: Item) => {
    const prev = labeled.get(i.id)
    try {
      if (prev) { await api.delete(`/scan-batches/calibration/${prev}`); setLabeled(m => { const n = new Map(m); n.delete(i.id); return n }); toast('Quitada de calibración'); return }
      const { data } = await api.post(`/scan-batches/${id}/items/${i.id}/label`); setLabeled(m => new Map(m).set(i.id, data.id)); toast('Guardada para calibración')
    } catch (e) { toast(errorText(e), 'error') }
  }, [id, toast, labeled])
  const searchRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (!search || search.length < 2 || !b) return
    const t = setTimeout(() => api.get('/cards/search', { params: { q: search, per_page: 8, game: b.game_id } }).then(r => setHits(r.data)).catch(() => setHits([])), 250)
    return () => clearTimeout(t)
  }, [search, b])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!cur || search !== null || b?.status !== 'open' || (e.target as HTMLElement).tagName === 'INPUT') return
      const at = queue.findIndex(i => i.id === cur.id)
      if (e.key === 'j' || e.key === 'ArrowDown') { setSel(queue[Math.min(queue.length - 1, at + 1)]?.id ?? null); e.preventDefault() }
      else if (e.key === 'k' || e.key === 'ArrowUp') { setSel(queue[Math.max(0, at - 1)]?.id ?? null); e.preventDefault() }
      else if (/^[1-5]$/.test(e.key) && cur.candidates[Number(e.key) - 1]) { patch(cur, { card_id: cur.candidates[Number(e.key) - 1].card_id }); setSel(null) }
      else if (e.key === 'c') patch(cur, { condition: CONDS[(CONDS.indexOf(cur.condition) + 1) % CONDS.length] })
      else if (e.key === 'l') patch(cur, { language: LANGS[(LANGS.findIndex(l => l[0] === cur.language) + 1) % LANGS.length][0] })
      else if (e.key === 'f') patch(cur, { finish: cur.finish === 'foil' ? 'normal' : 'foil' })
      else if (e.key === 'x') { patch(cur, { removed: !cur.removed }); setSel(null) }
      else if (e.key === 'e') label(cur)
      else if (e.key === '/') { setSearch(''); e.preventDefault(); setTimeout(() => searchRef.current?.focus(), 0) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [cur, queue, patch, label, search, b?.status])
  if (!b) return <p className="text-gray-500">Cargando lote…</p>
  const c = b.counts
  const close = async (reject = false) => {
    try { await api.post(`/scan-batches/${id}/close`, { reject }); setProblems([]); await load(); if (reject) { toast('Lote rechazado: pon el montón en la charola de excepciones'); onDone() } }
    catch (e) { const p = (e as { response?: { data?: { detail?: { problems?: string[] } } } }).response?.data?.detail?.problems; if (p) setProblems(p); else toast(errorText(e), 'error') }
  }
  const commit = async () => {
    try { const { data } = await api.post(`/scan-batches/${id}/commit`, { calibration: calib }); setDone(data) } catch (e) { toast(errorText(e), 'error') }
  }
  if (done) return (
    <section className="bg-white dark:bg-gray-800 rounded p-6 mb-6 space-y-2">
      <p className="text-lg font-semibold text-green-600">Listo: {done.cards} cartas en inventario ({done.skus} productos)</p>
      <p className="text-sm text-gray-500">Están en «Sin ubicar». Acomódalas en pilas y carpetas desde Ubicaciones, que te dice dónde cortar el montón.</p>
      {done.labeled > 0 && <p className="text-sm text-gray-500">{done.labeled} guardadas para calibración.</p>}
      {done.unpriced > 0 && <p className="text-sm text-amber-500">{done.unpriced} productos sin precio de mercado: ponles precio en Cartas sueltas antes de venderlos.</p>}
      <div className="flex gap-2"><Link to="/tienda/ubicaciones" className={btn}>Acomodar en Ubicaciones</Link><button onClick={() => { setDone(null); onDone() }} className={btn2}>Otro lote</button></div>
    </section>
  )
  return (
    <section className="mb-6">
      <div className="bg-white dark:bg-gray-800 rounded p-4 mb-3 flex flex-wrap items-center gap-3 text-sm">
        <span className="font-semibold">Lote #{b.id}</span>
        <span className="text-gray-500">{b.game_id} · {b.condition} · {LANGS.find(l => l[0] === b.language)?.[1] ?? b.language}{b.finish !== 'normal' ? ` · ${b.finish}` : ''}{b.kind === 'initial_load' ? ' · carga inicial' : ''}</span>
        <span className="ml-auto">{c.cards}{b.expected_count ? ` / ${b.expected_count}` : ''} cartas · <span className="text-green-600">{c.accept} listas</span> · <span className="text-amber-500">{c.review} por revisar</span>{c.problems ? <span className="text-red-500"> · {c.problems} con problema</span> : null}{c.pending ? ` · ${c.pending} reconociendo` : ''}{c.removed ? ` · ${c.removed} quitadas` : ''}</span>
        {b.status === 'open' ? <>
          <button onClick={() => close()} disabled={c.pending > 0} className={btn}>Cerrar lote</button>
          <button onClick={async () => (await confirm({ message: '¿Cancelar el lote? Nada entra al inventario.', danger: true, confirmText: 'Cancelar lote' })) && api.post(`/scan-batches/${id}/cancel`).then(onDone)} className="text-xs text-red-500">Cancelar</button>
        </> : <>
          <label className="flex items-center gap-1 text-xs" title="Solo si revisaste todas las cartas"><input type="checkbox" checked={calib} onChange={e => setCalib(e.target.checked)} /> Guardar todas para calibración</label>
          <button onClick={commit} className={btn}>Confirmar al inventario</button>
          <button onClick={() => api.post(`/scan-batches/${id}/reopen`).then(load)} className={btn2}>Reabrir</button>
        </>}
      </div>
      {problems.length > 0 && <div className="border border-red-500/40 bg-red-500/10 rounded p-3 mb-3 text-sm">
        <p className="font-semibold mb-1">No se puede cerrar todavía:</p>
        <ul className="list-disc ml-5">{problems.map(p => <li key={p}>{p}</li>)}</ul>
        <p className="text-xs text-gray-500 mt-2">Corrige y vuelve a cerrar, o si el montón no cuadra, recházalo y ponlo en la charola de excepciones.</p>
        <button onClick={async () => (await confirm({ message: '¿Rechazar el lote completo? Nada entra al inventario.', danger: true, confirmText: 'Rechazar' })) && close(true)} className="text-xs text-red-500 mt-1">Rechazar el lote</button>
      </div>}
      {b.status === 'closed' && <p className="text-sm text-green-600 mb-3">Revisión completa. Confirma para meter las cartas al inventario.</p>}
      <div className="grid lg:grid-cols-[22rem_1fr] gap-4 items-start">
        <div className="bg-white dark:bg-gray-800 rounded p-4">
          {cur && b.status === 'open' ? <Review item={cur} b={b} onPatch={patch} onLabel={label} labeled={labeled.has(cur.id)} search={search} setSearch={setSearch} hits={search && search.length >= 2 ? hits : []} searchRef={searchRef} />
            : <p className="text-sm text-gray-500">{c.pending ? 'Reconociendo…' : queue.length === 0 ? 'Nada por revisar. Cierra el lote cuando termines de escanear.' : ''}</p>}
          {b.status === 'open' && <p className="text-[11px] text-gray-500 mt-3"><b>j/k</b> siguiente/anterior · <b>1–5</b> elegir · <b>/</b> buscar · <b>c</b> condición · <b>l</b> idioma · <b>f</b> foil · <b>x</b> quitar · <b>e</b> calibración</p>}
        </div>
        <div className="grid grid-cols-3 sm:grid-cols-5 xl:grid-cols-8 gap-2">
          {items.map(i => (
            <button key={i.id} onClick={() => setSel(i.id)} title={i.card_name ?? STATUS[i.status] ?? ''}
              className={`relative rounded overflow-hidden border-2 text-left ${cur?.id === i.id ? 'border-indigo-500' : i.removed ? 'border-transparent opacity-30' : needsLook(i) ? 'border-amber-500' : 'border-transparent'}`}>
              <img src={i.image_url} alt="" loading="lazy" className="w-full aspect-[63/88] object-cover bg-gray-700" />
              <span className="absolute top-0 left-0 text-[10px] bg-black/70 text-white px-1">#{i.seq}</span>
              <span className={`absolute bottom-0 inset-x-0 text-[10px] px-1 truncate ${i.decision === 'accept' && !i.removed ? 'bg-green-700/90' : 'bg-black/70'} text-white`}>{i.removed ? 'quitada' : i.card_name ?? STATUS[i.status] ?? '¿?'}</span>
            </button>))}
        </div>
      </div>
    </section>
  )
}

function Review({ item: i, b, onPatch, onLabel, labeled, search, setSearch, hits, searchRef }: {
  item: Item; b: Batch; onPatch: (i: Item, body: Record<string, unknown>) => void; onLabel: (i: Item) => void; labeled: boolean; search: string | null; setSearch: (s: string | null) => void
  hits: { id: string; name: string; set_id: string; collector_number?: string }[]; searchRef: React.RefObject<HTMLInputElement | null>
}) {
  return (
    <div className="space-y-2 text-sm">
      <img src={i.image_url} alt="" className="w-full rounded" />
      <p className="font-semibold">#{i.seq} {i.card_name ?? (i.status === 'ok' ? 'Sin elegir' : STATUS[i.status])}</p>
      <p className="text-xs text-gray-500">{i.set_code || i.number ? `Código leído: ${i.set_code ?? ''} ${i.number ?? ''}` : 'Sin código leído'}{i.image_score != null ? ` · parecido ${Math.round(i.image_score * 100)} %` : ''}</p>
      {i.reasons.length > 0 && <p className="text-xs text-amber-500">{i.reasons.map(r => REASON[r] ?? r).join(' · ')}</p>}
      {i.error && <p className="text-xs text-red-500">{i.error}</p>}
      {i.status === 'ok' && i.candidates.length > 0 && <ol className="space-y-1">{i.candidates.slice(0, 5).map((c, n) => (
        <li key={c.card_id}><button onClick={() => onPatch(i, { card_id: c.card_id })} className={`w-full text-left px-2 py-1 rounded border ${i.card_id === c.card_id ? 'border-green-600' : 'dark:border-gray-700'}`}><b>{n + 1}</b> {c.name} <span className="text-xs text-gray-500">{c.card_id.split(':').slice(1).join(' ')}</span></button></li>))}</ol>}
      {['ok', 'no_card_detected'].includes(i.status) && (search === null
        ? <button onClick={() => setSearch('')} className="text-xs text-indigo-500">Buscar otra carta (/)</button>
        : <div><input ref={searchRef} autoFocus value={search} onChange={e => setSearch(e.target.value)} onKeyDown={e => e.key === 'Escape' && setSearch(null)} placeholder={`Nombre (${b.game_id})…`} className={`${field} w-full`} />
          <ul className="mt-1 max-h-48 overflow-y-auto">{hits.map(h => <li key={h.id}><button onClick={() => { onPatch(i, { card_id: h.id }); setSearch(null) }} className="w-full text-left px-2 py-1 hover:bg-indigo-500/10">{h.name} <span className="text-xs text-gray-500">{h.set_id.split(':')[1]} {h.collector_number}</span></button></li>)}</ul></div>)}
      <div className="flex flex-wrap gap-2 pt-1">
        <select value={i.condition} onChange={e => onPatch(i, { condition: e.target.value })} className={field}>{CONDS.map(c => <option key={c}>{c}</option>)}</select>
        <select value={i.language} onChange={e => onPatch(i, { language: e.target.value })} className={field}>{LANGS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select value={i.finish} onChange={e => onPatch(i, { finish: e.target.value })} className={field}><option value="normal">Normal</option><option value="foil">Foil</option><option value="etched">Etched</option><option value="reverse">Reverse Holo</option><option value="first">1st Edition</option></select>
        <button onClick={() => onPatch(i, { removed: !i.removed })} className="text-xs text-red-500">{i.removed ? 'Volver a contar' : 'Quitar (x)'}</button>
        {i.card_id && <button onClick={() => onLabel(i)} className={`text-xs ${labeled ? 'text-green-600' : 'text-indigo-500'}`}>{labeled ? '✓ en calibración · deshacer' : 'Guardar para calibración (e)'}</button>}
      </div>
    </div>
  )
}

function Recent({ batches }: { batches: Batch[] }) {
  if (!batches.length) return null
  const S: Record<string, string> = { committed: 'En inventario', cancelled: 'Cancelado', rejected: 'Rechazado', closed: 'Cerrado' }
  return (
    <section className="bg-white dark:bg-gray-800 rounded p-4">
      <p className="text-xs font-semibold text-gray-500 uppercase mb-2">Lotes recientes</p>
      <table className="w-full text-sm"><tbody>{batches.slice(0, 15).map(b => (
        <tr key={b.id} className="border-t dark:border-gray-700"><td className="py-1">#{b.id}</td><td>{b.game_id} · {b.condition} · {b.language}</td><td>{b.counts.cards} cartas</td><td className="text-gray-500">{S[b.status] ?? b.status}</td></tr>))}</tbody></table>
    </section>
  )
}
