import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import { api } from '../services/api'
import { useSession } from '../app/session'
import { useToast } from '../components/Toast'

interface StaffRow { id: number; name: string; email: string; role: 'owner' | 'employee'; is_active: boolean; has_password: boolean; last_login_at: string | null }

const errorText = (e: unknown) => (axios.isAxiosError(e) && typeof e.response?.data?.detail === 'string' ? e.response.data.detail : 'Algo salió mal')
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })

/** Owner page: staff accounts (create, role, deactivate, resend set-password link). */
export default function StaffUsers() {
  const { isOwner, account } = useSession()
  const toast = useToast()
  const [rows, setRows] = useState<StaffRow[] | null>(null)
  const [form, setForm] = useState({ name: '', email: '', role: 'employee' })
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => api.get<StaffRow[]>('/admin/staff-users').then(r => setRows(r.data)).catch(() => setRows([])), [])
  useEffect(() => { if (isOwner) load() }, [isOwner, load])

  if (!isOwner) return <p className="p-8 text-gray-400">Solo el dueño puede administrar las cuentas del staff.</p>

  const create = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api.post('/admin/staff-users', form)
      toast(`Enviamos el enlace a ${form.email}`)
      setForm({ name: '', email: '', role: 'employee' })
      load()
    } catch (err) { toast(errorText(err), 'error') } finally { setBusy(false) }
  }
  const patch = async (row: StaffRow, body: Partial<StaffRow>) => {
    try { await api.patch(`/admin/staff-users/${row.id}`, body); load() } catch (err) { toast(errorText(err), 'error') }
  }
  const resend = async (row: StaffRow) => {
    try { const { data } = await api.post(`/admin/staff-users/${row.id}/resend-link`); toast(data.message) } catch (err) { toast(errorText(err), 'error') }
  }

  const input = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 px-3 py-2 text-sm rounded'
  return (
    <div className="p-6 max-w-5xl">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-1">// administración</p>
      <h1 className="text-2xl font-bold mb-6">Usuarios del staff</h1>

      <form onSubmit={create} className="bg-white dark:bg-gray-800 rounded p-4 mb-6 grid sm:grid-cols-[1fr_1fr_auto_auto] gap-3 items-end">
        <label className="text-xs text-gray-500">Nombre<input required value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} className={`${input} w-full mt-1`} /></label>
        <label className="text-xs text-gray-500">Correo<input required type="email" value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} className={`${input} w-full mt-1`} /></label>
        <label className="text-xs text-gray-500">Rol
          <select value={form.role} onChange={e => setForm(f => ({ ...f, role: e.target.value }))} className={`${input} w-full mt-1`}>
            <option value="employee">Empleado</option><option value="owner">Dueño</option>
          </select>
        </label>
        <button disabled={busy} className="bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold px-4 py-2 rounded disabled:opacity-50">Dar de alta</button>
        <p className="sm:col-span-4 text-xs text-gray-500">Le enviamos un correo con un enlace para crear su contraseña (vence en 48 horas).</p>
      </form>

      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase">
            <th className="p-3">Nombre</th><th className="p-3">Rol</th><th className="p-3">Estado</th><th className="p-3">Último acceso</th><th className="p-3"></th>
          </tr></thead>
          <tbody>
            {(rows ?? []).map(r => (
              <tr key={r.id} className="border-t dark:border-gray-700">
                <td className="p-3"><p className="font-medium">{r.name}{r.id === account?.id && <span className="text-xs text-gray-500"> (tú)</span>}</p><p className="text-xs text-gray-500">{r.email}</p></td>
                <td className="p-3">
                  <select value={r.role} onChange={e => patch(r, { role: e.target.value as StaffRow['role'] })} className={input}>
                    <option value="employee">Empleado</option><option value="owner">Dueño</option>
                  </select>
                </td>
                <td className="p-3">
                  {!r.is_active ? <span className="text-xs text-gray-500">Desactivado</span>
                    : r.has_password ? <span className="text-xs text-green-700">Activo</span>
                    : <span className="text-xs text-amber-700">Falta contraseña</span>}
                </td>
                <td className="p-3 text-xs text-gray-500">{r.last_login_at ? WHEN.format(new Date(`${r.last_login_at}Z`)) : '—'}</td>
                <td className="p-3 text-right whitespace-nowrap space-x-2">
                  {r.is_active && <button onClick={() => resend(r)} className="text-xs text-indigo-600 hover:underline">Reenviar enlace</button>}
                  {r.id !== account?.id && (
                    <button onClick={() => patch(r, { is_active: !r.is_active })} className="text-xs text-gray-500 hover:underline">
                      {r.is_active ? 'Desactivar' : 'Reactivar'}
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {rows?.length === 0 && <tr><td colSpan={5} className="p-6 text-center text-gray-500">Sin cuentas.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
