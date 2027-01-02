// /tienda/ayuda: the staff manual. Pick a guide on the left; print one guide or the whole manual (letter size,
// one guide per page, cover and index). Owner-only guides are hidden from employees.
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useSession } from '../../app/session'
import { GROUPS, GUIDES, type Guide } from './guides'
import { GuideBody } from './GuideBody'

function PrintedGuide({ g }: { g: Guide }) {
  return (
    <section className="s7-help-page">
      <p className="s7-help-kicker">Sector Seven · Manual de tienda · {g.group}</p>
      <h1>{g.title}</h1>
      {g.summary && <p className="s7-help-summary">{g.summary}</p>}
      <GuideBody md={g.body} plain />
    </section>
  )
}

export default function Help() {
  const { isOwner } = useSession()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  const [printAll, setPrintAll] = useState(false)
  const guides = useMemo(() => GUIDES.filter(g => isOwner || !g.owner), [isOwner])
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase()
    return t ? guides.filter(g => `${g.title} ${g.summary} ${g.body}`.toLowerCase().includes(t)) : guides
  }, [guides, q])
  const current = guides.find(g => g.slug === params.get('g')) ?? guides[0]

  const print = (all: boolean) => {
    setPrintAll(all)
    document.documentElement.dataset.printPaper = 'manual'
    setTimeout(() => window.print(), 50)
  }

  return (
    <div className="p-6 grid md:grid-cols-[260px_1fr] gap-6 items-start">
      <aside className="space-y-4 md:sticky md:top-4">
        <div>
          <h1 className="text-2xl font-bold">❓ Ayuda</h1>
          <p className="text-xs text-gray-500">Guías para el día a día de la tienda.</p>
        </div>
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar: caja, etiquetas, pedido…"
               className="w-full bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm" />
        <nav className="space-y-3 text-sm">
          {GROUPS.map(group => {
            const items = shown.filter(g => g.group === group)
            if (!items.length) return null
            return (
              <div key={group}>
                <p className="text-[11px] uppercase tracking-wider text-gray-500 mb-1">{group}</p>
                {items.map(g => (
                  <button key={g.slug} onClick={() => setParams({ g: g.slug })}
                          className={`block w-full text-left px-2 py-1 rounded ${g.slug === current?.slug ? 'bg-indigo-600 text-white' : 'hover:bg-gray-100 dark:hover:bg-gray-800'}`}>
                    {g.title}{g.owner && <span className="ml-1 text-[10px] opacity-70">(dueño)</span>}
                  </button>
                ))}
              </div>
            )
          })}
          {!shown.length && <p className="text-gray-500">Nada con «{q}».</p>}
        </nav>
        <button onClick={() => print(true)} className="w-full border dark:border-gray-700 rounded px-3 py-2 text-sm hover:border-indigo-500">
          🖨️ Imprimir todo el manual ({guides.length} guías)</button>
      </aside>

      {current && (
        <article className="bg-white dark:bg-gray-800 rounded p-6 max-w-3xl">
          <div className="flex items-start gap-4 mb-4">
            <div className="mr-auto">
              <p className="text-xs text-gray-500 uppercase tracking-wider">{current.group}</p>
              <h2 className="text-2xl font-bold">{current.title}</h2>
              {current.summary && <p className="text-gray-500 mt-1">{current.summary}</p>}
            </div>
            <button onClick={() => print(false)} className="border dark:border-gray-700 rounded px-3 py-2 text-sm whitespace-nowrap hover:border-indigo-500">🖨️ Imprimir</button>
          </div>
          <GuideBody md={current.body} />
        </article>
      )}

      <div id="s7-print" aria-hidden className="s7-manual">
        {printAll ? (
          <>
            <section className="s7-help-page s7-help-cover">
              <img src="/brand/wordmark-dark.png" alt="Sector Seven" />
              <h1>Manual de tienda</h1>
              <p>Cómo se opera Sector Seven día a día: caja, ventas, pedidos, compras de cartas, inventario, eventos y ludoteca.</p>
              <p className="s7-help-kicker">Impreso el {new Date().toLocaleDateString('es-MX', { day: 'numeric', month: 'long', year: 'numeric' })}</p>
            </section>
            <section className="s7-help-page">
              <h1>Contenido</h1>
              {GROUPS.map(group => {
                const items = guides.filter(g => g.group === group)
                return items.length ? (
                  <div key={group} className="s7-help-toc"><h2>{group}</h2>
                    <ol>{items.map(g => <li key={g.slug}><strong>{g.title}</strong> — {g.summary}</li>)}</ol></div>
                ) : null
              })}
            </section>
            {guides.map(g => <PrintedGuide key={g.slug} g={g} />)}
          </>
        ) : current && <PrintedGuide g={current} />}
      </div>
    </div>
  )
}
