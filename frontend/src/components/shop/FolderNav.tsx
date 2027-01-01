// Header sections as folders (E8 R2.1): TCG, Juegos de mesa, Hobby y accesorios, Eventos, Visítanos.
// Desktop: a folder opens on hover or click and its panel slides out like a file tab.
// Phone: the same folders as an accordion inside the menu. Product categories land in a
// folder by FOLDER_OF, so a new category (e.g. pinturas) shows up without touching the header.
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { CATEGORY_BLURB, CATEGORY_LABEL, FOLDER_HOME, FOLDER_OF, gameStyle, useShopData, type FolderId } from './data'
import { CategoryIcon } from './icons'

const BG_OCCASIONS: [string, string, string][] = [
  ['para-dos', 'Para dos', 'Para jugar en pareja'], ['cooperativos', 'Cooperativos', 'Todos contra el juego'],
  ['para-fiestas', 'Para fiestas', 'Muchos jugadores, muchas risas'], ['familiares', 'Familiares', 'Para jugar con los niños'],
  ['estrategicos', 'Estratégicos', 'Para pensar en serio'], ['en-espanol', 'En español', 'Caja y reglas en español'],
]
interface Entry { to: string; label: string; hint?: string; dot?: string; icon?: string; chips?: { to: string; label: string }[]
  sets?: { to: string; sealed: string; label: string; icon: string | null; badge: string | null }[] }
const BADGE: Record<string, string> = { preventa: 'Preventa', nuevo: 'Nuevo' }
interface Folder { id: FolderId; label: string; icon: string; blurb: string; entries: Entry[]; footer?: Entry }

function useFolders(): Folder[] {
  const { data } = useShopData()
  const cats = (data.categories.length ? data.categories : Object.keys(CATEGORY_LABEL).map(id => ({ id, name: CATEGORY_LABEL[id], count: 0 })))
  const inFolder = (f: FolderId) => cats.filter(c => (FOLDER_OF[c.id] ?? 'hobby') === f && c.id !== 'single' && c.id !== 'sealed')
    .map(c => ({ to: c.id === 'printed_3d' ? '/taller' : `/catalogo?type=${c.id}`, label: CATEGORY_LABEL[c.id] ?? c.name, hint: CATEGORY_BLURB[c.id], icon: c.id }))
  return [
    {
      id: 'tcg', label: 'TCG', icon: 'single', blurb: 'Singles revisados uno por uno y producto sellado de cada juego.',
      entries: data.games.map(g => ({
        to: `/carta/${g.id}`, label: g.name, dot: gameStyle(g.id).accent,
        chips: [{ to: `/carta/${g.id}`, label: 'Sets' }, { to: `/catalogo?game=${g.id}&type=single`, label: 'Cartas' }, { to: `/sellado/${g.id}`, label: 'Sellado' }],
        sets: (data.newest_sets?.[g.id] ?? []).filter(s => s.slug).map(s => ({ to: `/carta/${s.slug}?in_stock=1`, sealed: `/sellado/${s.slug}`, label: s.name, icon: s.icon, badge: s.badge })),
      })),
      footer: { to: '/sellado', label: 'Todo el sellado por juego y set →' },
    },
    {
      id: 'mesa', label: 'Juegos de mesa', icon: 'board_game', blurb: 'Para la mesa del viernes, en casa o en la tienda.',
      entries: [
        { to: '/juegos-de-mesa', label: 'Todos los juegos de mesa', hint: 'Filtra por jugadores, duración, nivel y más', icon: 'board_game' },
        { to: '/ludoteca', label: 'Juega en la Ludoteca', hint: 'Ven a probarlos en la tienda', icon: 'events' },
        ...BG_OCCASIONS.map(([k, label, hint]) => ({ to: `/juegos-de-mesa?ocasion=${k}`, label, hint, icon: 'board_game' })),
        ...inFolder('mesa').filter(e => !e.to.includes('board_game')),
      ],
      footer: { to: '/juegos-de-mesa?stock=1', label: 'Solo lo que hay en tienda →' },
    },
    { id: 'hobby', label: 'Hobby y accesorios', icon: 'hobby', blurb: 'Protege tus cartas y pinta tus miniaturas.', entries: inFolder('hobby') },
    {
      id: 'eventos', label: 'Eventos', icon: 'events', blurb: 'Torneos, noches casuales y eventos privados.',
      entries: [
        { to: '/eventos', label: 'Cartelera', hint: 'Lo que viene esta semana y el mes', icon: 'events' },
        { to: '/celebra', label: 'Celebra aquí', hint: 'Cumpleaños y grupos: reserva una zona', icon: 'board_game' },
      ],
    },
  ]
}

const ENTRY = 'group/entry flex items-start gap-3 p-2 -mx-2 hover:bg-s7-line/40 transition-colors s7-folder-item'

function Panel({ f }: { f: Folder }) {
  return (
    <div className="grid md:grid-cols-[1fr_14rem] gap-6">
      <ul className={`grid gap-x-6 gap-y-1 ${f.entries.length > 5 ? 'sm:grid-cols-2' : ''}`}>
        {f.entries.map((e, i) => (
          <li key={e.to} style={{ animationDelay: `${40 + i * 30}ms` }} className={ENTRY}>
            {e.dot ? <span className="mt-2 w-2 h-2 rotate-45 shrink-0" style={{ background: e.dot }} />
              : <CategoryIcon id={e.icon ?? 'sealed'} className="w-6 h-6 text-s7-neon shrink-0" />}
            <span className="flex-1 min-w-0">
              <Link to={e.to} className="block text-white group-hover/entry:text-s7-neon">{e.label}</Link>
              {e.hint && <span className="block text-xs text-gray-400">{e.hint}</span>}
              {e.chips && <span className="flex gap-2 mt-0.5">{e.chips.map(c => <Link key={c.to} to={c.to} className="text-[11px] font-s7-mono uppercase text-gray-400 hover:text-white">{c.label}</Link>)}</span>}
              {e.sets && e.sets.length > 0 && <span className="block mt-1 space-y-0.5">{e.sets.map(s => (
                <span key={s.to} className="flex items-center gap-1.5 text-xs">
                  {s.icon ? <img src={s.icon} alt="" className="w-3.5 h-3.5 invert opacity-70" /> : <span className="w-3.5" />}
                  <Link to={s.to} className="text-gray-300 hover:text-s7-neon truncate">{s.label}</Link>
                  {s.badge && <span className={`text-[9px] font-bold uppercase px-1 ${s.badge === 'preventa' ? 'bg-s7-pink text-white' : 'bg-s7-neon text-s7-ink'}`}>{BADGE[s.badge]}</span>}
                  <Link to={s.sealed} className="text-[10px] font-s7-mono uppercase text-gray-500 hover:text-white ml-auto">Sellado</Link>
                </span>))}</span>}
            </span>
          </li>
        ))}
        {f.entries.length === 0 && <li className="text-sm text-gray-400 p-2">Muy pronto.</li>}
      </ul>
      <div className="hidden md:flex flex-col justify-between border-l border-s7-line pl-6">
        <div>
          <CategoryIcon id={f.icon} className="w-10 h-10 text-s7-neon mb-2" />
          <p className="text-sm text-gray-300">{f.blurb}</p>
        </div>
        {f.footer && <Link to={f.footer.to} className="text-sm text-s7-neon hover:text-white mt-4">{f.footer.label}</Link>}
      </div>
    </div>
  )
}

/** Desktop folder bar. */
export function FolderNav() {
  const folders = useFolders()
  const [open, setOpen] = useState<FolderId | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const bar = useRef<HTMLDivElement>(null)
  const location = useLocation()
  useEffect(() => { setOpen(null) }, [location.pathname, location.search, location.hash]) // eslint-disable-line react-hooks/set-state-in-effect
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(null)
    const onClick = (e: MouseEvent) => { if (bar.current && !bar.current.contains(e.target as Node)) setOpen(null) }
    document.addEventListener('keydown', onKey); document.addEventListener('mousedown', onClick)
    return () => { document.removeEventListener('keydown', onKey); document.removeEventListener('mousedown', onClick) }
  }, [])
  const hover = (id: FolderId | null) => { window.clearTimeout(timer.current); timer.current = window.setTimeout(() => setOpen(id), id ? 120 : 220) }
  const current = folders.find(f => f.id === open)
  return (
    <div ref={bar} className="relative hidden md:block" onMouseLeave={() => hover(null)}>
      <div className="max-w-7xl mx-auto px-4 flex items-end gap-1 pt-2 text-sm">
        {folders.map(f => {
          const on = open === f.id
          return (
            // Hover (or keyboard focus) unrolls the folder; a click goes to the folder's page with its filter.
            <Link key={f.id} to={FOLDER_HOME[f.id]} aria-haspopup="true" aria-expanded={on} aria-controls="s7-folder-panel"
              onMouseEnter={() => hover(f.id)} onFocus={() => { window.clearTimeout(timer.current); setOpen(f.id) }}
              onClick={() => { window.clearTimeout(timer.current); setOpen(null) }}
              className={`s7-folder-tab flex items-center gap-2 px-4 py-2 border border-b-0 transition-colors ${on ? 'bg-s7-panel border-s7-line text-white' : 'border-transparent text-gray-300 hover:text-white'}`}>
              <CategoryIcon id={f.icon} className={`w-4 h-4 transition-transform duration-300 ${on ? 'text-s7-neon -rotate-6 scale-110' : ''}`} />
              {f.label}
              <span className={`text-[10px] transition-transform duration-300 ${on ? 'rotate-180 text-s7-neon' : 'text-gray-500'}`}>▾</span>
            </Link>
          )
        })}
        <Link to="/ludoteca" className="flex items-center gap-2 px-4 py-2 text-gray-300 hover:text-white"><CategoryIcon id="board_game" className="w-4 h-4" />Ludoteca</Link>
        <Link to="/vende" className="flex items-center gap-2 px-4 py-2 text-gray-300 hover:text-white"><CategoryIcon id="buylist" className="w-4 h-4" />Vende</Link>
        <Link to="/visitanos" className="flex items-center gap-2 px-4 py-2 text-gray-300 hover:text-white"><CategoryIcon id="visit" className="w-4 h-4" />Visítanos</Link>
      </div>
      {current && (
        <div id="s7-folder-panel" key={current.id} onMouseEnter={() => hover(current.id)}
          className="absolute inset-x-0 top-full z-50 border-y border-s7-line bg-s7-panel shadow-2xl shadow-black/50 s7-folder-panel">
          <div className="max-w-7xl mx-auto px-4 py-5"><Panel f={current} /></div>
        </div>
      )}
    </div>
  )
}

/** Phone menu: the same folders as an accordion. */
export function FolderAccordion({ onNavigate }: { onNavigate: () => void }) {
  const folders = useFolders()
  const [open, setOpen] = useState<FolderId | null>(null)
  return (
    <div className="divide-y divide-s7-line" onClick={e => { if ((e.target as HTMLElement).closest('a')) onNavigate() }}>
      {folders.map(f => (
        <div key={f.id}>
          <button aria-expanded={open === f.id} onClick={() => setOpen(o => (o === f.id ? null : f.id))}
            className="w-full flex items-center gap-3 py-3 text-left text-white">
            <CategoryIcon id={f.icon} className="w-5 h-5 text-s7-neon" />{f.label}
            <span className={`ml-auto transition-transform duration-300 ${open === f.id ? 'rotate-180' : ''}`}>▾</span>
          </button>
          <div className={`grid transition-[grid-template-rows] duration-300 ${open === f.id ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'}`}>
            <div className="overflow-hidden"><div className="pb-3 pl-8">
              <Link to={FOLDER_HOME[f.id]} className="block text-sm text-s7-neon mb-2">Ver todo {f.label} →</Link>
              <Panel f={f} /></div></div>
          </div>
        </div>
      ))}
      <Link to="/ludoteca" className="flex items-center gap-3 py-3 text-white"><CategoryIcon id="board_game" className="w-5 h-5 text-s7-neon" />Ludoteca</Link>
      <Link to="/vende" className="flex items-center gap-3 py-3 text-white"><CategoryIcon id="buylist" className="w-5 h-5 text-s7-neon" />Vende tus cartas</Link>
      <Link to="/visitanos" className="flex items-center gap-3 py-3 text-white"><CategoryIcon id="visit" className="w-5 h-5 text-s7-neon" />Visítanos</Link>
    </div>
  )
}
