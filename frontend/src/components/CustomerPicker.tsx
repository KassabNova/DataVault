// Customer picker for the counter (E2 R2): one box finds by phone, email,
// name or customer code (typed or scanned from the customer's QR), with a
// quick "Nuevo cliente" form. Used by the POS and Compras.
import { useEffect, useRef, useState } from 'react'
import { api } from '../services/api'
import { formatMXN } from '../services/money'
import { useToast } from './Toast'
import { Modal } from '../pages/pos/ShiftBar'
import { errorText } from '../pages/pos/util'

export interface CustomerHit { id: number; code: string | null; name: string; email: string; phone: string | null; credit_cents: number; points_cents: number; points: number }

const field = 'w-full bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'

export function CustomerPicker({ value, onChange, compact }: { value: CustomerHit | null; onChange: (c: CustomerHit | null) => void; compact?: boolean }) {
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<CustomerHit[]>([])
  const [creating, setCreating] = useState(false)
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const t = setTimeout(() => {
      if (q.trim().length < 2) { setHits([]); return }
      api.get<CustomerHit[]>('/customers', { params: { q: q.trim(), limit: 8 } }).then(r => setHits(r.data)).catch(() => setHits([]))
    }, 200)
    return () => clearTimeout(t)
  }, [q])
  const pick = (c: CustomerHit) => { onChange(c); setQ(''); setHits([]) }

  if (value) {
    return (
      <div className={`flex items-center gap-3 ${compact ? '' : 'bg-indigo-500/10 border border-indigo-500/30 rounded px-3 py-2'}`}>
        <div className="flex-1 min-w-0">
          <p className="font-semibold truncate">{value.name} <span className="text-xs font-mono text-gray-500">{value.code}</span></p>
          <p className="text-xs text-gray-400">Crédito <b className="text-white">{formatMXN(value.credit_cents)}</b> · Puntos <b className="text-white">{Math.trunc(value.points_cents / 100)}</b></p>
        </div>
        <button onClick={() => onChange(null)} className="text-xs text-gray-400 hover:text-red-400">Quitar</button>
      </div>
    )
  }
  return (
    <div className="relative">
      <div className="flex gap-2">
        <input ref={ref} value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && hits[0]) pick(hits[0]) }}
               placeholder="Cliente: teléfono, correo, nombre o código" className={field} />
        <button onClick={() => setCreating(true)} className="shrink-0 text-xs border dark:border-gray-700 rounded px-2 hover:border-indigo-500">+ Nuevo</button>
      </div>
      {hits.length > 0 && (
        <div className="absolute z-30 left-0 right-0 mt-1 bg-white dark:bg-gray-800 border dark:border-gray-700 rounded shadow-xl">
          {hits.map(c => (
            <button key={c.id} onClick={() => pick(c)} className="w-full text-left px-3 py-2 hover:bg-gray-100 dark:hover:bg-gray-700 text-sm">
              <span className="font-medium">{c.name}</span> <span className="text-xs text-gray-500">{c.phone ?? c.email} · {c.code}</span>
              <span className="float-right text-xs text-gray-400">{formatMXN(c.credit_cents)} · {c.points} pts</span>
            </button>
          ))}
        </div>
      )}
      {q.trim().length >= 2 && hits.length === 0 && <p className="text-xs text-gray-500 mt-1">Sin coincidencias. <button onClick={() => setCreating(true)} className="text-indigo-400 hover:underline">Crear cliente</button></p>}
      {creating && <NewCustomerDialog initial={q} onClose={() => setCreating(false)} onCreated={c => { setCreating(false); pick(c) }} />}
    </div>
  )
}

function NewCustomerDialog({ initial, onClose, onCreated }: { initial: string; onClose: () => void; onCreated: (c: CustomerHit) => void }) {
  const toast = useToast()
  const guess = initial.trim()
  const [f, setF] = useState({ name: /^[\d\s+()-]+$/.test(guess) || guess.includes('@') ? '' : guess,
    email: guess.includes('@') ? guess : '', phone: /^[\d\s+()-]+$/.test(guess) ? guess : '' })
  const [busy, setBusy] = useState(false)
  const save = async () => {
    setBusy(true)
    try {
      const { data } = await api.post<CustomerHit>('/customers', { name: f.name, email: f.email, phone: f.phone || null })
      toast(`Cliente creado. Le enviamos a ${data.email} un enlace para poner su contraseña.`)
      onCreated(data)
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  return (
    <Modal title="Nuevo cliente" onClose={onClose}>
      <div className="space-y-2">
        <input autoFocus value={f.name} onChange={e => setF({ ...f, name: e.target.value })} placeholder="Nombre" className={field} />
        <input value={f.email} onChange={e => setF({ ...f, email: e.target.value })} placeholder="Correo" type="email" className={field} />
        <input value={f.phone} onChange={e => setF({ ...f, phone: e.target.value })} placeholder="Teléfono (opcional)" inputMode="tel" className={field} />
        <p className="text-xs text-gray-500">Le llega un correo para poner su contraseña y ver sus puntos y crédito en línea.</p>
        <button disabled={busy || !f.name.trim() || !f.email.includes('@')} onClick={save}
                className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded py-2 disabled:opacity-50">Crear y usar</button>
      </div>
    </Modal>
  )
}
