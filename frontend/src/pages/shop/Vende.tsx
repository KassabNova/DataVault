// E14 «Vende tus cartas»: our offers (cash and store credit, never market prices), a list kept in the browser,
// and «Enviar a la tienda» (needs an account) which creates a quote valid for a few days. Cards are checked and
// paid at the counter.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { finishName } from '../../services/finish'
import { useSession } from '../../app/session'
import { useShopData } from '../../components/shop/data'
import { cardPath } from '../../services/cardPath'

interface Option { finish: string; offer_cents: number; credit_offer_cents: number; flagged: boolean; excluded_reason: string | null
  wanted_bonus_pct: number; full_market?: boolean; max_quantity: number }
interface Tile { card_id: string; name: string; game_id: string; set_code: string | null; set_name: string | null; number: string
  image: string | null; slug: string | null; options: Option[] }
interface Status { enabled: boolean; quote_days: number; max_per_card: number; credit_bonus_pct: number; conditions: Record<string, number> }
interface ListLine { card_id: string; finish: string; condition: string; language: string; quantity: number
  name: string; set_code: string | null; number: string | null; image: string | null }
interface Price { card_id: string; finish: string; condition: string; language: string; offer_cents: number; credit_offer_cents: number
  excluded_reason: string | null; max_quantity: number; flagged?: boolean }
interface Sent { id: number; valid_until: string; cash_total_cents: number; credit_total_cents: number }

const LIST_KEY = 's7_buylist'
const CONDITIONS: [string, string][] = [['NM', 'Casi nueva (NM)'], ['LP', 'Poco jugada (LP)'], ['MP', 'Jugada (MP)'], ['HP', 'Muy jugada (HP)'], ['DMG', 'Dañada (DMG)']]
const LANGS: [string, string][] = [['en', 'Inglés'], ['es', 'Español'], ['ja', 'Japonés'], ['fr', 'Francés'], ['de', 'Alemán'], ['it', 'Italiano'], ['pt', 'Portugués'], ['zh', 'Chino']]
const field = 'bg-s7-ink border border-s7-line text-white px-3 py-2 text-sm focus:border-s7-neon outline-none'
const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line p-4'
const key = (l: { card_id: string; finish: string; condition: string; language: string }) => `${l.card_id}|${l.finish}|${l.condition}|${l.language}`
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'long', timeStyle: 'short' })

function readList(): ListLine[] {
  try { return JSON.parse(localStorage.getItem(LIST_KEY) || '[]') } catch { return [] }
}

export default function Vende() {
  const { account } = useSession()
  const { data } = useShopData()
  const [params] = useSearchParams()
  const [status, setStatus] = useState<Status | null>(null)
  const [q, setQ] = useState(params.get('q') ?? '')
  const [game, setGame] = useState('')
  const [condition, setCondition] = useState('NM')
  const [language, setLanguage] = useState('en')
  const [tiles, setTiles] = useState<Tile[] | null>(null)
  const [page, setPage] = useState(1)
  const [more, setMore] = useState(false)
  const [list, setList] = useState<ListLine[]>(readList)
  const [prices, setPrices] = useState<Record<string, Price>>({})
  const [note, setNote] = useState('')
  const [sent, setSent] = useState<Sent | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => { api.get<Status>('/public/buylist/status').then(r => setStatus(r.data)).catch(() => {}) }, [])
  useEffect(() => { localStorage.setItem(LIST_KEY, JSON.stringify(list)) }, [list])

  const search = useCallback((p: number) => {
    api.get('/public/buylist/offers', { params: { q: q || undefined, game: game || undefined, condition, language, page: p } })
      .then(r => { setTiles(t => (p === 1 ? r.data.items : [...(t ?? []), ...r.data.items])); setMore(r.data.has_more); setPage(p) })
      .catch(() => setTiles([]))
  }, [q, game, condition, language])
  useEffect(() => {
    if (!status?.enabled) return
    const t = setTimeout(() => search(1), 300)
    return () => clearTimeout(t)
  }, [search, status])

  // current offers for the list (they change with the market until the list is sent)
  const listKey = list.map(key).join(',')
  useEffect(() => {
    if (!status?.enabled || !list.length) return
    api.post<Price[]>('/public/buylist/prices', { lines: list.map(({ card_id, finish, condition, language }) => ({ card_id, finish, condition, language })) })
      .then(r => setPrices(Object.fromEntries(r.data.map(p => [key(p), p])))).catch(() => {})
  }, [listKey, status]) // eslint-disable-line react-hooks/exhaustive-deps

  const add = (t: Tile, o: Option) => {
    setSent(null)
    setList(l => {
      const k = key({ card_id: t.card_id, finish: o.finish, condition, language })
      const found = l.find(x => key(x) === k)
      if (found) return l.map(x => (key(x) === k ? { ...x, quantity: Math.min(x.quantity + 1, o.max_quantity) } : x))
      return [...l, { card_id: t.card_id, finish: o.finish, condition, language, quantity: 1, name: t.name, set_code: t.set_code, number: t.number, image: t.image }]
    })
  }
  const setQty = (k: string, n: number) => setList(l => (n <= 0 ? l.filter(x => key(x) !== k) : l.map(x => (key(x) === k ? { ...x, quantity: n } : x))))

  // «Te la compramos» link from a card page: /vende?card=<id>&finish=<finish>
  useEffect(() => {
    const card = params.get('card')
    if (!card) return
    const fin = params.get('finish') || 'normal'
    api.get(`/public/buylist/offer/${card}`, { params: { finish: fin } }).then(() => {
      setList(l => (l.some(x => x.card_id === card && x.finish === fin) ? l
        : [...l, { card_id: card, finish: fin, condition: 'NM', language: 'en', quantity: 1, name: params.get('name') || card, set_code: params.get('set'), number: params.get('number'), image: null }]))
    }).catch(() => {})
  }, [params])

  const totals = useMemo(() => list.reduce((a, l) => {
    const p = prices[key(l)]
    return p ? { cash: a.cash + p.offer_cents * l.quantity, credit: a.credit + p.credit_offer_cents * l.quantity, units: a.units + l.quantity } : a
  }, { cash: 0, credit: 0, units: 0 }), [list, prices])
  const blocked = list.filter(l => { const p = prices[key(l)]; return p && (p.excluded_reason || !p.offer_cents || l.quantity > p.max_quantity) })

  const send = async () => {
    setErr(null); setBusy(true)
    try {
      const { data: q } = await api.post<Sent>('/public/buylist/quotes', { note: note || null,
        lines: list.map(({ card_id, finish, condition, language, quantity }) => ({ card_id, finish, condition, language, quantity })) })
      setSent(q); setList([]); setNote('')
    } catch (e) {
      setErr((e as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? 'No se pudo enviar; intenta de nuevo.')
    } finally { setBusy(false) }
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-10">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// vende tus cartas</p>
      <h1 className="text-3xl sm:text-4xl font-bold text-white mb-3">Te compramos tus cartas</h1>
      <ol className="grid sm:grid-cols-3 gap-3 mb-6 text-sm text-gray-300">
        <li className={panel}><b className="text-white">1. Arma tu lista.</b> Busca tus cartas, elige la condición y mira cuánto te pagamos en efectivo o en crédito de tienda{status ? ` (crédito = ${status.credit_bonus_pct} % del efectivo)` : ''}.</li>
        <li className={panel}><b className="text-white">2. Envíala.</b> Con tu cuenta te llega un correo con la cotización; vale {status?.quote_days ?? 3} días.</li>
        <li className={panel}><b className="text-white">3. Tráelas a la tienda.</b> Las revisamos en el mostrador y te pagamos ahí. Si una carta está en otra condición, su precio cambia. <Link to="/condiciones" className="text-s7-neon">¿Cómo calificamos?</Link></li>
      </ol>

      {status && !status.enabled ? <p className={`${panel} text-gray-300`}>Las compras en línea están en pausa. Puedes traer tus cartas a la tienda y te hacemos una oferta ahí.</p> : (
        <div className="grid lg:grid-cols-[1fr_340px] gap-6 items-start">
          <div className="min-w-0">
            <div className="flex flex-wrap gap-2 mb-4">
              <input value={q} onChange={e => setQ(e.target.value)} placeholder="Nombre de la carta, o set:número (ej. ogn:001)" className={`${field} flex-1 min-w-0 basis-64`} />
              <select value={game} onChange={e => setGame(e.target.value)} className={field}>
                <option value="">Todos los juegos</option>{data.games.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
              <select value={condition} onChange={e => setCondition(e.target.value)} className={field} title="Condición de tus cartas">
                {CONDITIONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
              <select value={language} onChange={e => setLanguage(e.target.value)} className={field} title="Idioma">
                {LANGS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </div>
            {!q && tiles && tiles.length > 0 && <p className="text-xs text-gray-400 mb-2">Primero lo que buscamos, luego las cartas más populares.</p>}
            {!tiles ? <p className="text-gray-400">Cargando…</p> : tiles.length === 0 ? <p className="text-gray-400">No encontramos cartas que compremos con esa búsqueda.</p> : (
              <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-3">
                {tiles.map(t => (
                  <div key={t.card_id} className="bg-s7-panel/80 border border-s7-line p-2 flex flex-col">
                    <Link to={cardPath(t.slug, t.card_id)} className="block">
                      {t.image ? <img src={t.image} alt={t.name} loading="lazy" className="w-full rounded" /> : <div className="aspect-[5/7] bg-s7-ink" />}
                    </Link>
                    <p className="text-white text-sm mt-2 leading-tight">{t.name}</p>
                    <p className="text-[11px] font-s7-mono uppercase text-gray-400 mb-1">{t.set_code} · {t.number}</p>
                    {t.options.map(o => (
                      <div key={o.finish} className="text-xs border-t border-s7-line pt-1 mt-1">
                        <div className="flex items-center gap-1 text-gray-300">
                          <span>{finishName(o.finish)}</span>
                          {o.full_market ? <span className="text-[10px] bg-s7-neon text-s7-ink font-bold px-1">BUSCAMOS · PRECIO COMPLETO</span>
                            : o.wanted_bonus_pct > 0 && <span className="text-[10px] bg-s7-neon text-s7-ink font-bold px-1">BUSCAMOS +{o.wanted_bonus_pct} %</span>}
                        </div>
                        {o.excluded_reason || !o.offer_cents ? <p className="text-gray-500">{o.excluded_reason ?? 'No la compramos ahora'}</p> : (
                          <div className="flex items-end gap-2">
                            <div className="leading-tight">
                              <span className="block text-white font-semibold">{formatMXN(o.offer_cents)}</span>
                              <span className="block text-s7-cyan text-[11px]">{o.full_market ? 'igual en crédito' : `${formatMXN(o.credit_offer_cents)} crédito`}</span>
                            </div>
                            <button onClick={() => add(t, o)} className="ml-auto whitespace-nowrap border border-s7-neon text-s7-neon hover:bg-s7-neon hover:text-s7-ink px-2 py-0.5" aria-label={`Agregar ${t.name} ${finishName(o.finish)}`}>+ Agregar</button>
                          </div>
                        )}
                        {o.flagged && <p className="text-[10px] text-amber-400">Precio final al revisar la carta</p>}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            )}
            {more && <button onClick={() => search(page + 1)} className="mt-4 text-s7-neon">Ver más</button>}
          </div>

          <aside className={`${panel} lg:sticky lg:top-24`}>
            <h2 className="text-xs uppercase tracking-widest text-gray-400 mb-3">Tu lista</h2>
            {sent && (
              <div className="mb-3 text-sm text-gray-200 border border-s7-neon p-3">
                <p className="text-white font-semibold">Cotización #{sent.id} enviada</p>
                <p>{formatMXN(sent.cash_total_cents)} en efectivo o {formatMXN(sent.credit_total_cents)} en crédito. Vale hasta el {WHEN.format(new Date(sent.valid_until + 'Z'))}.</p>
                <p className="text-gray-400 mt-1">Te mandamos un correo. Trae las cartas y di tu número. <Link to="/cuenta#ventas" className="text-s7-neon">Mis ventas</Link></p>
              </div>
            )}
            {list.length === 0 ? <p className="text-sm text-gray-400">Agrega cartas con «+ Agregar».</p> : (
              <ul className="divide-y divide-s7-line text-sm mb-3">
                {list.map(l => {
                  const p = prices[key(l)]
                  const k = key(l)
                  return (
                    <li key={k} className="py-2">
                      <div className="flex gap-2">
                        <span className="text-white flex-1 leading-tight">{l.name}<span className="block text-[11px] text-gray-400">{l.set_code?.toUpperCase()} {l.number} · {finishName(l.finish)} · {l.condition}{l.language !== 'en' ? ` · ${l.language}` : ''}</span></span>
                        <span className="text-white whitespace-nowrap">{p ? formatMXN(p.offer_cents * l.quantity) : '…'}</span>
                      </div>
                      <div className="flex items-center gap-2 mt-1 text-xs">
                        <button onClick={() => setQty(k, l.quantity - 1)} className="px-2 border border-s7-line" aria-label="Menos">−</button>
                        <span className="text-white">{l.quantity}</span>
                        <button onClick={() => setQty(k, l.quantity + 1)} disabled={!!p && l.quantity >= p.max_quantity} className="px-2 border border-s7-line disabled:opacity-40" aria-label="Más">+</button>
                        <button onClick={() => setQty(k, 0)} className="text-gray-500 hover:text-s7-pink ml-auto">Quitar</button>
                      </div>
                      {p && (p.excluded_reason || !p.offer_cents) && <p className="text-xs text-s7-pink">{p.excluded_reason ?? 'Ya no la compramos'}: quítala para enviar</p>}
                      {p && l.quantity > p.max_quantity && <p className="text-xs text-s7-pink">Compramos hasta {p.max_quantity}</p>}
                    </li>
                  )
                })}
              </ul>
            )}
            {list.length > 0 && (
              <>
                <p className="text-sm text-gray-300">{totals.units} {totals.units === 1 ? 'carta' : 'cartas'}</p>
                <p className="text-2xl font-bold text-white">{formatMXN(totals.cash)} <span className="text-sm font-normal text-gray-400">efectivo</span></p>
                <p className="text-lg text-s7-cyan mb-3">{formatMXN(totals.credit)} <span className="text-sm text-gray-400">en crédito de tienda</span></p>
                {account?.type === 'customer' ? (
                  <>
                    <textarea value={note} onChange={e => setNote(e.target.value)} maxLength={500} rows={2} placeholder="Nota para la tienda (opcional): cuándo vienes, etc." className={`${field} w-full mb-2`} />
                    <button onClick={send} disabled={busy || blocked.length > 0} className="s7-cut-sm w-full bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-5 py-2 disabled:opacity-50">
                      {busy ? 'Enviando…' : 'Enviar a la tienda'}</button>
                  </>
                ) : account ? <p className="text-sm text-gray-400">Entra con tu cuenta de cliente para enviar la lista.</p> : (
                  <Link to="/entrar?from=/vende" className="s7-cut-sm block text-center bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-5 py-2">Entra o crea tu cuenta para enviar</Link>
                )}
                {err && <p className="text-s7-pink text-sm mt-2">{err}</p>}
                <p className="text-[11px] text-gray-500 mt-3">Los precios son para cartas en la condición que elegiste y se confirman al revisarlas en la tienda. Tu lista se guarda en este navegador.</p>
              </>
            )}
          </aside>
        </div>
      )}
    </div>
  )
}
