// E15 R2: one photo per condition for /condiciones. Without a photo the guide shows a drawing.
import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from './Toast'
import { errorText } from '../pages/pos/util'
import { ConditionArt } from './shop/ConditionArt'

interface Cond { code: string; name: string; photo: string | null }

export default function ConditionPhotos() {
  const toast = useToast()
  const [rows, setRows] = useState<Cond[]>([])
  const load = () => api.get('/public/shop/conditions').then(r => setRows(r.data.conditions)).catch(() => {})
  useEffect(() => { load() }, [])
  const upload = async (code: string, f: File | undefined) => {
    if (!f) return
    const form = new FormData()
    form.append('image', f)
    try { await api.post(`/admin/conditions/${code}/photo`, form); toast('Foto guardada'); load() } catch (e) { toast(errorText(e), 'error') }
  }
  const remove = async (code: string) => { try { await api.delete(`/admin/conditions/${code}/photo`); load() } catch (e) { toast(errorText(e), 'error') } }
  return (
    <div className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800">
      <div className="font-medium">Fotos de cada condición</div>
      <div className="text-xs text-gray-500 mb-3">Una carta real por condición (frente, buena luz). Sin foto se muestra el dibujo. <a href="/condiciones" target="_blank" rel="noreferrer" className="text-indigo-500">Ver la guía ↗</a></div>
      <div className="flex flex-wrap gap-4">
        {rows.map(c => (
          <div key={c.code} className="w-28 text-center text-xs">
            {c.photo ? <img src={c.photo} alt="" className="w-28 rounded mb-1" /> : <ConditionArt code={c.code} className="w-28 mb-1" />}
            <div className="font-semibold">{c.code} · {c.name}</div>
            <label className="text-indigo-500 cursor-pointer">{c.photo ? 'Cambiar' : 'Subir foto'}
              <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={e => upload(c.code, e.target.files?.[0])} /></label>
            {c.photo && <button onClick={() => remove(c.code)} className="block mx-auto text-red-400">Quitar</button>}
          </div>
        ))}
      </div>
    </div>
  )
}
