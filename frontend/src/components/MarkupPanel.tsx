// Pricing rules (markups) by game and product category. The most specific rule wins:
// card > category > game > rarity; with no rule the default is +10 %. Products can override per item.
import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import { api } from '../services/api'
import { useToast } from './Toast'
import { useGames } from '../services/games'

interface Rule { id: number; game_id: string | null; rarity: string | null; card_id: string | null; category_id: string | null; sell_multiplier_bp: number; buy_multiplier_bp: number }
interface Category { id: string; name: string }
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1 text-sm'
const errorText = (e: unknown) => (axios.isAxiosError(e) && typeof e.response?.data?.detail === 'string' ? e.response.data.detail : 'Algo salió mal')
const pct = (bp: number) => String((bp - 10000) / 100)

export default function MarkupPanel() {
  const toast = useToast()
  const games = useGames()
  const [rules, setRules] = useState<Rule[]>([])
  const [cats, setCats] = useState<Category[]>([])
  const [form, setForm] = useState({ game_id: '', category_id: '', markup: '10' })
  const load = useCallback(() => api.get<Rule[]>('/pricing/rules').then(r => setRules(r.data)), [])
  useEffect(() => { load(); api.get<Category[]>('/sku-categories').then(r => setCats(r.data)).catch(() => {}) }, [load])
  const name = (list: { id: string; name: string }[], id: string | null, all: string) => (id ? list.find(x => x.id === id)?.name ?? id : all)
  const toBp = (text: string) => { const n = Number(text.replace(',', '.')); return Number.isFinite(n) && n >= -90 && n <= 1000 ? 10000 + Math.round(n * 100) : null }

  const add = async () => {
    const bp = toBp(form.markup)
    if (bp === null) return toast('Margen no válido', 'error')
    if (rules.some(r => !r.card_id && !r.rarity && r.game_id === (form.game_id || null) && r.category_id === (form.category_id || null)))
      return toast('Ya hay una regla para ese juego y categoría; edítala', 'error')
    try {
      await api.post('/pricing/rules', { game_id: form.game_id || null, category_id: form.category_id || null, sell_multiplier_bp: bp, buy_multiplier_bp: 6000 })
      setForm({ game_id: '', category_id: '', markup: '10' }); load()
    } catch (e) { toast(errorText(e), 'error') }
  }
  const update = async (r: Rule, text: string) => {
    const bp = toBp(text)
    if (bp === null || bp === r.sell_multiplier_bp) return
    try { await api.patch(`/pricing/rules/${r.id}`, { sell_multiplier_bp: bp }); toast('Margen guardado'); load() } catch (e) { toast(errorText(e), 'error') }
  }
  const remove = async (r: Rule) => {
    if (!confirm('¿Borrar esta regla?')) return
    try { await api.delete(`/pricing/rules/${r.id}`); load() } catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <div className="bg-white dark:bg-gray-800 rounded p-4 text-sm">
      <p className="text-xs text-gray-500 mb-3">Margen sobre el precio de mercado (TCGplayer × tipo de cambio) antes de IVA. Gana la regla más específica: categoría + juego, luego categoría, luego juego. Sin regla: +10 %. Cada producto puede tener su propio margen en su ficha; los productos que se precian por costo usan «Margen sobre costo por omisión».</p>
      <table className="w-full mb-3">
        <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="py-1">Juego</th><th>Categoría</th><th>Margen de venta</th><th /></tr></thead>
        <tbody>
          {rules.filter(r => !r.card_id).map(r => (
            <tr key={r.id} className="border-t dark:border-gray-700">
              <td className="py-1.5">{name(games, r.game_id, 'Todos')}{r.rarity ? ` · ${r.rarity}` : ''}</td>
              <td>{name(cats, r.category_id, 'Todas')}</td>
              <td><input defaultValue={pct(r.sell_multiplier_bp)} onBlur={e => update(r, e.target.value)} onKeyDown={e => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
                className={`${field} w-20 text-right`} inputMode="decimal" /> %</td>
              <td className="text-right"><button onClick={() => remove(r)} className="text-xs text-red-500 hover:underline">Borrar</button></td>
            </tr>
          ))}
          {rules.length === 0 && <tr><td colSpan={4} className="py-2 text-gray-500">Sin reglas: todo usa +10 %.</td></tr>}
        </tbody>
      </table>
      <div className="flex flex-wrap items-center gap-2">
        <select value={form.game_id} onChange={e => setForm(f => ({ ...f, game_id: e.target.value }))} className={field}>
          <option value="">Todos los juegos</option>{games.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
        </select>
        <select value={form.category_id} onChange={e => setForm(f => ({ ...f, category_id: e.target.value }))} className={field}>
          <option value="">Todas las categorías</option>{cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <input value={form.markup} onChange={e => setForm(f => ({ ...f, markup: e.target.value }))} className={`${field} w-20 text-right`} inputMode="decimal" /> %
        <button onClick={add} className="bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1">Agregar regla</button>
      </div>
    </div>
  )
}
