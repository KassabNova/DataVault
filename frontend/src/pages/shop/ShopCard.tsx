import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { cardPath, splitCardPath } from '../../services/cardPath'
import { api } from '../../services/api'
import { finishName, isFoil } from '../../services/finish'
import { gameStyle, money, toCartItem, useShopData, type ShopItem } from '../../components/shop/data'
import { Foil } from '../../components/shop/Foil'
import { SetSymbol, type SetRef } from '../../components/shop/SetSymbol'
import { StockAlertButtons } from '../../components/shop/StockAlertButtons'
import { StockNote } from '../../components/shop/ui'
import { useToast } from '../../components/Toast'
import { useCart } from './ShopCart'

interface Offer extends ShopItem { languages: string[] }
interface FinishOption { finish: string; available: number; sold_out: boolean; price: number | null; market_mxn: number | null }
interface Printing {
  card_id: string; slug: string | null; finish: string; name: string; base_name: string; collector_number: string; treatment: string | null
  set: SetRef; image_url: string | null; available: number; price: number | null; price_kind: 'ours' | 'market' | null
}
interface CardDetail {
  card: { id: string; slug: string | null; name: string; base_name: string; game_id: string; rarity: string | null; card_type: string | null
          collector_number: string; treatment: string | null; set: SetRef; image_url: string | null }
  finish: string
  finishes: string[]
  finish_options: FinishOption[]
  market: Record<string, { mxn: number; basis: string; source: string; stale: boolean }>
  conditions: { condition: string; label: string; offers: Record<string, Offer>; marked?: Record<string, (Offer & { marks: string[] })[]> }[]
  in_stock: number
  other_printings: Printing[]
  other_counts: { available: number; total: number }
}

const CONDITION_HELP: Record<string, string> = {      // same short texts as app/catalog/conditions.py (/condiciones)
  NM: 'Como salida del sobre. A lo mucho un desgaste mínimo en una orilla.',
  LP: 'Poco uso: desgaste ligero en orillas y esquinas, algún rayón leve.',
  MP: 'Uso claro: orillas gastadas, rayones, quizá un doblez menor.',
  HP: 'Mucho uso: desgaste fuerte, dobleces o curvas, aún se juega en funda.',
  DMG: 'Rasgaduras, daño de agua, escritura o dobleces grandes.',
}
const number = (n: string) => n.replace(/#\d+$/, '')
const variantLabel = (treatment: string | null, finish: string) =>
  [treatment, finish !== 'normal' ? finishName(finish) : null].filter(Boolean).join(' / ')

/** /carta/<game>/<set>/<number>-<name>[/<finish>] (or the old /carta?id=): one printing and finish, its copies by condition, and its other printings. */
export default function ShopCard() {
  const [params] = useSearchParams()
  const rest = useParams()['*'] ?? ''
  const navigate = useNavigate()
  const fromPath = rest ? splitCardPath(rest) : null
  const id = fromPath ? '' : params.get('id') ?? ''
  const slug = fromPath?.slug ?? ''
  const wanted = fromPath ? fromPath.finish ?? '' : params.get('finish') ?? ''
  const key = `${id}|${slug}|${wanted}`
  const [state, setState] = useState<{ key: string; data: CardDetail | null; error: boolean }>({ key: '', data: null, error: false })
  const { data: { store } } = useShopData()
  const { addItem } = useCart()
  const toast = useToast()

  useEffect(() => {
    let cancelled = false
    api.get<CardDetail>('/public/shop/card', { params: slug ? { slug, finish: wanted || undefined } : { id, finish: wanted || undefined } })
      .then(r => { if (!cancelled) setState({ key, data: r.data, error: false }) })
      .catch(() => { if (!cancelled) setState({ key, data: null, error: true }) })
    return () => { cancelled = true }
  }, [id, slug, wanted, key])

  // an old /carta?id= link: show the readable address instead
  useEffect(() => {
    const d = state.data
    if (d && !slug && d.card.slug) navigate(cardPath(d.card.slug, d.card.id, wanted || null), { replace: true })
  }, [state.data, slug, wanted, navigate])

  // Same title the server puts in the page head (E11 R7), kept current while browsing between printings
  useEffect(() => {
    const d = state.data
    if (!d) return
    const v = variantLabel(d.card.treatment, d.finish)
    document.title = `${d.card.base_name} (${(d.card.set.code ?? '').toUpperCase()} ${number(d.card.collector_number)})${v ? ` / ${v}` : ''} · Sector Seven`
  }, [state.data])

  if (state.key !== key) return <p className="text-gray-400 py-16 text-center">Cargando…</p>
  if (state.error || !state.data) {
    return (
      <div className="text-center py-16">
        <img src="/brand/mascot-throw.webp" alt="" className="w-40 mx-auto mb-4 opacity-80" />
        <p className="text-white font-semibold">No encontramos esa carta.</p>
        <Link to="/catalogo" className="text-s7-neon hover:text-white text-sm">Volver al catálogo →</Link>
      </div>
    )
  }

  const { card, finish, finish_options, conditions, other_printings, other_counts } = state.data
  const g = gameStyle(card.game_id)
  const option = finish_options.find(o => o.finish === finish)
  const soldOut = !option || option.sold_out
  const rows = conditions.flatMap(c => [
    ...(c.offers[finish] ? [{ key: c.condition, condition: c.condition, label: c.label, o: c.offers[finish], marks: [] as string[] }] : []),
    ...(c.marked?.[finish] ?? []).map(m => ({ key: `${c.condition}-${m.id}`, condition: c.condition, label: c.label, o: m as Offer, marks: m.marks })),
  ])
  const badge = variantLabel(card.treatment, finish)
  const add = (o: Offer) => { addItem(toCartItem(o)); toast(`${card.base_name} (${o.condition}${finish !== 'normal' ? ` ${finishName(finish)}` : ''}) → carrito`) }
  const ask = store.whatsapp
    ? `https://wa.me/${store.whatsapp}?text=${encodeURIComponent(`Hola Sector Seven, ¿tienen ${card.base_name} (${card.set.name} #${number(card.collector_number)}${badge ? `, ${badge}` : ''})?`)}`
    : null

  return (
    <div>
      <nav className="font-s7-mono text-xs uppercase tracking-widest text-gray-500 mb-6 flex gap-2 flex-wrap">
        <Link to="/" className="hover:text-white">Inicio</Link><span>/</span>
        <Link to={`/carta/${card.game_id}`} className="hover:text-white" style={{ color: g.accent }}>{g.short}</Link><span>/</span>
        {card.set.slug ? <Link to={`/carta/${card.set.slug}?in_stock=1`} className="hover:text-white">{card.set.name}</Link> : <span>{card.set.name}</span>}<span>/</span>
        <span>#{number(card.collector_number)}</span>
      </nav>

      <div className="grid md:grid-cols-[minmax(0,380px)_1fr] gap-8 lg:gap-12">
        <div className="relative">
          <div className="absolute -inset-6 rounded-full blur-3xl opacity-40" style={{ background: g.accent }} aria-hidden />
          {card.image_url
            ? <Foil on={isFoil(finish)} className="relative rounded-[4%] shadow-2xl"><img src={card.image_url} alt={`${card.base_name}${badge ? ` (${badge})` : ''}`} className="block w-full rounded-[4%]" /></Foil>
            : <div className="relative aspect-[5/7] s7-cut bg-s7-panel border border-s7-line flex items-center justify-center font-s7-mono text-4xl" style={{ color: g.accent }}>{g.short}</div>}
        </div>

        <div className="min-w-0">
          <p className="font-s7-mono text-xs tracking-[0.3em] uppercase mb-2" style={{ color: g.accent }}>// {g.blurb || card.game_id}</p>
          <h1 className="text-3xl sm:text-4xl font-bold text-white leading-tight">
            {card.base_name} <SetSymbol set={card.set} /> <span className="text-gray-400 font-normal">({number(card.collector_number)})</span>
          </h1>
          <p className="mt-2 text-gray-400">{card.set.slug ? <Link to={`/carta/${card.set.slug}?in_stock=1`} className="hover:text-white underline decoration-dotted">{card.set.name}</Link> : card.set.name}{[card.rarity, card.card_type].filter(Boolean).map(x => ` · ${x}`)}</p>
          {badge && (
            <span className="mt-3 inline-block s7-cut-sm bg-s7-night border border-s7-line px-3 py-1 font-s7-mono text-xs uppercase tracking-widest text-s7-cyan">{badge}</span>
          )}

          {finish_options.length > 1 && (
            <div className="mt-6" role="group" aria-label="Acabado">
              <p className="font-s7-mono text-[10px] uppercase tracking-widest text-gray-500 mb-2">Acabado</p>
              <div className="flex flex-wrap gap-2">
                {finish_options.map(o => (
                  <Link key={o.finish} to={cardPath(card.slug, card.id, o.finish, true)} replace aria-current={o.finish === finish ? 'true' : undefined}
                    className={`s7-cut-sm border px-3 py-2 text-sm transition-colors ${o.finish === finish
                      ? 'border-s7-neon bg-s7-violet/30 text-white'
                      : o.sold_out ? 'border-s7-line text-gray-500 hover:border-gray-400' : 'border-s7-line text-gray-200 hover:border-s7-neon'}`}>
                    <span className="font-semibold">{finishName(o.finish)}</span>
                    <span className="block text-xs">{o.sold_out ? 'Agotado' : o.price != null ? `desde ${money(o.price)}` : ''}</span>
                  </Link>
                ))}
              </div>
            </div>
          )}

          <div className="mt-6">
            {soldOut ? (
              <>
                <span className="inline-block s7-cut-sm bg-s7-night border border-s7-line px-3 py-1 font-s7-mono text-xs uppercase tracking-widest text-gray-400">Agotado</span>
                <div className="mt-3"><button disabled className="s7-cut-sm bg-gray-700 text-gray-400 font-semibold px-6 py-3 cursor-not-allowed">Agotado</button></div>
                <p className="mt-2 text-sm text-gray-400">
                  Esta versión no está disponible.{other_counts.total > 0 ? ' Abajo puedes ver si hay otras.' : ''}
                </p>
                <StockAlertButtons cardId={card.id} finish={finish} />
              </>
            ) : (
              <p className="text-3xl font-bold text-white">{option?.price != null ? `desde ${money(option.price)}` : ''}</p>
            )}
            <BuyOffer cardId={card.id} finish={finish} name={card.base_name} setCode={card.set?.code ?? null} number={card.collector_number} />
          </div>

          {rows.length > 0 && (
            <>
              <h2 className="mt-8 mb-3 font-s7-mono text-xs uppercase tracking-[0.3em] text-s7-cyan">// precio por condición · {option?.available} disponibles · <Link to="/condiciones" className="normal-case tracking-normal text-s7-neon hover:text-white">¿cómo calificamos?</Link></h2>
              <div className="s7-cut-sm border border-s7-line divide-y divide-s7-line">
                {rows.map(c => {
                  const o = c.o
                  return (
                    <div key={c.key} className="flex flex-wrap items-center gap-4 px-4 py-3 bg-s7-panel/60">
                      <div className="flex-1 min-w-[10rem]">
                        <Link to={`/condiciones#${c.condition.toLowerCase()}`} className="font-s7-mono text-white font-bold hover:text-s7-neon" title="¿Qué significa esta condición?">{c.condition}</Link>
                        <span className="ml-2 text-xs text-gray-400">{c.label}</span>
                        {c.marks.map(m => <span key={m} className="ml-2 text-[10px] font-bold uppercase bg-s7-cyan text-s7-ink px-1">{m}</span>)}
                        <span className="block text-[11px] text-gray-500">{CONDITION_HELP[c.condition]}</span>
                      </div>
                      <div className="text-right">
                        <p className="text-lg font-bold text-white">{money(o.price)}</p>
                        <p className="font-s7-mono text-[10px] uppercase text-gray-400">{o.languages.join(' · ')}</p>
                        <StockNote available={o.available} />
                      </div>
                      <button onClick={() => add(o)} className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white text-xs font-semibold px-3 py-2">
                        Agregar
                      </button>
                    </div>
                  )
                })}
              </div>
            </>
          )}

          <div className="mt-6 flex flex-wrap items-center gap-3 text-sm text-gray-400">
            <span>{soldOut ? 'No la tenemos en línea ahora.' : '¿Buscas otra condición o idioma?'} Pregúntanos, puede estar en tienda.</span>
            {ask && <a href={ask} target="_blank" rel="noreferrer" className="s7-cut-sm border border-s7-cyan text-s7-cyan hover:bg-s7-cyan hover:text-s7-ink px-3 py-1.5 font-semibold">WhatsApp</a>}
          </div>
        </div>
      </div>

      <OtherPrintings items={other_printings} counts={other_counts} />
    </div>
  )
}

function OtherPrintings({ items, counts }: { items: Printing[]; counts: { available: number; total: number } }) {
  const [open, setOpen] = useState(false)
  if (counts.total === 0) return null
  const inStock = items.filter(i => i.available > 0)
  const soldOut = items.filter(i => i.available === 0)
  const hiddenCount = counts.total - counts.available
  return (
    <section className="mt-12">
      <h2 className="text-xl font-bold text-white">Otras impresiones</h2>
      <p className="mt-1 text-sm text-gray-400">
        La misma carta en otras ediciones, de la más barata a la más cara. Hay {counts.available} {counts.available === 1 ? 'disponible' : 'disponibles'} de {counts.total}.
      </p>
      {inStock.length > 0 && <PrintingGrid items={inStock} />}
      {soldOut.length > 0 && (
        <>
          <button type="button" onClick={() => setOpen(v => !v)} aria-expanded={open}
            className="mt-4 s7-cut-sm border border-s7-line text-gray-200 hover:border-s7-neon px-4 py-2 text-sm">
            {open ? 'Ocultar no disponibles' : `Mostrar ${hiddenCount} no ${hiddenCount === 1 ? 'disponible' : 'disponibles'}`}
          </button>
          {open && (
            <>
              <PrintingGrid items={soldOut} />
              {soldOut.length < hiddenCount && <p className="mt-2 text-xs text-gray-500">Se muestran {soldOut.length} de las {hiddenCount} agotadas.</p>}
            </>
          )}
        </>
      )}
    </section>
  )
}

function PrintingGrid({ items }: { items: Printing[] }) {
  return (
    <ul className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-2">
      {items.map(p => {
        const label = variantLabel(p.treatment, p.finish)
        const out = p.available === 0
        return (
          <li key={`${p.card_id}|${p.finish}`}>
            <Link to={cardPath(p.slug, p.card_id, p.finish, true)}
              className="flex items-center gap-3 s7-cut-sm border border-s7-line bg-s7-panel/60 hover:border-s7-neon p-2 transition-colors">
              <Foil on={isFoil(p.finish) && !out} className="relative h-[70px] w-[50px] shrink-0 bg-s7-night">
                {p.image_url && <img src={p.image_url} alt="" loading="lazy" className={`absolute inset-0 h-full w-full object-contain ${out ? 'opacity-75 saturate-[.6]' : ''}`} />}
              </Foil>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium text-white">
                  {p.set.code ? `(${p.set.code.toUpperCase()}) ` : ''}({number(p.collector_number)}){label ? ` / ${label}` : ''}
                </span>
                <span className="block truncate text-xs text-gray-400">{p.base_name} <SetSymbol set={p.set} /> {p.set.name}</span>
                <span className="mt-1 flex items-baseline gap-2">
                  {p.price != null && p.price_kind === 'ours' && <span className="font-semibold text-s7-neon">{money(p.price)}</span>}
                  {out ? <span className="text-xs text-gray-500">Agotado</span> : <StockNote available={p.available} />}
                </span>
              </span>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}


/** E14: «Te la compramos en $X» (NM, our cash offer) with a link that adds it to the /vende list. */
function BuyOffer({ cardId, finish, name, setCode, number }: { cardId: string; finish: string; name: string; setCode: string | null; number: string }) {
  const [offer, setOffer] = useState<{ id: string; cents: number } | null>(null)
  useEffect(() => {
    if (!['normal', 'foil', 'etched'].includes(finish)) return
    api.get(`/public/buylist/offer/${cardId}`, { params: { finish } })
      .then(r => setOffer(r.data.offer_cents > 0 && !r.data.excluded_reason ? { id: `${cardId}|${finish}`, cents: r.data.offer_cents } : null))
      .catch(() => setOffer(null))
  }, [cardId, finish])
  if (!offer || offer.id !== `${cardId}|${finish}`) return null
  const qs = new URLSearchParams({ card: cardId, finish, name, number, ...(setCode ? { set: setCode } : {}) })
  return (
    <p className="mt-3 text-sm text-gray-300">¿Tienes una? Te la compramos en <b className="text-white">{money(offer.cents / 100)}</b> (NM, efectivo).{' '}
      <Link to={`/vende?${qs}`} className="text-s7-neon hover:text-white">Véndela →</Link></p>
  )
}
