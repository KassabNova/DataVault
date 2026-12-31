// «Ya no me avises» link in stock-alert emails (E11 R6). No login needed.
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { Mascot } from '../../components/Mascot'

export default function AlertRemove() {
  const [params] = useSearchParams()
  const [state, setState] = useState<{ ok: boolean; name?: string } | null>(null)
  useEffect(() => {
    api.post('/public/stock-alerts/remove', { t: params.get('t') ?? '' })
      .then(r => setState({ ok: true, name: r.data.name })).catch(() => setState({ ok: false }))
  }, [params])
  return (
    <section className="max-w-3xl mx-auto px-4 py-16 grid sm:grid-cols-[1fr_auto] gap-8 items-center">
      <div>
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// avisos</p>
        {state === null ? <p className="text-gray-300">Un momento…</p> : state.ok ? (
          <>
            <h1 className="text-3xl font-bold text-white">Listo, quitamos el aviso.</h1>
            <p className="text-gray-300 mt-3">Ya no te avisaremos de {state.name ?? 'esa carta'}. Tus otros avisos siguen activos.</p>
          </>
        ) : (
          <>
            <h1 className="text-3xl font-bold text-white">No pudimos quitar el aviso</h1>
            <p className="text-gray-300 mt-3">El enlace no es válido. Puedes quitarlo desde Mi cuenta.</p>
          </>
        )}
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to="/cuenta#avisos" className="s7-cut-sm border border-s7-neon text-s7-neon hover:bg-s7-neon hover:text-s7-ink font-semibold px-6 py-3">Mis avisos</Link>
          <Link to="/" className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3">Ir a la tienda</Link>
        </div>
      </div>
      <Mascot pose={state?.ok === false ? 'tableflip' : 'welcome'} className="w-40 justify-self-center" />
    </section>
  )
}
