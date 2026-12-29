import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import axios from 'axios'
import { api } from '../../services/api'
import { homeFor, useSession, type Account } from '../../app/session'
import { Mascot } from '../../components/Mascot'
import { TermsNotice } from '../../components/shop/TermsNotice'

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
      {aside ?? <Mascot pose="welcome" className="hidden md:block w-full max-w-xs justify-self-center" />}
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
  const [accepted, setAccepted] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [welcome, setWelcome] = useState<Account | null>(null)
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm(f => ({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true); setError(''); setNotice('')
    try {
      if (mode === 'reset') {
        const { data } = await api.post('/public/auth/request-reset', { email: form.email })
        setNotice(data.message)
      } else {
        const { data } = mode === 'login'
          ? await api.post('/public/auth/login', { email: form.email, password: form.password, remember: form.remember })
          : await api.post('/public/auth/register', { email: form.email, password: form.password, name: form.name, marketing_opt_in: form.marketing, accept_terms: accepted })
        signIn(data.account as Account)
        const from = params.get('from')
        // New customers see a welcome screen unless they came from somewhere (e.g. the cart).
        if (mode === 'register' && !from) setWelcome(data.account)
        else navigate(homeFor(data.account, from), { replace: true })
      }
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  if (welcome) return <Welcome account={welcome} />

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
        {mode === 'register' && <TermsNotice checked={accepted} onChange={setAccepted} />}
        {error && <p className="text-sm text-s7-pink">{error}</p>}
        {notice && <p className="text-sm text-s7-cyan">{notice}</p>}
        <button disabled={busy || (mode === 'register' && !accepted)} className={primary}>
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
      const { data } = await api.post('/public/auth/set-password', { token, password: pw.a })
      signIn(data.account)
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

function Welcome({ account }: { account: Account }) {
  const first = account.name.split(' ')[0]
  const next = [
    { to: '/shop/catalog?type=single', title: 'Busca tus cartas', text: 'Singles revisados una por una, con precio por condición.' },
    { to: '/shop/catalog?type=sealed', title: 'Aparta sellado', text: 'Sobres, cajas y bundles; recoges en tienda.' },
    { to: '/#torneos', title: 'Juega con nosotros', text: 'Torneos cada semana. Muy pronto te inscribes desde aquí.' },
  ]
  return (
    <div className="max-w-4xl mx-auto py-6">
      <section className="relative s7-cut bg-gradient-to-br from-s7-wall/60 via-s7-night to-s7-ink border border-s7-line s7-crosshairs p-6 sm:p-10 grid sm:grid-cols-[1fr_auto] gap-6 items-center">
        <div>
          <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// cuenta creada</p>
          <h1 className="text-3xl sm:text-4xl font-bold text-white">¡Bienvenido, {first}!</h1>
          <p className="text-gray-300 mt-3 max-w-md">Tu cuenta en Sector Seven está lista y ya iniciaste sesión.
            Te mandamos un correo de bienvenida a <span className="text-white">{account.email}</span>.</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to="/shop/catalog" className="s7-cut-sm s7-glow bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3">Ver catálogo</Link>
            <Link to="/shop/orders" className="s7-cut-sm border border-s7-neon text-s7-neon hover:bg-s7-neon hover:text-s7-ink font-semibold px-6 py-3">Mis pedidos</Link>
          </div>
        </div>
        <Mascot pose="welcome" className="w-40 sm:w-52 justify-self-center" />
      </section>
      <div className="grid sm:grid-cols-3 gap-3 mt-6">
        {next.map(n => (
          <Link key={n.title} to={n.to} className="s7-cut-sm bg-s7-panel/80 border border-s7-line hover:border-s7-violet p-5 transition-colors">
            <p className="text-white font-semibold">{n.title} →</p>
            <p className="text-sm text-gray-400 mt-1">{n.text}</p>
          </Link>
        ))}
      </div>
    </div>
  )
}
