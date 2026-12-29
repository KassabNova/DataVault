// One-click unsubscribe from marketing emails (E2 R9.2). No login needed.
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { Mascot } from '../../components/Mascot'

export default function Unsubscribe() {
  const [params] = useSearchParams()
  const [state, setState] = useState<{ ok: boolean; name?: string } | null>(null)
  useEffect(() => {
    api.post('/public/unsubscribe', { t: params.get('t') ?? '' })
      .then(r => setState({ ok: true, name: r.data.name })).catch(() => setState({ ok: false }))
  }, [params])
  return (
    <section className="max-w-3xl mx-auto px-4 py-16 grid sm:grid-cols-[1fr_auto] gap-8 items-center">
      <div>
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// correos</p>
        {state === null ? <p className="text-gray-300">Un momento…</p> : state.ok ? (
          <>
            <h1 className="text-3xl font-bold text-white">Listo{state.name ? `, ${state.name}` : ''}.</h1>
            <p className="text-gray-300 mt-3">Ya no te mandaremos correos de noticias ni recordatorios. Tu cuenta, tus puntos y tu crédito siguen igual,
              y seguirás recibiendo los correos de tus pedidos.</p>
          </>
        ) : (
          <>
            <h1 className="text-3xl font-bold text-white">No pudimos darte de baja</h1>
            <p className="text-gray-300 mt-3">El enlace no es válido. Escríbenos o pídelo en tienda y lo hacemos por ti.</p>
          </>
        )}
        <Link to="/" className="inline-block mt-6 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3">Ir a la tienda</Link>
      </div>
      <Mascot pose={state?.ok === false ? 'tableflip' : 'welcome'} className="w-40 justify-self-center" />
    </section>
  )
}
