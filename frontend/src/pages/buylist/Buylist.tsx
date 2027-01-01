// Buylist / trade-in (E6 tasks 3–4, R2): price a pile of cards, agree a total,
// pay cash (from the open drawer) or transfer, and receive the cards into stock.
// The draft is saved on the server as staff work, so a reload keeps the pile.
import { useCallback, useEffect, useRef, useState } from 'react'
import { FINISHES, finishName } from '../../services/finish'
import { api } from '../../services/api'
import { formatMXN, parseMXN } from '../../services/money'
import { useGames } from '../../services/games'
import { useToast } from '../../components/Toast'
import { useConfirm } from '../../components/ConfirmDialog'
import { Modal, type ShiftReport } from '../pos/ShiftBar'
import { errorText, methodLabel, printReceipt, utc, type PaperSize } from '../pos/util'
import ExclusionsPanel from '../../components/ExclusionsPanel'
import { CONDITION_SHORT } from '../../services/conditions'
import OnlineQuotes from '../../components/buylist/OnlineQuotes'
import { TrendBadge } from '../../components/TrendBadge'
import { useTrends } from '../../services/trends'
import WantedPanel from '../../components/buylist/WantedPanel'
import { CustomerPicker } from '../../components/CustomerPicker'
import { TradeReceipt, type Trade, type TradeReceiptData } from './TradeReceipt'
import { Mascot, MascotEmpty } from '../../components/Mascot'

interface Hit { id: string; name: string; game_id: string; set_id: string; collector_number: string; rarity: string | null; image_url: string | null
  prices: { finish: string; mxn_cents: number }[] }
interface Draft { card_id: string; quantity: number; condition: string; language: string; finish: string; offer_cents: number | null }

const DRAFT_KEY = 's7_trade_draft'
const PAPER_KEY = 's7_receipt_paper'
const CONDITIONS = ['NM', 'LP', 'MP', 'HP', 'DMG']
const LANGS = ['en', 'es', 'ja', 'fr', 'de', 'it', 'pt', 'zh']
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm disabled:opacity-50'

const toDrafts = (t: Trade): Draft[] => t.lines.map(l => ({ card_id: l.card_id, quantity: l.quantity, condition: l.condition,
  language: l.language, finish: l.finish, offer_cents: l.edited ? l.offer_cents : null }))

export default function Buylist() {
  const toast = useToast()
  const confirm = useConfirm()
  const games = useGames()
  const [trade, setTrade] = useState<Trade | null>(null)
  const [q, setQ] = useState('')
  const [game, setGame] = useState('')
  const [hits, setHits] = useState<Hit[]>([])
  const [shift, setShift] = useState<ShiftReport | null>(null)
  const [paying, setPaying] = useState(false)
  const [receipt, setReceipt] = useState<TradeReceiptData | null>(null)
  const [history, setHistory] = useState(false)
  const [notBuying, setNotBuying] = useState(false)
  const [quotes, setQuotes] = useState(false)
  const [wanted, setWanted] = useState(false)
  const searchRef = useRef<HTMLInputElement>(null)
  const saving = useRef(Promise.resolve())
  const tradeId = useRef<number | null>(null)  // the chained saves need the id the previous save created
  useEffect(() => { tradeId.current = trade?.id ?? null }, [trade])

  // Resume the draft left in this browser, or start a new one on the first card.
  useEffect(() => {
    const id = localStorage.getItem(DRAFT_KEY)
    if (id) api.get<Trade>(`/trade-ins/${id}`).then(r => { if (r.data.status === 'draft') setTrade(r.data); else localStorage.removeItem(DRAFT_KEY) })
      .catch(() => localStorage.removeItem(DRAFT_KEY))
    api.get('/shifts/current').then(r => setShift(r.data.shift)).catch(() => {})
  }, [])

  useEffect(() => {
    const t = setTimeout(() => {
      if (q.trim().length < 2) { setHits([]); return }
      api.get<Hit[]>('/cards/search', { params: { q: q.trim(), game: game || undefined, per_page: 12 } }).then(r => setHits(r.data)).catch(() => setHits([]))
    }, 250)
    return () => clearTimeout(t)
  }, [q, game])

  /** Save lines/header and take the server's re-quoted trade. Calls are chained so they land in order. */
  const save = useCallback((body: { lines?: Draft[]; seller_name?: string; notes?: string; customer_id?: number | null }) => {
    saving.current = saving.current.then(async () => {
      try {
        const { data } = tradeId.current
          ? await api.put<Trade>(`/trade-ins/${tradeId.current}`, body)
          : await api.post<Trade>('/trade-ins', body)
        tradeId.current = data.id
        localStorage.setItem(DRAFT_KEY, String(data.id))
        setTrade(data)
      } catch (e) { toast(errorText(e), 'error') }
    })
    return saving.current
  }, [toast])

  const lines = trade ? toDrafts(trade) : []
  const trends = useTrends(trade?.lines.map(l => l.card_id) ?? [])
  const setLines = (next: Draft[]) => save({ lines: next })
  const patch = (i: number, p: Partial<Draft>) => {
    const requote = 'condition' in p || 'finish' in p || 'language' in p
    setLines(lines.map((l, j) => (j === i ? { ...l, ...p, ...(requote && !('offer_cents' in p) ? { offer_cents: null } : {}) } : l)))
  }
  const add = (h: Hit) => {
    const finish = h.prices.some(p => p.finish === 'normal') || !h.prices.length ? 'normal' : h.prices[0].finish
    const same = lines.findIndex(l => l.card_id === h.id && l.condition === 'NM' && l.finish === finish && l.language === 'en' && l.offer_cents === null)
    setLines(same >= 0 ? lines.map((l, j) => (j === same ? { ...l, quantity: l.quantity + 1 } : l))
      : [...lines, { card_id: h.id, quantity: 1, condition: 'NM', language: 'en', finish, offer_cents: null }])
    setQ(''); setHits([]); searchRef.current?.focus()
  }

  const reset = () => { localStorage.removeItem(DRAFT_KEY); tradeId.current = null; setTrade(null); setPaying(false); searchRef.current?.focus() }
  const discard = async () => {
    if (!trade) return
    if (!await confirm({ title: `Cancelar compra #${trade.id}`, message: 'Se descarta esta compra. No entra nada al inventario.', danger: true, confirmText: 'Cancelar compra' })) return
    try { await api.post(`/trade-ins/${trade.id}/cancel`); reset(); toast('Compra cancelada') } catch (e) { toast(errorText(e), 'error') }
  }
  const openReceipt = async (id: number) => setReceipt((await api.get<TradeReceiptData>(`/trade-ins/${id}/receipt`)).data)

  const excluded = trade?.lines.filter(l => l.excluded_reason).length ?? 0
  return (
    <div className="p-4 lg:p-6">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Compras{trade && <span className="text-gray-500 font-normal text-lg"> · #{trade.id}{trade.quote_id ? ` · cotización en línea #${trade.quote_id}` : ''}</span>}</h1>
        <button onClick={() => setQuotes(true)} className="text-sm text-indigo-400 hover:underline">Cotizaciones en línea</button>
        <button onClick={() => setWanted(true)} className="text-sm text-indigo-400 hover:underline">Buscamos</button>
        <a href="/condiciones" target="_blank" rel="noreferrer" className="text-sm text-indigo-400 hover:underline">Guía de condiciones</a>
        <button onClick={() => setNotBuying(true)} className="text-sm text-indigo-400 hover:underline">No compramos</button>
        <button onClick={() => setHistory(true)} className="text-sm text-indigo-400 hover:underline">Compras anteriores</button>
        {trade && <button onClick={discard} className="text-sm text-red-400 hover:underline">Cancelar compra</button>}
      </div>
      <div className="grid xl:grid-cols-[1fr_340px] gap-4 items-start">
        <div className="min-w-0">
          <div className="flex flex-wrap gap-2 mb-2">
            <input ref={searchRef} autoFocus value={q} onChange={e => setQ(e.target.value)}
                   onKeyDown={e => { if (e.key === 'Enter' && hits[0]) add(hits[0]); if (e.key === 'Escape') setQ('') }}
                   placeholder="Busca la carta (nombre o número, ej. 168/298) y Enter para agregar" className={`${field} flex-1 min-w-0 basis-60 py-2`} />
            <select value={game} onChange={e => setGame(e.target.value)} className={field}>
              <option value="">Todos los juegos</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}
            </select>
          </div>
          {hits.length > 0 && (
            <div className="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-6 gap-2 mb-4">
              {hits.map(h => (
                <button key={h.id} onClick={() => add(h)} className="border dark:border-gray-700 rounded p-1.5 text-left hover:border-indigo-500">
                  {h.image_url && <img src={h.image_url} alt="" loading="lazy" className="w-full rounded mb-1" />}
                  <div className="text-[11px] font-medium leading-tight line-clamp-2">{h.name}</div>
                  <div className="text-[10px] text-gray-500">{h.set_id.split(':')[1]?.toUpperCase()} {h.collector_number}</div>
                </button>
              ))}
            </div>
          )}

          <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-gray-500 uppercase">
                <th className="p-2">Carta</th><th className="p-2">Cond.</th><th className="p-2">Acabado</th><th className="p-2">Idioma</th>
                <th className="p-2 text-right">Cant.</th><th className="p-2 text-right">Mercado</th><th className="p-2 text-right">Oferta c/u</th>
                <th className="p-2 text-right">Importe</th><th className="p-2"></th>
              </tr></thead>
              <tbody>
                {trade?.lines.map((l, i) => (
                  <tr key={i} className={`border-t dark:border-gray-700 ${l.excluded_reason ? 'opacity-60' : ''}`}>
                    <td className="p-2">
                      <div className="flex items-center gap-2">
                        {l.image_url && <img src={l.image_url} alt="" className="w-8 rounded" />}
                        <div>
                          <div className="font-medium">{l.name}{l.flagged && <span title="Revisar autenticidad y condición" className="ml-1 text-amber-400">⚑</span>}</div>
                          <div className="text-xs text-gray-500">{l.set_id?.split(':')[1]?.toUpperCase()} {l.collector_number}{l.rarity && ` · ${l.rarity}`}</div>
                          {l.excluded_reason && <div className="text-xs text-red-400">No compramos: {l.excluded_reason}</div>}
                        </div>
                      </div>
                    </td>
                    <td className="p-2"><select value={l.condition} onChange={e => patch(i, { condition: e.target.value })} className={field} title={CONDITION_SHORT[l.condition]}>{CONDITIONS.map(c => <option key={c} title={CONDITION_SHORT[c]}>{c}</option>)}</select></td>
                    <td className="p-2"><select value={l.finish} onChange={e => patch(i, { finish: e.target.value })} className={field}>
                      {FINISHES.map(f => <option key={f} value={f}>{finishName(f)}</option>)}</select></td>
                    <td className="p-2"><select value={l.language} onChange={e => patch(i, { language: e.target.value })} className={field}>{LANGS.map(x => <option key={x} value={x}>{x.toUpperCase()}</option>)}</select></td>
                    <td className="p-2 text-right"><QtyInput key={`q${i}-${l.quantity}`} value={l.quantity} onChange={n => patch(i, { quantity: n })} /></td>
                    <td className="p-2 text-right text-gray-500">{l.market_cents ? formatMXN(l.market_cents) : <span title="Sin precio de mercado para este acabado">—</span>}<TrendBadge trends={trends} cardId={l.card_id} finish={l.finish} /></td>
                    <td className="p-2 text-right">
                      <MoneyInput key={`o${i}-${l.offer_cents}`} value={l.offer_cents} onChange={c => patch(i, { offer_cents: c })} />
                      {l.edited && <button onClick={() => patch(i, { offer_cents: null })} className="block ml-auto text-[10px] text-gray-500 hover:underline" title={`Sugerida ${formatMXN(l.suggested_cents)}`}>sugerida {formatMXN(l.suggested_cents)}</button>}
                    </td>
                    <td className="p-2 text-right font-semibold">{formatMXN(l.offer_cents * l.quantity)}</td>
                    <td className="p-2"><button onClick={() => setLines(lines.filter((_, j) => j !== i))} className="text-gray-400 hover:text-red-400" aria-label="Quitar">✕</button></td>
                  </tr>
                ))}
                {!trade?.lines.length && <tr><td colSpan={9}><MascotEmpty pose="wink" title="¿Qué cartas traen hoy?" hint="Busca cada carta y presiona Enter. La compra se guarda sola mientras trabajas." /></td></tr>}
              </tbody>
            </table>
          </div>
          {excluded > 0 && <p className="text-xs text-red-400 mt-2">{excluded} carta(s) que no compramos van en $0; quítalas o ajusta la oferta.</p>}
        </div>

        <aside className="bg-white dark:bg-gray-800 rounded p-4 space-y-3 xl:sticky xl:top-4">
          <div>
            <p className="text-xs text-gray-500 mb-1">Cliente (para pagar con crédito de tienda)</p>
            <CustomerPicker value={trade?.customer ?? null} onChange={c => save({ customer_id: c?.id ?? null })} />
          </div>
          <SellerFields key={`${trade?.id ?? 'new'}-${trade?.seller_name ?? ''}`} trade={trade} onSave={save} />
          <div className="border-t dark:border-gray-700 pt-3 text-sm space-y-1">
            <div className="flex justify-between"><span>Cartas</span><span>{trade?.units ?? 0}</span></div>
            <div className="flex justify-between text-lg font-bold"><span>Efectivo</span><span>{formatMXN(trade?.cash_offer_cents ?? 0)}</span></div>
            <div className="flex justify-between text-lg font-bold text-green-400"><span>En crédito de tienda</span><span>{formatMXN(trade?.credit_offer_cents ?? 0)}</span></div>
            {!trade?.customer && <p className="text-[11px] text-gray-500">Para pagar con crédito, elige o crea al cliente arriba.</p>}
          </div>
          <button disabled={!trade?.lines.length || !trade.cash_offer_cents} onClick={() => setPaying(true)} className={`${btn} w-full py-3`}>Pagar y recibir cartas</button>
        </aside>
      </div>

      {paying && trade && <PayDialog trade={trade} shiftOpen={Boolean(shift)} onClose={() => setPaying(false)}
        onDone={async t => { reset(); api.get('/shifts/current').then(r => setShift(r.data.shift)).catch(() => {}); await openReceipt(t.id) }} />}
      {receipt && <ReceiptDialog data={receipt} onClose={() => setReceipt(null)} />}
      {notBuying && <Modal title="No compramos" onClose={() => { setNotBuying(false); if (trade) save({ lines })}} wide><ExclusionsPanel /></Modal>}
      {quotes && <Modal title="Cotizaciones en línea" onClose={() => setQuotes(false)} wide><OnlineQuotes onOpen={async id => {
        setQuotes(false)
        try { const { data } = await api.get<Trade>(`/trade-ins/${id}`); localStorage.setItem(DRAFT_KEY, String(id)); setTrade(data) } catch (e) { toast(errorText(e), 'error') }
      }} /></Modal>}
      {wanted && <Modal title="Buscamos" onClose={() => setWanted(false)} wide><WantedPanel /></Modal>}
      {history && <HistoryDialog onClose={() => setHistory(false)} onOpen={id => { setHistory(false); openReceipt(id) }} />}
    </div>
  )
}

function SellerFields({ trade, onSave }: { trade: Trade | null; onSave: (b: { seller_name?: string; notes?: string; customer_id?: number | null }) => void }) {
  const [name, setName] = useState(trade?.seller_name ?? '')
  const [notes, setNotes] = useState(trade?.notes ?? '')
  return (
    <>
      <label className="block text-xs text-gray-500">Vendedor (nombre y teléfono)
        <input value={name} onChange={e => setName(e.target.value)} onBlur={() => name !== (trade?.seller_name ?? '') && onSave({ seller_name: name })} className={`${field} w-full mt-1`} />
      </label>
      <label className="block text-xs text-gray-500">Notas
        <input value={notes} onChange={e => setNotes(e.target.value)} onBlur={() => notes !== (trade?.notes ?? '') && onSave({ notes })} className={`${field} w-full mt-1`} />
      </label>
    </>
  )
}

function QtyInput({ value, onChange }: { value: number; onChange: (n: number) => void }) {
  const [v, setV] = useState(String(value))
  const commit = () => { const n = parseInt(v, 10); if (n >= 1 && n !== value) onChange(n); else setV(String(value)) }
  return <input value={v} onChange={e => setV(e.target.value)} onBlur={commit} onKeyDown={e => e.key === 'Enter' && commit()} inputMode="numeric" className={`${field} w-14 text-right`} />
}

function MoneyInput({ value, onChange }: { value: number; onChange: (c: number) => void }) {
  const [v, setV] = useState(String(value / 100))
  const commit = () => { const c = parseMXN(v); if (c !== null && c >= 0 && c !== value) onChange(c); else setV(String(value / 100)) }
  return <input value={v} onChange={e => setV(e.target.value)} onBlur={commit} onKeyDown={e => e.key === 'Enter' && commit()} inputMode="decimal" className={`${field} w-24 text-right`} />
}

function PayDialog({ trade, shiftOpen, onClose, onDone }: { trade: Trade; shiftOpen: boolean; onClose: () => void; onDone: (t: Trade) => void }) {
  const toast = useToast()
  const [method, setMethod] = useState<'cash' | 'transfer' | 'credit'>(trade.customer ? 'credit' : shiftOpen ? 'cash' : 'transfer')
  const offer = (m: string) => (m === 'credit' ? trade.credit_offer_cents : trade.cash_offer_cents)
  const [total, setTotal] = useState(String(offer(method) / 100))
  const [reference, setReference] = useState('')
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const cents = parseMXN(total)
  const pay = async () => {
    setBusy(true)
    try {
      const { data } = await api.post<Trade>(`/trade-ins/${trade.id}/accept`, { payout_method: method, total_cents: cents, reference: reference || null, flags_checked: checked })
      toast(`Compra #${data.id}: ${data.units} cartas al inventario`); onDone(data)
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  return (
    <Modal title={`Pagar compra #${trade.id}`} onClose={onClose}>
      <div className="grid grid-cols-3 gap-2 mb-3">
        {(['credit', 'cash', 'transfer'] as const).map(m => (
          <button key={m} disabled={(m === 'cash' && !shiftOpen) || (m === 'credit' && !trade.customer)} onClick={() => { setMethod(m); setTotal(String(offer(m) / 100)) }}
                  className={`py-2 rounded border dark:border-gray-700 text-sm disabled:opacity-40 ${method === m ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>{m === 'credit' ? 'Crédito tienda' : methodLabel(m)}</button>
        ))}
      </div>
      {!shiftOpen && <p className="text-xs text-gray-500 mb-2">Para pagar en efectivo abre la caja en Caja; el pago sale del efectivo del turno.</p>}
      {method === 'credit' && trade.customer && <p className="text-xs text-green-400 mb-2">Se abona a {trade.customer.name}; lo usa como dinero en caja. No sale efectivo.</p>}
      <label className="block text-xs text-gray-500 mb-2">Total a pagar (oferta {formatMXN(offer(method))})
        <input value={total} onChange={e => setTotal(e.target.value)} inputMode="decimal" className={`${field} w-full mt-1 text-lg`} />
      </label>
      {cents !== null && cents !== offer(method) && <p className="text-xs text-amber-400 mb-2">El costo de cada carta se ajusta a este total.</p>}
      {method === 'transfer' && <input value={reference} onChange={e => setReference(e.target.value)} placeholder="Referencia o clave de rastreo" className={`${field} w-full mb-2`} />}
      {trade.flagged_count > 0 && (
        <label className="flex items-start gap-2 text-sm mb-3 bg-amber-500/10 border border-amber-500/30 rounded p-2">
          <input type="checkbox" checked={checked} onChange={e => setChecked(e.target.checked)} className="mt-1" />
          <span>Revisé en persona autenticidad y condición de las {trade.flagged_count} carta(s) marcadas con ⚑.</span>
        </label>
      )}
      <button disabled={busy || cents === null || cents <= 0 || (trade.flagged_count > 0 && !checked)} onClick={pay} className={`${btn} w-full py-3`}>
        {method === 'credit' ? `Abonar ${cents !== null ? formatMXN(cents) : ''} de crédito` : `Pagar ${cents !== null ? formatMXN(cents) : ''} en ${methodLabel(method).toLowerCase()}`}
      </button>
    </Modal>
  )
}

function ReceiptDialog({ data, onClose }: { data: TradeReceiptData; onClose: () => void }) {
  const [paper, setPaper] = useState<PaperSize>(() => (localStorage.getItem(PAPER_KEY) as PaperSize) || '80mm')
  return (
    <Modal title={`Compra #${data.trade.id}`} onClose={onClose}>
      <div className="flex items-center gap-3 mb-3">
        <Mascot pose="thumbsup" className="w-20" />
        <p className="text-sm">Listo: {data.trade.units} cartas al inventario y {formatMXN(data.trade.total_payout_cents)} {data.trade.payout_method === 'credit' ? `de crédito para ${data.trade.customer?.name ?? 'el cliente'}` : 'pagados'}. Imprime el comprobante para que lo firme el vendedor.</p>
      </div>
      <div className="border rounded max-h-80 overflow-y-auto bg-white"><TradeReceipt data={data} paper={paper} /></div>
      <div className="flex items-center gap-2 mt-4">
        <select value={paper} onChange={e => { setPaper(e.target.value as PaperSize); localStorage.setItem(PAPER_KEY, e.target.value) }} className={field}>
          <option value="80mm">Térmica 80 mm</option><option value="letter">Carta</option>
        </select>
        <button onClick={() => printReceipt(paper)} className={`${btn} flex-1`}>Imprimir</button>
        <button onClick={onClose} className="flex-1 border dark:border-gray-700 rounded py-2 text-sm">Nueva compra</button>
      </div>
      <div id="s7-print" aria-hidden><TradeReceipt data={data} paper={paper} /></div>
    </Modal>
  )
}

const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })
const STATUS: Record<string, string> = { draft: 'Borrador', accepted: 'Pagada', cancelled: 'Cancelada' }

function HistoryDialog({ onClose, onOpen }: { onClose: () => void; onOpen: (id: number) => void }) {
  const [rows, setRows] = useState<Trade[] | null>(null)
  useEffect(() => { api.get('/trade-ins', { params: { per_page: 50 } }).then(r => setRows(r.data.items)).catch(() => setRows([])) }, [])
  return (
    <Modal title="Compras anteriores" onClose={onClose} wide>
      {!rows ? <p className="text-sm text-gray-500">Cargando…</p> : (
        <table className="w-full text-sm">
          <thead><tr className="text-xs text-gray-500 text-left"><th className="py-1">#</th><th>Fecha</th><th>Vendedor</th><th className="text-right">Cartas</th><th className="text-right">Pagado</th><th>Estado</th></tr></thead>
          <tbody>
            {rows.map(t => (
              <tr key={t.id} onClick={() => t.status === 'accepted' && onOpen(t.id)} className={`border-t dark:border-gray-700 ${t.status === 'accepted' ? 'cursor-pointer hover:bg-gray-50' : 'text-gray-500'}`}>
                <td className="py-2">{t.id}</td><td>{WHEN.format(utc(t.accepted_at ?? t.created_at ?? ''))}</td><td>{t.seller_name ?? '—'}</td>
                <td className="text-right">{t.units}</td>
                <td className="text-right">{t.status === 'accepted' ? `${formatMXN(t.total_payout_cents)} ${t.payout_method === 'credit' ? 'crédito' : methodLabel(t.payout_method).toLowerCase()}` : '—'}</td>
                <td>{STATUS[t.status] ?? t.status}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={6} className="py-4 text-center text-gray-500">Sin compras.</td></tr>}
          </tbody>
        </table>
      )}
    </Modal>
  )
}
