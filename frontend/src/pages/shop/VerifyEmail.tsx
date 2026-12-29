// Confirms a customer's email from the welcome / verification email link. No login needed.
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../services/api'
import { Mascot } from '../../components/Mascot'

export default function VerifyEmail() {
  const { token = '' } = useParams()
  const [state, setState] = useState<{ ok: boolean; name?: string; email?: string } | null>(null)
  const sent = useRef(false)   // the link is single-use: never post it twice (React dev mode runs effects twice)
  useEffect(() => {
    if (sent.current) return
    sent.current = true
    api.post('/public/auth/verify-email', { token })
      .then(r => setState({ ok: true, name: r.data.name, email: r.data.email })).catch(() => setState({ ok: false }))
  }, [token])
  return (
    <section className="max-w-3xl mx-auto px-4 py-16 grid sm:grid-cols-[1fr_auto] gap-8 items-center">
      <div>
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// tu cuenta</p>
        {state === null ? <p className="text-gray-300">Un momento…</p> : state.ok ? (
          <>
            <h1 className="text-3xl font-bold text-white">¡Correo confirmado{state.name ? `, ${state.name}` : ''}!</h1>
            <p className="text-gray-300 mt-3">Te avisaremos a <span className="text-white">{state.email}</span> de tus pedidos, puntos y eventos.</p>
          </>
        ) : (
          <>
            <h1 className="text-3xl font-bold text-white">No pudimos confirmar tu correo</h1>
            <p className="text-gray-300 mt-3">El enlace ya se usó, venció (dura 7 días) o fue reemplazado por uno más nuevo. Pide uno nuevo en tienda.</p>
          </>
        )}
        <Link to="/" className="inline-block mt-6 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3">Ir a la tienda</Link>
      </div>
      <Mascot pose={state?.ok === false ? 'tableflip' : state?.ok ? 'thumbsup' : 'welcome'} className="w-40 justify-self-center" />
    </section>
  )
}
