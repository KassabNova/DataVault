// Tax categories and product-category defaults (E1 R3): owner edits rates and
// which tax each category uses. Past sales keep the rate they were sold with.
import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from './Toast'
import { errorText } from '../pages/pos/util'

interface Tax { id: string; name: string; rate_bp: number; price_mode: 'add' | 'included'; active: boolean }
interface Cat { id: string; name: string; default_tax_category_id: string; tracked_default: boolean }

const input = 'border dark:border-gray-700 dark:bg-gray-900 rounded px-2 py-1.5 text-sm'

export default function TaxPanel() {
  const toast = useToast()
  const [taxes, setTaxes] = useState<Tax[]>([])
  const [cats, setCats] = useState<Cat[]>([])
  const [rates, setRates] = useState<Record<string, string>>({})

  useEffect(() => {
    api.get<Tax[]>('/tax-categories').then(r => { setTaxes(r.data); setRates(Object.fromEntries(r.data.map(t => [t.id, String(t.rate_bp / 100)]))) })
    api.get<Cat[]>('/sku-categories').then(r => setCats(r.data))
  }, [])

  const saveRate = async (t: Tax) => {
    const pct = Number(rates[t.id].replace(',', '.'))
    if (!Number.isFinite(pct) || pct < 0 || pct > 100) { toast('Tasa entre 0 y 100 %', 'error'); return }
    try {
      const { data } = await api.patch<Tax>(`/tax-categories/${t.id}`, { rate_bp: Math.round(pct * 100) })
      setTaxes(ts => ts.map(x => (x.id === t.id ? data : x))); toast(`${data.name}: ${data.rate_bp / 100} %`)
    } catch (e) { toast(errorText(e), 'error') }
  }
  const setDefault = async (c: Cat, tax: string) => {
    try {
      const { data } = await api.patch<Cat>(`/sku-categories/${c.id}`, { default_tax_category_id: tax })
      setCats(cs => cs.map(x => (x.id === c.id ? data : x))); toast(`${c.name} usa ${taxes.find(t => t.id === tax)?.name}`)
    } catch (e) { toast(errorText(e), 'error') }
  }

  return (
    <div className="grid md:grid-cols-2 gap-4">
      <div className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800">
        <h3 className="font-medium mb-1">Tasas</h3>
        <p className="text-xs text-gray-500 mb-3">“Incluido”: el precio que capturas ya trae el impuesto. “Se suma”: el impuesto se agrega al precio. En tienda siempre se muestra el precio final.</p>
        {taxes.map(t => (
          <div key={t.id} className="flex items-center gap-2 py-1.5 border-t dark:border-gray-700 first:border-0">
            <span className="flex-1 text-sm">{t.name}<span className="text-xs text-gray-500"> · {t.price_mode === 'included' ? 'incluido' : 'se suma'}</span></span>
            <input value={rates[t.id] ?? ''} onChange={e => setRates(r => ({ ...r, [t.id]: e.target.value }))} inputMode="decimal"
                   onKeyDown={e => e.key === 'Enter' && saveRate(t)} className={`${input} w-20 text-right`} />
            <span className="text-sm">%</span>
            <button disabled={rates[t.id] === String(t.rate_bp / 100)} onClick={() => saveRate(t)}
                    className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm disabled:opacity-40">Guardar</button>
          </div>
        ))}
      </div>
      <div className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800">
        <h3 className="font-medium mb-1">Impuesto por categoría</h3>
        <p className="text-xs text-gray-500 mb-3">Cada producto usa el de su categoría salvo que tenga uno propio. Confírmalo con tu contador.</p>
        {cats.map(c => (
          <div key={c.id} className="flex items-center gap-2 py-1.5 border-t dark:border-gray-700 first:border-0">
            <span className="flex-1 text-sm">{c.name}</span>
            <select value={c.default_tax_category_id} onChange={e => setDefault(c, e.target.value)} className={input}>
              {taxes.filter(t => t.active || t.id === c.default_tax_category_id).map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </div>
        ))}
      </div>
    </div>
  )
}
