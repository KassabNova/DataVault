// Staff: board game details that drive the /juegos-de-mesa filters. Saved on its own button.
import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import { parseMXN } from '../../services/money'
import { useToast } from '../../components/Toast'
import { errorText } from '../pos/util'

interface Info {
  language: string | null; min_players: number | null; max_players: number | null; min_minutes: number | null; max_minutes: number | null
  level: string | null; min_age: number | null; game_type: string | null; mechanics: string[]; themes: string[]; occasions: string[]
  publisher: string | null; compare_at_cents: number | null
}
type Options = Record<string, Record<string, string>>
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1 text-sm'
const num = (v: string) => (v === '' ? null : Number(v))

export function BoardGameFields({ skuId }: { skuId: number }) {
  const toast = useToast()
  const [info, setInfo] = useState<Info | null>(null)
  const [opts, setOpts] = useState<Options>({})
  const [compare, setCompare] = useState('')
  const [open, setOpen] = useState(false)
  useEffect(() => {
    api.get<Info>(`/skus/${skuId}/board-game`).then(r => { setInfo(r.data); setCompare(r.data.compare_at_cents ? String(r.data.compare_at_cents / 100) : ''); setOpen(!r.data.min_players) })
    api.get<Options>('/public/shop/board-games/options').then(r => setOpts(r.data)).catch(() => {})
  }, [skuId])
  if (!info) return null
  const set = <K extends keyof Info>(k: K, v: Info[K]) => setInfo({ ...info, [k]: v })
  const tog = (k: 'mechanics' | 'themes' | 'occasions', v: string) => set(k, info[k].includes(v) ? info[k].filter(x => x !== v) : [...info[k], v])
  const save = async () => {
    try { const { data } = await api.put(`/skus/${skuId}/board-game`, { ...info, compare_at_cents: parseMXN(compare) }); setInfo(data); toast('Ficha guardada') } catch (e) { toast(errorText(e), 'error') }
  }
  const sel = (k: keyof Info, o: Record<string, string> = {}) => (
    <select value={(info[k] as string | null) ?? ''} onChange={e => set(k, (e.target.value || null) as never)} className={`${field} block mt-1`}>
      <option value="">—</option>{Object.entries(o).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  )
  const tags = (k: 'mechanics' | 'themes' | 'occasions', o: Record<string, string> = {}) => (
    <div className="flex flex-wrap gap-1 mt-1">{Object.entries(o).map(([v, l]) => (
      <button key={v} type="button" onClick={() => tog(k, v)} className={`text-xs px-2 py-0.5 rounded border ${info[k].includes(v) ? 'bg-indigo-600 border-indigo-600 text-white' : 'dark:border-gray-700 text-gray-500'}`}>{l}</button>
    ))}</div>
  )
  return (
    <div className="sm:col-span-2 border dark:border-gray-700 rounded p-3 text-sm">
      <button type="button" onClick={() => setOpen(o => !o)} className="w-full flex justify-between font-semibold">
        <span>Ficha del juego <span className="text-xs font-normal text-gray-500">(filtros de /juegos-de-mesa)</span></span><span>{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap gap-3">
            <label className="text-xs text-gray-500">Idioma{sel('language', opts.idioma)}</label>
            <label className="text-xs text-gray-500">Jugadores<span className="flex gap-1 mt-1"><input type="number" min={1} value={info.min_players ?? ''} onChange={e => set('min_players', num(e.target.value))} className={`${field} w-14`} placeholder="mín" />
              <input type="number" min={1} value={info.max_players ?? ''} onChange={e => set('max_players', num(e.target.value))} className={`${field} w-14`} placeholder="máx" /></span></label>
            <label className="text-xs text-gray-500">Minutos<span className="flex gap-1 mt-1"><input type="number" min={1} value={info.min_minutes ?? ''} onChange={e => set('min_minutes', num(e.target.value))} className={`${field} w-16`} placeholder="mín" />
              <input type="number" min={1} value={info.max_minutes ?? ''} onChange={e => set('max_minutes', num(e.target.value))} className={`${field} w-16`} placeholder="máx" /></span></label>
            <label className="text-xs text-gray-500">Nivel{sel('level', opts.nivel)}</label>
            <label className="text-xs text-gray-500">Edad mínima<input type="number" min={0} max={99} value={info.min_age ?? ''} onChange={e => set('min_age', num(e.target.value))} className={`${field} block w-16 mt-1`} /></label>
            <label className="text-xs text-gray-500">Tipo{sel('game_type', opts.tipo)}</label>
            <label className="text-xs text-gray-500">Editorial<input value={info.publisher ?? ''} onChange={e => set('publisher', e.target.value || null)} className={`${field} block w-36 mt-1`} /></label>
            <label className="text-xs text-gray-500" title="Si pones un precio anterior mayor al actual, sale como «En oferta»">Precio antes (oferta)<input inputMode="decimal" value={compare} onChange={e => setCompare(e.target.value)} className={`${field} block w-24 mt-1`} /></label>
          </div>
          <div><p className="text-xs text-gray-500">Mecánicas</p>{tags('mechanics', opts.mecanica)}</div>
          <div><p className="text-xs text-gray-500">Temática</p>{tags('themes', opts.tematica)}</div>
          <div><p className="text-xs text-gray-500">Ocasión (las demás se calculan solas: en español, para dos, cooperativos, baratos, estratégicos)</p>{tags('occasions', opts.ocasion_manual)}</div>
          <button type="button" onClick={save} className="bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1.5">Guardar ficha</button>
        </div>
      )}
    </div>
  )
}
