// E15 «¿Cómo calificamos?»: the five conditions as the store grades them, a comparison table, special cases and
// what each condition means for the price. Texts and photos come from Configuración; drawings until there's a photo.
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api } from '../../services/api'
import { ConditionArt } from '../../components/shop/ConditionArt'

interface Cond { code: string; name: string; en: string; short: string; text: string; photo: string | null
  allowed: string[]; not_allowed: string[]; buy_pct: number }
interface Guide { conditions: Cond[]; table: { wear: string; marks: string[] }[]; special: string[]; credit_bonus_pct: number }

const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line p-5'
const MARK: Record<string, [string, string]> = { si: ['✓', 'text-green-400'], poco: ['un poco', 'text-amber-300'], no: ['✗', 'text-gray-500'] }

export default function ConditionGuide() {
  const [g, setG] = useState<Guide | null>(null)
  const { hash } = useLocation()
  useEffect(() => { api.get<Guide>('/public/shop/conditions').then(r => setG(r.data)).catch(() => {}) }, [])
  useEffect(() => {
    if (g && hash) document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [g, hash])
  if (!g) return <p className="max-w-5xl mx-auto px-4 py-16 text-gray-400">Cargando…</p>
  return (
    <div className="max-w-5xl mx-auto px-4 py-10">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// condiciones</p>
      <h1 className="text-3xl sm:text-4xl font-bold text-white mb-3">¿Cómo calificamos las cartas?</h1>
      <p className="text-gray-300 max-w-3xl mb-8">Usamos cinco condiciones, las mismas para vender y para comprarte. Revisamos cada carta fuera de la funda, con buena luz, por el frente y la vuelta.</p>

      <nav className="flex flex-wrap gap-2 mb-8">
        {g.conditions.map(c => <a key={c.code} href={`#${c.code.toLowerCase()}`} className="s7-cut-sm border border-s7-line px-3 py-1.5 text-sm text-gray-200 hover:border-s7-neon">
          <b className="font-s7-mono text-white">{c.code}</b> {c.name}</a>)}
      </nav>

      <div className="space-y-4 mb-10">
        {g.conditions.map(c => (
          <section key={c.code} id={c.code.toLowerCase()} className={`${panel} grid sm:grid-cols-[8rem_1fr] gap-5 scroll-mt-28`}>
            <div className="flex justify-center">
              {c.photo ? <img src={c.photo} alt={`Carta ${c.code}`} className="w-28 rounded object-cover" loading="lazy" /> : <ConditionArt code={c.code} />}
            </div>
            <div>
              <h2 className="text-xl font-bold text-white"><span className="font-s7-mono text-s7-neon mr-2">{c.code}</span>{c.name} <span className="text-sm font-normal text-gray-400">· {c.en}</span></h2>
              <p className="text-gray-300 mt-2 whitespace-pre-line">{c.text}</p>
              <div className="grid sm:grid-cols-2 gap-3 mt-3 text-sm">
                {c.allowed.length > 0 && <div><p className="text-xs uppercase tracking-widest text-gray-400 mb-1">Puede tener</p>
                  <ul className="text-gray-200 space-y-0.5">{c.allowed.map(a => <li key={a}>✓ {a}</li>)}</ul></div>}
                {c.not_allowed.length > 0 && <div><p className="text-xs uppercase tracking-widest text-gray-400 mb-1">No tiene</p>
                  <ul className="text-gray-400 space-y-0.5">{c.not_allowed.map(a => <li key={a}>✗ {a}</li>)}</ul></div>}
              </div>
            </div>
          </section>
        ))}
      </div>

      <h2 className="font-s7-mono text-xs uppercase tracking-[0.3em] text-s7-cyan mb-3">// comparación</h2>
      <div className={`${panel} overflow-x-auto mb-10`}>
        <table className="w-full text-sm">
          <thead><tr className="text-left text-gray-400"><th className="py-1 pr-4">Desgaste</th>{g.conditions.map(c => <th key={c.code} className="px-2 text-center font-s7-mono text-white">{c.code}</th>)}</tr></thead>
          <tbody>{g.table.map(r => (
            <tr key={r.wear} className="border-t border-s7-line"><td className="py-2 pr-4 text-gray-200">{r.wear}</td>
              {r.marks.map((m, i) => <td key={i} className={`px-2 text-center ${MARK[m]?.[1] ?? ''}`}>{MARK[m]?.[0] ?? m}</td>)}</tr>))}</tbody>
        </table>
      </div>

      <div className="grid md:grid-cols-2 gap-4 mb-10">
        <section className={panel}>
          <h2 className="text-xs uppercase tracking-widest text-gray-400 mb-3">Casos especiales</h2>
          <ul className="space-y-2 text-sm text-gray-300">{g.special.map(s => {
            const [head, ...rest] = s.split(':')
            return <li key={s}>{rest.length ? <><b className="text-white">{head}:</b>{rest.join(':')}</> : s}</li>
          })}</ul>
        </section>
        <section className={panel}>
          <h2 className="text-xs uppercase tracking-widest text-gray-400 mb-3">¿Cómo afecta el precio?</h2>
          <p className="text-sm text-gray-300 mb-3">En la tienda, una condición más baja tiene un precio más bajo: cada carta muestra su precio por condición.</p>
          <p className="text-sm text-gray-300 mb-2">Si nos vendes una carta, la oferta depende de la condición (porcentaje de lo que pagamos por una NM):</p>
          <table className="text-sm mb-2"><tbody>{g.conditions.map(c => (
            <tr key={c.code}><td className="pr-4 font-s7-mono text-white">{c.code}</td><td className="text-gray-300">{c.buy_pct} %</td></tr>))}</tbody></table>
          <p className="text-sm text-gray-400">En crédito de tienda te damos {g.credit_bonus_pct - 100} % más. <Link to="/vende" className="text-s7-neon">Cotiza tus cartas →</Link></p>
        </section>
      </div>

      <section className={panel}>
        <h2 className="text-xs uppercase tracking-widest text-gray-400 mb-2">¿No estás de acuerdo con la condición?</h2>
        <p className="text-sm text-gray-300">Pídenos revisarla juntos en el mostrador. Si compraste en línea y la carta no está en la condición anunciada, la cambiamos o te devolvemos tu dinero; consulta los <Link to="/terminos" className="text-s7-neon">términos</Link> y la política de <Link to="/apartados" className="text-s7-neon">apartados</Link>.</p>
      </section>
    </div>
  )
}
