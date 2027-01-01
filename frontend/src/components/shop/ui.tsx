// Small building blocks of the Sector Seven online shop.
import { Link } from 'react-router-dom'
import { ExplodingText } from '../exploding'
import { CATEGORY_LABEL, S7_COLORS, gameStyle, money, type ShopItem } from './data.ts'
import { CategoryIcon } from './icons.tsx'
import { Foil } from './Foil.tsx'
import { foilTracking } from './foilTracking.ts'
import { finishName, isFoil } from '../../services/finish'
import { cardPath, productPath } from '../../services/cardPath'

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


export function ProductCard({ item, onAdd }: { item: ShopItem; onAdd: (item: ShopItem) => void }) {
  const g = gameStyle(item.game_id)
  const isCard = item.kind === 'card'
  const foil = isCard && isFoil(item.finish)
  const name = isCard ? item.base_name ?? item.name : item.name
  const href = isCard && item.card_id
    ? cardPath(item.slug, item.card_id, item.finish, true) : productPath(item.slug, item.id)
  const variant = isCard ? [item.treatment, item.finish && item.finish !== 'normal' ? finishName(item.finish) : null].filter(Boolean).join(' / ') : ''
  return (
    <article {...(foil ? foilTracking : {})} className="group relative flex flex-col bg-s7-panel/80 border border-s7-line hover:border-s7-violet s7-cut-sm transition-colors">
      <Foil on={foil && item.available !== 0} className={`relative ${isCard ? 'aspect-[5/7]' : 'aspect-square'} bg-s7-night overflow-hidden ${isCard && item.available === 0 ? 'opacity-75 saturate-[.6]' : ''}`}>
        {item.image_url
          ? <img src={item.image_url} alt={variant ? `${name} (${variant})` : name} loading="lazy"
                 className={`w-full h-full ${isCard ? 'object-cover' : 'object-contain p-3'} group-hover:scale-[1.03] transition-transform duration-300`} />
          : <div className="w-full h-full flex flex-col items-center justify-center gap-2 text-s7-neon">
              {isCard ? <span className="font-s7-mono text-2xl" style={{ color: g.accent }}>{g.short}</span>
                      : <CategoryIcon id={item.product_type ?? 'sealed'} className="w-14 h-14" />}
            </div>}
        <div className="absolute top-2 left-2 right-2 flex flex-wrap gap-1 z-10">
          {item.game_id && <span className="font-s7-mono text-[9px] px-1.5 py-0.5 bg-s7-ink/80 border" style={{ color: g.accent, borderColor: g.accent }}>{g.short}</span>}
          {foil && <span className="font-s7-mono text-[9px] px-1.5 py-0.5 bg-gradient-to-r from-s7-cyan to-s7-pink text-s7-ink font-bold uppercase">{finishName(item.finish)}</span>}
          {isCard && item.finish && !foil && item.finish !== 'normal' && <span className="font-s7-mono text-[9px] px-1.5 py-0.5 bg-s7-ink/80 border border-s7-line text-gray-200 uppercase">{finishName(item.finish)}</span>}
          {isCard && item.treatment && <span className="font-s7-mono text-[9px] px-1.5 py-0.5 bg-s7-ink/80 border border-s7-cyan text-s7-cyan uppercase">{item.treatment}</span>}
        </div>
      </Foil>
      <div className="flex flex-col flex-1 p-3 gap-1">
        <h3 className="text-sm text-white leading-snug line-clamp-2">
          {/* Stretched link: the whole tile opens the card page; the button stays on top. */}
          <Link to={href} className="after:absolute after:inset-0 hover:text-s7-neon">{name}</Link>
        </h3>
        <p className="font-s7-mono text-[10px] uppercase tracking-wider text-gray-400">
          {isCard
            ? [item.set_code, item.by_condition?.length ? null : item.condition, item.rarity].filter(Boolean).join(' · ')
            : CATEGORY_LABEL[item.product_type ?? ''] ?? item.product_type}
        </p>
        {isCard && item.available === 0 ? (
          <div className="mt-auto pt-2 text-xs text-gray-500">Agotado · <span className="text-s7-neon">Avísame</span></div>
        ) : isCard && item.by_condition && item.by_condition.length > 0 ? (
          /* One tile per printing and finish; each condition is a row with its own price and button. */
          <ul className="mt-auto pt-2 space-y-1">
            {item.by_condition.map(b => (
              <li key={b.sku_id} className="flex items-center justify-between gap-2">
                <span className="min-w-0">
                  <span className="font-s7-mono text-[11px] text-gray-300 mr-1.5">{b.condition}</span>
                  <span className="text-sm font-bold text-white">{money(b.price)}</span>
                  <span className="block leading-none"><StockNote available={b.available} /></span>
                </span>
                <button onClick={() => onAdd({ ...item, id: b.sku_id, condition: b.condition, language: b.language, price: b.price, price_cents: b.price_cents, available: b.available })}
                        aria-label={`Agregar ${name} ${b.condition} al carrito`}
                        className="relative z-10 shrink-0 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white text-[11px] font-semibold px-2.5 py-1.5 transition-colors">
                  Agregar
                </button>
              </li>
            ))}
          </ul>
        ) : (
        <div className="mt-auto pt-2 flex items-end justify-between gap-2">
          <div className="flex flex-col">
            <span className="text-lg font-bold text-white">{money(item.price)}</span>
            <StockNote available={item.available} />
          </div>
          <button onClick={() => onAdd(item)} aria-label={`Agregar ${name} al carrito`}
                  className="relative z-10 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white text-xs font-semibold px-3 py-2 transition-colors">
            Agregar
          </button>
        </div>
        )}
      </div>
    </article>
  )
}

