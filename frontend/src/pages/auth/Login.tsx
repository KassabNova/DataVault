import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import axios from 'axios'
import { api } from '../../services/api'
import { homeFor, useSession, type Account } from '../../app/session'

const field = 'w-full bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-3 py-2.5 text-sm text-white placeholder:text-gray-500'
const primary = 'w-full s7-cut-sm s7-glow bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold py-3 disabled:opacity-50'

const errorText = (e: unknown) => {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data?.detail
    if (typeof d === 'string') return d
    if (Array.isArray(d)) return 'Revisa los datos'
  }
  return 'Algo salió mal, intenta de nuevo'
}

function Frame({ kicker, title, children, aside }: { kicker: string; title: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="max-w-4xl mx-auto grid md:grid-cols-[1fr_320px] gap-8 items-center py-6">
      <section className="s7-cut bg-s7-panel border border-s7-line p-6 sm:p-8">
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// {kicker}</p>
        <h1 className="text-3xl font-bold text-white mb-6">{title}</h1>
        {children}
      </section>
      {aside ?? <img src="/brand/mascot-card.webp" alt="" className="hidden md:block w-full max-w-xs justify-self-center s7-float" />}
    </div>
  )
}

/** /entrar: one login for customers and staff. */
export default function Login() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { signIn } = useSession()
  const [mode, setMode] = useState<'login' | 'register' | 'reset'>(params.get('modo') === 'registro' ? 'register' : 'login')
  const [form, setForm] = useState({ email: '', password: '', name: '', remember: false, marketing: false })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm(f => ({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true); setError(''); setNotice('')
    try {
      if (mode === 'reset') {
        const { data } = await api.post('/auth/request-reset', { email: form.email })
        setNotice(data.message)
      } else {
        const { data } = mode === 'login'
          ? await api.post('/auth/login', { email: form.email, password: form.password, remember: form.remember })
          : await api.post('/auth/register', { email: form.email, password: form.password, name: form.name, marketing_opt_in: form.marketing })
        signIn(data.token, data.account as Account)
        navigate(homeFor(data.account, params.get('from')), { replace: true })
      }
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Frame kicker="tu cuenta" title={mode === 'register' ? 'Crea tu cuenta' : mode === 'reset' ? 'Recupera tu contraseña' : 'Entra a Sector Seven'}>
      {mode !== 'reset' && (
        <p className="text-sm text-gray-400 mb-5">Aparta en línea, sigue tus pedidos, inscríbete a torneos y junta puntos en cada compra.</p>
      )}
      <form onSubmit={submit} className="space-y-3">
        {mode === 'register' && <input required placeholder="Tu nombre" value={form.name} onChange={set('name')} className={field} autoComplete="name" />}
        <input required type="email" placeholder="Correo" value={form.email} onChange={set('email')} className={field} autoComplete="email" />
        {mode !== 'reset' && (
          <input required type="password" placeholder={mode === 'register' ? 'Contraseña (mínimo 10 caracteres)' : 'Contraseña'}
                 minLength={mode === 'register' ? 10 : undefined} value={form.password} onChange={set('password')} className={field}
                 autoComplete={mode === 'register' ? 'new-password' : 'current-password'} />
        )}
        {mode === 'login' && (
          <div className="flex items-center justify-between text-sm">
            <label className="flex items-center gap-2 text-gray-300"><input type="checkbox" checked={form.remember} onChange={set('remember')} className="accent-[#5d00ff]" /> Mantener mi sesión</label>
            <button type="button" onClick={() => setMode('reset')} className="text-s7-neon hover:text-white">¿Olvidaste tu contraseña?</button>
          </div>
        )}
        {mode === 'register' && (
          <label className="flex items-start gap-2 text-sm text-gray-300">
            <input type="checkbox" checked={form.marketing} onChange={set('marketing')} className="mt-1 accent-[#5d00ff]" />
            Quiero recibir avisos de torneos, preventas y promociones (puedes darte de baja cuando quieras).
          </label>
        )}
        {error && <p className="text-sm text-s7-pink">{error}</p>}
        {notice && <p className="text-sm text-s7-cyan">{notice}</p>}
        <button disabled={busy} className={primary}>
          {busy ? '…' : mode === 'login' ? 'Entrar' : mode === 'register' ? 'Crear cuenta' : 'Enviar enlace'}
        </button>
      </form>
      <div className="mt-6 pt-5 border-t border-s7-line text-sm text-gray-400 space-y-2">
        {mode === 'login' && <p>¿Primera vez por aquí? <button onClick={() => setMode('register')} className="text-s7-neon hover:text-white font-semibold">Crea una cuenta</button></p>}
        {mode !== 'login' && <p><button onClick={() => setMode('login')} className="text-s7-neon hover:text-white font-semibold">← Ya tengo cuenta</button></p>}
        <p className="text-xs text-gray-500">¿Eres del staff? Entra con el correo con el que te dieron de alta.</p>
      </div>
    </Frame>
  )
}

/** /contrasena/:token: set or reset a password from an emailed link. */
export function SetPassword() {
  const { token = '' } = useParams()
  const navigate = useNavigate()
  const { signIn } = useSession()
  const [pw, setPw] = useState({ a: '', b: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (pw.a !== pw.b) { setError('Las contraseñas no coinciden'); return }
    setBusy(true); setError('')
    try {
      const { data } = await api.post('/auth/set-password', { token, password: pw.a })
      signIn(data.token, data.account)
      navigate(homeFor(data.account, null), { replace: true })
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Frame kicker="contraseña" title="Elige tu contraseña">
      <form onSubmit={submit} className="space-y-3">
        <input required type="password" minLength={10} placeholder="Nueva contraseña (mínimo 10 caracteres)" value={pw.a}
               onChange={e => setPw(p => ({ ...p, a: e.target.value }))} className={field} autoComplete="new-password" />
        <input required type="password" placeholder="Repítela" value={pw.b}
               onChange={e => setPw(p => ({ ...p, b: e.target.value }))} className={field} autoComplete="new-password" />
        {error && <p className="text-sm text-s7-pink">{error} {error.includes('venció') && <Link to="/entrar" className="text-s7-neon">Pedir otro enlace</Link>}</p>}
        <button disabled={busy} className={primary}>{busy ? '…' : 'Guardar y entrar'}</button>
      </form>
    </Frame>
  )
}
