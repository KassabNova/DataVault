// Small building blocks of the Sector Seven online shop.
import { Link } from 'react-router-dom'
import { ExplodingText } from '../exploding'
import { CATEGORY_LABEL, S7_COLORS, gameStyle, money, type ShopItem } from './data.ts'
import { CategoryIcon } from './icons.tsx'

/** Kicker + exploding heading used on every section of the shop. */
export function SectionHeading({ kicker, title, action }: { kicker: string; title: string; action?: { to: string; label: string } }) {
  return (
    <div className="flex items-end justify-between gap-4 mb-5">
      <div>
        <p className="font-s7-mono text-xs tracking-[0.3em] text-s7-cyan uppercase mb-2">// {kicker}</p>
        <h2 className="text-white w-full max-w-md">
          <ExplodingText text={title} colors={S7_COLORS} trigger="word" className="h-7 sm:h-9 w-auto max-w-full" />
        </h2>
      </div>
      {action && (
        <Link to={action.to} className="shrink-0 font-s7-mono text-xs uppercase tracking-widest text-s7-neon hover:text-white">
          {action.label} →
        </Link>
      )}
    </div>
  )
}

/** "Última pieza", "Quedan 3": shown only when stock is low. */
export function StockNote({ available }: { available: number }) {
  if (available > 3) return null
  return (
    <span className="font-s7-mono text-[10px] uppercase tracking-wider text-s7-pink">
      {available === 1 ? 'Última pieza' : `Quedan ${available}`}
    </span>
  )
}

const LANG: Record<string, string> = { en: 'EN', es: 'ES', jp: 'JP', ja: 'JP', fr: 'FR', de: 'DE', it: 'IT', pt: 'PT' }

export function ProductCard({ item, onAdd }: { item: ShopItem; onAdd: (item: ShopItem) => void }) {
  const g = gameStyle(item.game_id)
  const isCard = item.kind === 'card'
  return (
    <article className="group relative flex flex-col bg-s7-panel/80 border border-s7-line hover:border-s7-violet s7-cut-sm transition-colors">
      <div className={`relative ${isCard ? 'aspect-[5/7]' : 'aspect-square'} bg-s7-night overflow-hidden`}>
        {item.image_url
          ? <img src={item.image_url} alt={item.name} loading="lazy"
                 className={`w-full h-full ${isCard ? 'object-cover' : 'object-contain p-3'} group-hover:scale-[1.03] transition-transform duration-300`} />
          : <div className="w-full h-full flex flex-col items-center justify-center gap-2 text-s7-neon">
              {isCard ? <span className="font-s7-mono text-2xl" style={{ color: g.accent }}>{g.short}</span>
                      : <CategoryIcon id={item.product_type ?? 'sealed'} className="w-14 h-14" />}
            </div>}
        <div className="absolute top-2 left-2 flex gap-1">
          {item.game_id && <span className="font-s7-mono text-[9px] px-1.5 py-0.5 bg-s7-ink/80 border" style={{ color: g.accent, borderColor: g.accent }}>{g.short}</span>}
          {item.is_foil && <span className="font-s7-mono text-[9px] px-1.5 py-0.5 bg-gradient-to-r from-s7-cyan to-s7-pink text-s7-ink font-bold">FOIL</span>}
        </div>
      </div>
      <div className="flex flex-col flex-1 p-3 gap-1">
        <h3 className="text-sm text-white leading-snug line-clamp-2">
          {/* Stretched link: the whole tile opens the card page; the button stays on top. */}
          {isCard && item.card_id
            ? <Link to={`/carta?id=${encodeURIComponent(item.card_id)}`} className="after:absolute after:inset-0 hover:text-s7-neon">{item.name}</Link>
            : <Link to={`/producto/${item.id}`} className="after:absolute after:inset-0 hover:text-s7-neon">{item.name}</Link>}
        </h3>
        <p className="font-s7-mono text-[10px] uppercase tracking-wider text-gray-400">
          {isCard
            ? [item.condition, item.language && (LANG[item.language] ?? item.language.toUpperCase()), item.rarity].filter(Boolean).join(' · ')
            : CATEGORY_LABEL[item.product_type ?? ''] ?? item.product_type}
        </p>
        <div className="mt-auto pt-2 flex items-end justify-between gap-2">
          <div className="flex flex-col">
            <span className="text-lg font-bold text-white">{money(item.price)}</span>
            <StockNote available={item.available} />
          </div>
          <button onClick={() => onAdd(item)} aria-label={`Agregar ${item.name} al carrito`}
                  className="relative z-10 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white text-xs font-semibold px-3 py-2 transition-colors">
            Agregar
          </button>
        </div>
      </div>
    </article>
  )
}

