// /ludoteca and /ludoteca/:slug (E10 R2): the in-store game library.
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { money } from '../../components/shop/data'
import { SectionHeading } from '../../components/shop/ui'
import { CategoryIcon } from '../../components/shop/icons'
import { Mascot } from '../../components/Mascot'
import { VoyAIr } from '../../components/shop/VoyAIr'
import { ApartaMesa } from '../../components/shop/ApartaMesa'

interface LGame {
  id: number; title: string; slug: string; cover_url: string | null; summary: string | null; description_md: string | null
  players_min: number | null; players_max: number | null; players_best: number[]; minutes_min: number | null; minutes_max: number | null
  age_min: number | null; complexity: number | null; text_dependence: string | null; tags: string[]; languages: string[]; state: string
  availability: { available: number; on_loan: number; out_of_service: number }
}
interface Info { fee_cents: number; drink: string; hours: string; rules: string[]; filters: Record<string, Record<string, string>> }

const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line'
const LANG: Record<string, string> = { es: 'ES', en: 'EN', multi: 'MULTI', other: 'OTRO' }
const STATE: Record<string, { label: string; cls: string }> = {
  disponible: { label: 'Disponible', cls: 'bg-green-400' }, en_mesa: { label: 'En mesa', cls: 'bg-amber-400' }, fuera_de_servicio: { label: 'Fuera de servicio', cls: 'bg-gray-500' },
}
const FILTERS: [string, string][] = [['players', 'Jugadores'], ['minutes', 'Duración'], ['lang', 'Idioma'], ['text', 'Texto'], ['complexity', 'Complejidad'], ['age', 'Edad']]
const range = (a: number | null, b: number | null, suffix = '') => (a ? (b && b !== a ? `${a}–${b}${suffix}` : `${a}${suffix}`) : null)

export default function Ludoteca() {
  const [info, setInfo] = useState<Info | null>(null)
  const [games, setGames] = useState<LGame[] | null>(null)
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState(params.get('q') ?? '')
  const [rulesOpen, setRulesOpen] = useState(false)
  useEffect(() => { api.get('/public/library/info').then(r => setInfo(r.data)).catch(() => {}) }, [])
  const key = params.toString()
  useEffect(() => { api.get('/public/library/games', { params: Object.fromEntries(new URLSearchParams(key)) }).then(r => setGames(r.data.items)).catch(() => setGames([])) }, [key])
  useEffect(() => {
    const t = setTimeout(() => { if (q !== (params.get('q') ?? '')) { const n = new URLSearchParams(params); if (q) n.set('q', q); else n.delete('q'); setParams(n, { replace: true }) } }, 300)
    return () => clearTimeout(t)
  })  
  const pick = (k: string, v: string) => { const n = new URLSearchParams(params); if (n.get(k) === v) n.delete(k); else n.set(k, v); setParams(n) }
  const chip = (on: boolean) => `px-3 py-1.5 text-xs border transition-all ${on ? 'bg-s7-violet border-s7-violet text-white -translate-y-0.5' : 'border-s7-line text-gray-300 hover:border-s7-neon'}`
  const free = games?.filter(g => g.state === 'disponible').length ?? 0

  return (
    <div className="py-6 space-y-10">
      <section className={`${panel} p-6 sm:p-8 grid md:grid-cols-[1fr_auto] gap-6 items-center relative overflow-hidden`}>
        <div>
          <SectionHeading kicker="ven a jugar" title="LUDOTECA" />
          <p className="text-gray-300 max-w-2xl">Más de una mesa, un anaquel lleno de juegos y alguien que te explica las reglas. Llega con tus amigos (o hazlos aquí) y juega lo que quieras.</p>
          <div className="grid sm:grid-cols-3 gap-3 mt-6">
            <div className="border border-s7-neon p-4"><p className="font-s7-mono text-[10px] uppercase tracking-widest text-s7-cyan">Acceso por persona</p>
              <p className="text-3xl font-bold text-white mt-1">{info ? money(info.fee_cents / 100) : '…'}</p><p className="text-xs text-gray-400">IVA incluido · todo el día</p></div>
            <div className="border border-s7-line p-4"><p className="font-s7-mono text-[10px] uppercase tracking-widest text-s7-lime">Incluye</p>
              <p className="text-white mt-1">Una bebida del día</p><p className="text-xs text-gray-400">y los juegos que quieras, uno a la vez</p></div>
            <div className="border border-s7-line p-4"><p className="font-s7-mono text-[10px] uppercase tracking-widest text-gray-400">Horario</p>
              <p className="text-white mt-1 whitespace-pre-line text-sm">{info?.hours || 'Consulta el horario en Visítanos'}</p></div>
          </div>
          <div className="flex flex-wrap gap-3 mt-6">
            <a href="#juegos" className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3">Ver los juegos</a>
            <button onClick={() => setRulesOpen(o => !o)} aria-expanded={rulesOpen} className="s7-cut-sm border border-s7-line px-6 py-3 hover:border-s7-neon">Reglas de la casa {rulesOpen ? '▴' : '▾'}</button>
          </div>
          <div className={`grid transition-[grid-template-rows] duration-300 ${rulesOpen ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'}`}>
            <ol className="overflow-hidden space-y-2 text-sm text-gray-300 list-decimal pl-5 mt-4">{info?.rules.map(r => <li key={r}>{r}</li>)}</ol>
          </div>
        </div>
        <Mascot pose="pack" className="w-44 hidden md:block" />
      </section>

      <ApartaMesa />
      <VoyAIr />

      <section id="juegos" className="scroll-mt-32">
        <div className="flex flex-wrap items-baseline gap-3 mb-4">
          <h2 className="text-2xl font-bold text-white">El anaquel</h2>
          {games && <span className="text-sm text-gray-400">{games.length} juegos · <span className="text-green-400">{free} libres ahora</span></span>}
        </div>
        <div className="flex flex-wrap gap-2 mb-3">
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Busca un juego…" className="flex-1 min-w-48 bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-3 py-2 text-sm text-white" />
          <button onClick={() => pick('free', '1')} className={chip(params.get('free') === '1')}>● Solo libres ahora</button>
        </div>
        <div className="space-y-2 mb-6">
          {info && FILTERS.map(([k, title]) => (
            <div key={k} className="flex gap-2 items-center overflow-x-auto pb-1">
              <span className="font-s7-mono text-[10px] uppercase tracking-widest text-gray-500 w-24 shrink-0">{title}</span>
              {Object.entries(info.filters[k] ?? {}).map(([v, l]) => <button key={v} onClick={() => pick(k, v)} className={`${chip(params.get(k) === v)} shrink-0`}>{l}</button>)}
            </div>
          ))}
        </div>
        {games === null ? <p className="text-gray-400">Cargando…</p> : games.length === 0 ? (
          <div className={`${panel} p-8 flex items-center gap-6`}><Mascot pose="tableflip" className="w-24" />
            <p className="text-gray-300">{params.toString() ? 'Ningún juego con estos filtros.' : 'Estamos acomodando el anaquel. Vuelve pronto.'}</p></div>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-4">
            {games.map((g, i) => (
              <Link key={g.id} to={`/ludoteca/${g.slug}`} style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }} className={`s7-folder-item ${panel} flex flex-col hover:border-s7-violet group`}>
                <div className="relative aspect-square bg-s7-night overflow-hidden">
                  {g.cover_url ? <img src={g.cover_url} alt={g.title} loading="lazy" className="w-full h-full object-contain p-3 group-hover:scale-[1.04] transition-transform duration-300" />
                    : <div className="w-full h-full flex items-center justify-center"><CategoryIcon id="board_game" className="w-14 h-14 text-s7-neon" /></div>}
                  <span className="absolute top-2 left-2 flex items-center gap-1.5 bg-s7-ink/85 px-2 py-0.5 text-[10px] font-s7-mono uppercase">
                    <span className={`w-2 h-2 rounded-full ${STATE[g.state]?.cls} ${g.state === 'disponible' ? 'animate-pulse' : ''}`} />{STATE[g.state]?.label}</span>
                </div>
                <div className="p-3 flex flex-col gap-1">
                  <p className="text-white text-sm line-clamp-2">{g.title}</p>
                  <p className="font-s7-mono text-[10px] uppercase tracking-wider text-gray-400 flex flex-wrap gap-x-2">
                    {range(g.players_min, g.players_max) && <span>👥 {range(g.players_min, g.players_max)}</span>}
                    {range(g.minutes_min, g.minutes_max, "'") && <span>⏱ {range(g.minutes_min, g.minutes_max, "'")}</span>}
                    {g.age_min != null && <span>{g.age_min}+</span>}
                  </p>
                  <p className="flex gap-1 mt-1">{g.languages.map(l => <span key={l} className="text-[9px] font-s7-mono px-1 border border-s7-line text-gray-300">{LANG[l] ?? l}</span>)}
                    {g.text_dependence === 'none' && <span className="text-[9px] font-s7-mono px-1 border border-s7-lime text-s7-lime">SIN TEXTO</span>}</p>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

export function LudotecaGame() {
  const { slug } = useParams()
  const [g, setG] = useState<(LGame & { copies: { language: string; edition: string | null; free: boolean }[]; sale: { id: number; price_cents: number } | null }) | null | false>(null)
  useEffect(() => { api.get(`/public/library/games/${slug}`).then(r => setG(r.data)).catch(() => setG(false)) }, [slug])
  if (g === null) return <p className="py-16 text-gray-400">Cargando…</p>
  if (g === false) return (
    <div className="py-16 flex items-center gap-6"><Mascot pose="tableflip" className="w-32" />
      <div><p className="text-white text-xl">No encontramos ese juego en la ludoteca.</p><Link to="/ludoteca" className="text-s7-neon">Ver el anaquel →</Link></div></div>
  )
  const facts: [string, string | null][] = [
    ['Jugadores', range(g.players_min, g.players_max)], ['Mejor con', g.players_best.length ? g.players_best.join(', ') : null],
    ['Duración', range(g.minutes_min, g.minutes_max, ' min')], ['Edad', g.age_min != null ? `${g.age_min}+` : null],
    ['Complejidad', g.complexity ? `${g.complexity.toFixed(1)} / 5` : null],
    ['Texto', g.text_dependence ? { none: 'Sin texto: se juega en cualquier idioma', some: 'Algo de texto', heavy: 'Mucho texto' }[g.text_dependence] ?? null : null],
  ]
  return (
    <div className="py-6 grid md:grid-cols-[2fr_3fr] gap-8">
      <div className={`${panel} aspect-square flex items-center justify-center p-6`}>
        {g.cover_url ? <img src={g.cover_url} alt={g.title} className="max-h-full object-contain" /> : <CategoryIcon id="board_game" className="w-32 h-32 text-s7-neon" />}
      </div>
      <div>
        <Link to="/ludoteca" className="text-sm text-s7-neon">← Ludoteca</Link>
        <h1 className="text-3xl sm:text-4xl font-bold text-white mt-2">{g.title}</h1>
        <p className="mt-2 flex items-center gap-2 text-sm"><span className={`w-2.5 h-2.5 rounded-full ${STATE[g.state]?.cls}`} />{STATE[g.state]?.label}
          <span className="text-gray-400">· {g.availability.available} de {g.availability.available + g.availability.on_loan + g.availability.out_of_service} copias libres</span></p>
        <dl className="grid grid-cols-2 gap-3 mt-5 text-sm">
          {facts.filter(([, v]) => v).map(([k, v]) => <div key={k} className={`${panel} p-3`}><dt className="text-gray-400 text-xs">{k}</dt><dd className="text-white">{v}</dd></div>)}
        </dl>
        {g.tags.length > 0 && <p className="flex flex-wrap gap-1 mt-4">{g.tags.map(t => <span key={t} className="text-xs px-2 py-0.5 border border-s7-line text-gray-300">{t}</span>)}</p>}
        {(g.description_md || g.summary) && <p className="text-gray-300 mt-5 whitespace-pre-line">{g.description_md || g.summary}</p>}
        <h2 className="text-white font-semibold mt-6 mb-2">Copias</h2>
        <ul className="text-sm space-y-1">{g.copies.map((c, i) => <li key={i} className="flex gap-2"><span className={c.free ? 'text-green-400' : 'text-amber-400'}>●</span>{{ es: 'Español', en: 'Inglés', multi: 'Multilenguaje', other: 'Otro idioma' }[c.language]}{c.edition && <span className="text-gray-400">· {c.edition}</span>}</li>)}</ul>
        {g.sale && <Link to={`/producto/${g.sale.id}`} className="inline-block mt-6 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3">¿Te gustó? Llévatelo · {money(g.sale.price_cents / 100)}</Link>}
      </div>
    </div>
  )
}
