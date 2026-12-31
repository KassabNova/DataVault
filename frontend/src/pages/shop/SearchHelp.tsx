// E13 R2c.3: «¿Cómo buscar?» in Spanish and English (?lang=en). Examples open the catalog with that search.
import { Link, useSearchParams } from 'react-router-dom'

type L = 'es' | 'en'
interface Row { k: string; es: string; en: string; ex: string[]; games?: string }

const ROWS: Row[] = [
  { k: 'palabras', es: 'Busca en el nombre. Comillas para una frase; !"…" para el nombre exacto.', en: 'Searches the name. Quotes for a phrase; !"…" for the exact name.', ex: ['sheoldred', '!"lightning bolt"'] },
  { k: 'c:  color:', es: 'Colores. Letras (c:rg), nombres (c:blue), gremios y fragmentos (c:izzet, c:esper), c:c incoloras, c:m multicolor, un número de colores. : o >= al menos, = exactamente, <= como máximo.',
    en: 'Colors. Letters (c:rg), names (c:blue), guilds and shards (c:izzet, c:esper), c:c colorless, c:m multicolor, a number of colors. : or >= at least, = exactly, <= at most.', ex: ['c:rg', 'c=2', 'c:izzet t:instant'] },
  { k: 'id:', es: 'Identidad de color (Commander).', en: 'Color identity (Commander).', ex: ['id<=esper t:creature'], games: 'Magic' },
  { k: 't:  type:', es: 'Tipo; acepta partes de palabra.', en: 'Type line; partial words work.', ex: ['t:goblin -t:creature', 't:legend'] },
  { k: 'o:  oracle:', es: 'Texto de la carta. ~ es el nombre de la carta.', en: 'Rules text. ~ stands for the card name.', ex: ['o:"draw a card"', 'o:"~ enters tapped"'] },
  { k: 'kw:', es: 'Habilidad clave.', en: 'Keyword ability.', ex: ['kw:flying -t:creature'], games: 'Magic' },
  { k: 'mv  cost  hp', es: 'El número del juego: valor de maná (Magic), energía (Riftbound), costo de tinta (Lorcana), costo (One Piece, SWU), PS (Pokémon). Con = > < >= <= != ; mv:even / mv:odd.',
    en: "The game's number: mana value (Magic), energy (Riftbound), ink cost (Lorcana), cost (One Piece, SWU), HP (Pokémon). With = > < >= <= != ; mv:even / mv:odd.", ex: ['mv>=5', 'hp>=200'] },
  { k: 'm:  mana:', es: 'Símbolos en el costo de maná.', en: 'Symbols in the mana cost.', ex: ['m:2WW', 'm:{R/P}'], games: 'Magic' },
  { k: 'pow  tou  loy', es: 'Fuerza, resistencia, lealtad; también entre sí.', en: 'Power, toughness, loyalty; also against each other.', ex: ['pow>=8', 'pow>tou c:w'], games: 'Magic' },
  { k: 'r:  rarity:', es: 'Rareza; r>=rare.', en: 'Rarity; r>=rare.', ex: ['r:mythic', 'r>=rare'] },
  { k: 's:  e:  cn:', es: 'Set y número de colección.', en: 'Set and collector number.', ex: ['s:dmu', 's:dmu cn:107'] },
  { k: 'f:  format:', es: 'Legal en un formato.', en: 'Legal in a format.', ex: ['f:commander t:artifact', 'f:modern'], games: 'Magic' },
  { k: 'is:', es: 'Doble cara (is:dfc, is:mdfc, is:transform, is:split), acabado (is:foil, is:nonfoil), tratamiento (is:showcase, is:borderless, is:extendedart, is:fullart, is:serialized).',
    en: 'Double-faced (is:dfc, is:mdfc, is:transform, is:split), finish (is:foil, is:nonfoil), treatment (is:showcase, is:borderless, is:extendedart, is:fullart, is:serialized).', ex: ['is:foil is:showcase', 'is:dfc'] },
  { k: 'year', es: 'Año del set.', en: 'Set release year.', ex: ['year>=2023 r:mythic'] },
  { k: 'cond:  price  lang:', es: 'De Sector Seven: condición de la copia, nuestro precio en pesos, idioma.', en: "Sector Seven's own: copy condition, our price in pesos, language.", ex: ['cond:nm price<200', 'lang:es'] },
  { k: '-  or  ( )', es: 'Quita (-), alternativas (or) y grupos.', en: 'Negate (-), alternatives (or) and grouping.', ex: ['(c:r or c:g) -t:instant'] },
]

export default function SearchHelp() {
  const [params, setParams] = useSearchParams()
  const lang: L = params.get('lang') === 'en' ? 'en' : 'es'
  const t = (es: string, en: string) => (lang === 'es' ? es : en)
  return (
    <div className="py-6 max-w-4xl">
      <div className="flex items-start gap-4 flex-wrap">
        <div className="mr-auto">
          <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// {t('búsqueda', 'search')}</p>
          <h1 className="text-3xl font-bold text-white">{t('¿Cómo buscar?', 'How to search')}</h1>
          <p className="text-gray-300 mt-2 max-w-2xl">{t('El buscador entiende la misma sintaxis que Scryfall: combina palabras clave para encontrar justo lo que quieres. Funciona en todos los juegos; algunas claves son solo de Magic.',
            'The search box understands the same syntax as Scryfall: combine keywords to find exactly what you want. It works for every game; some keys are Magic only.')}</p>
        </div>
        <div className="flex border border-s7-line" role="group" aria-label="Idioma / Language">
          {(['es', 'en'] as const).map(l => (
            <button key={l} onClick={() => setParams(l === 'es' ? {} : { lang: 'en' }, { replace: true })} aria-pressed={lang === l}
              className={`px-3 py-1.5 text-sm ${lang === l ? 'bg-s7-violet text-white' : 'text-gray-300'}`}>{l === 'es' ? 'Español' : 'English'}</button>
          ))}
        </div>
      </div>
      <div className="mt-6 s7-cut-sm border border-s7-line divide-y divide-s7-line">
        {ROWS.map(r => (
          <div key={r.k} className="grid sm:grid-cols-[150px_1fr] gap-2 px-4 py-3 bg-s7-panel/60">
            <code className="font-s7-mono text-s7-neon text-sm">{r.k}</code>
            <div>
              <p className="text-sm text-gray-200">{r[lang]}{r.games && <span className="text-xs text-gray-500"> · {t('solo', 'only')} {r.games}</span>}</p>
              <div className="mt-1 flex flex-wrap gap-2">{r.ex.map(e => (
                <Link key={e} to={`/catalogo?folder=tcg&type=single&q=${encodeURIComponent(e)}`} className="font-s7-mono text-xs border border-s7-line hover:border-s7-neon text-gray-300 px-2 py-0.5">{e}</Link>
              ))}</div>
            </div>
          </div>
        ))}
      </div>
      <p className="text-xs text-gray-500 mt-4">{t('Si una palabra clave no existe, te lo decimos y la ignoramos. No se puede buscar por precio de mercado ni por artista.',
        "If a keyword doesn't exist, we tell you and ignore it. Market prices and artists can't be searched.")}</p>
    </div>
  )
}
