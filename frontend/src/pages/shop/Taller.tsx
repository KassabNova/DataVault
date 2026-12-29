// /taller (E8 R7): 3D-printed inserts, organizers and parts; custom request form with photos;
// the customer's requests with quotes to accept or decline.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { api } from '../../services/api'
import { gameStyle, money, useShopData } from '../../components/shop/data'
import { SectionHeading } from '../../components/shop/ui'
import { CategoryIcon } from '../../components/shop/icons'
import { Mascot } from '../../components/Mascot'
import { useToast } from '../../components/Toast'
import { useSession } from '../../app/session'
import { useCart } from './ShopCart'

interface TallerItem { id: number; name: string; game_id: string | null; subtype: string | null; price: number; price_cents: number; image_url: string | null; description: string | null; made_to_order: boolean; lead_time_days: number | null; available: number }
interface TallerRequest { id: number; status: string; game: string | null; description: string; quantity: number; notes: string | null; photos: string[]; quote_cents: number | null; lead_time_days: number | null; staff_reply: string | null; order_id: number | null; sku: { id: number; name: string } | null; created_at: string | null }

const SUBTYPE: Record<string, string> = { inserto: 'Insertos', organizador: 'Organizadores', pieza: 'Piezas y repuestos' }
const TALLER_STATUS: Record<string, { label: string; cls: string }> = {
  new: { label: 'En revisión', cls: 'text-s7-cyan' }, quoted: { label: 'Cotizada: te toca', cls: 'text-s7-lime' },
  accepted: { label: 'Aceptada · en la impresora', cls: 'text-green-400' }, declined: { label: 'No aceptaste', cls: 'text-gray-400' },
  rejected: { label: 'No la podemos hacer', cls: 'text-s7-pink' }, cancelled: { label: 'Cancelada', cls: 'text-gray-400' },
}
const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line'
const btn = 's7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-5 py-2.5 transition-colors disabled:opacity-40'
const field = 'w-full bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-3 py-2 text-sm text-white mt-1'
const errorText = (e: unknown) => (axios.isAxiosError(e) && typeof e.response?.data?.detail === 'string' ? e.response.data.detail : 'No se pudo. Intenta de nuevo.')
const chip = (on: boolean) => `px-3 py-1.5 text-sm border transition-colors ${on ? 'bg-s7-violet border-s7-violet text-white' : 'border-s7-line text-gray-300 hover:border-s7-neon'}`

/** Phone photos are big and carry GPS data: re-encode as JPEG, longest side 1600 px. */
async function shrink(file: File): Promise<Blob> {
  const bmp = await createImageBitmap(file).catch(() => null)
  if (!bmp) return file
  const scale = Math.min(1, 1600 / Math.max(bmp.width, bmp.height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(bmp.width * scale); canvas.height = Math.round(bmp.height * scale)
  canvas.getContext('2d')!.drawImage(bmp, 0, 0, canvas.width, canvas.height)
  return new Promise(res => canvas.toBlob(b => res(b ?? file), 'image/jpeg', 0.85))
}

export default function Taller() {
  const { data } = useShopData()
  const { account } = useSession()
  const { addItem } = useCart()
  const toast = useToast()
  const [items, setItems] = useState<TallerItem[] | null>(null)
  const [game, setGame] = useState('')
  const [subtype, setSubtype] = useState('')
  const [forItem, setForItem] = useState<TallerItem | null>(null)
  const [mine, setMine] = useState<TallerRequest[]>([])
  const isCustomer = account?.type === 'customer'

  useEffect(() => { api.get('/public/taller/items').then(r => setItems(r.data.items)).catch(() => setItems([])) }, [])
  const loadMine = useCallback(() => { if (isCustomer) api.get('/public/taller/requests/mine').then(r => setMine(r.data)).catch(() => {}) }, [isCustomer])
  useEffect(() => { loadMine() }, [loadMine])

  const shown = useMemo(() => (items ?? []).filter(i => (!game || (game === 'mesa' ? !i.game_id : i.game_id === game)) && (!subtype || i.subtype === subtype)), [items, game, subtype])
  const games = data.games.filter(g => items?.some(i => i.game_id === g.id))
  const ask = (i: TallerItem) => { setForItem(i); document.getElementById('pedido')?.scrollIntoView({ behavior: 'smooth' }) }

  return (
    <div className="py-6 space-y-12">
      <section className={`${panel} p-6 sm:p-8 grid md:grid-cols-[1fr_auto] gap-6 items-center`}>
        <div>
          <SectionHeading kicker="impresión 3d" title="TALLER" />
          <p className="text-gray-300 max-w-2xl">Insertos para que tu juego de mesa se arme en un minuto, organizadores para tus cartas y dados, y piezas de repuesto. Diseñados e impresos en la tienda.</p>
          <ol className="grid sm:grid-cols-3 gap-3 mt-6 text-sm">
            {[['1', 'Elige o pide', 'Toma una pieza del catálogo o mándanos fotos de lo que necesitas.'],
              ['2', 'Te cotizamos', 'Te respondemos por correo con precio y días de entrega.'],
              ['3', 'Recoges y pagas', 'Aceptas en tu cuenta, la imprimimos y pagas al recogerla.']].map(([n, t, d]) => (
              <li key={n} className="border border-s7-line p-3"><span className="font-s7-mono text-s7-neon">0{n}</span> <span className="text-white font-semibold">{t}</span><p className="text-gray-400 mt-1">{d}</p></li>
            ))}
          </ol>
        </div>
        <Mascot pose="tablet" className="w-40 hidden md:block" />
      </section>

      <section>
        <div className="flex flex-wrap gap-2 mb-3">
          <button className={chip(!game)} onClick={() => setGame('')}>Todos</button>
          <button className={chip(game === 'mesa')} onClick={() => setGame('mesa')}>Juegos de mesa</button>
          {games.map(g => <button key={g.id} className={chip(game === g.id)} onClick={() => setGame(g.id)} style={game === g.id ? {} : { borderLeftColor: gameStyle(g.id).accent, borderLeftWidth: 3 }}>{g.name}</button>)}
        </div>
        <div className="flex flex-wrap gap-2 mb-6">
          <button className={chip(!subtype)} onClick={() => setSubtype('')}>Todo tipo</button>
          {Object.entries(SUBTYPE).map(([k, v]) => <button key={k} className={chip(subtype === k)} onClick={() => setSubtype(k)}>{v}</button>)}
        </div>
        {items === null ? <p className="text-gray-400">Cargando…</p> : shown.length === 0 ? (
          <div className={`${panel} p-8 flex items-center gap-6`}><Mascot pose="pack" className="w-24" />
            <p className="text-gray-300">{items.length ? 'Nada con estos filtros.' : 'Estamos subiendo el catálogo del Taller.'} ¿Buscas algo en especial? <a href="#pedido" className="text-s7-neon">Pídelo abajo →</a></p></div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
            {shown.map(i => (
              <article key={i.id} className={`${panel} flex flex-col`}>
                <div className="aspect-square bg-s7-night flex items-center justify-center p-3">
                  {i.image_url ? <img src={i.image_url} alt={i.name} loading="lazy" className="max-h-full object-contain" /> : <CategoryIcon id="printed_3d" className="w-16 h-16 text-s7-neon" />}
                </div>
                <div className="p-3 flex flex-col flex-1 gap-1">
                  <p className="font-s7-mono text-[10px] uppercase tracking-wider text-gray-400">{SUBTYPE[i.subtype ?? ''] ?? 'Taller'}{i.game_id && <span style={{ color: gameStyle(i.game_id).accent }}> · {gameStyle(i.game_id).short}</span>}</p>
                  <Link to={`/producto/${i.id}`} className="text-sm text-white hover:text-s7-neon line-clamp-2">{i.name}</Link>
                  <p className="text-lg font-bold text-white mt-auto pt-2">{money(i.price)}</p>
                  {i.made_to_order
                    ? <p className="text-xs text-s7-lime">Sobre pedido{i.lead_time_days ? ` · unos ${i.lead_time_days} días` : ''}</p>
                    : <p className="text-xs text-gray-400">{i.available} disponible{i.available > 1 ? 's' : ''}</p>}
                  {i.made_to_order
                    ? <button onClick={() => ask(i)} className={`${btn} mt-2 text-xs`}>Pedir</button>
                    : <button onClick={() => { addItem({ id: i.id, type: 'product', name: i.name, image_url: i.image_url, price: i.price, max_qty: i.available, condition: undefined }); toast('Agregado al carrito') }} className={`${btn} mt-2 text-xs`}>Agregar</button>}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section id="pedido" className="scroll-mt-32 grid lg:grid-cols-2 gap-8">
        <div>
          <SectionHeading kicker="a la medida" title="PIDE TU PIEZA" />
          {isCustomer ? <RequestForm item={forItem} clearItem={() => setForItem(null)} onSent={loadMine} />
            : account ? <p className="text-gray-400">Las solicitudes son con cuenta de cliente.</p> : (
              <div className={`${panel} p-5`}>
                <p className="text-gray-300">Entra o crea tu cuenta para mandarnos tu solicitud con fotos. Te respondemos por correo.</p>
                <Link to="/entrar?from=%2Ftaller%23pedido" className={`${btn} inline-block mt-4`}>Entrar para pedir</Link>
              </div>
            )}
        </div>
        {isCustomer && <div id="mis-solicitudes" className="scroll-mt-32"><SectionHeading kicker="tu cuenta" title="MIS SOLICITUDES" /><MyRequests rows={mine} reload={loadMine} /></div>}
      </section>
    </div>
  )
}

function RequestForm({ item, clearItem, onSent }: { item: TallerItem | null; clearItem: () => void; onSent: () => void }) {
  const toast = useToast()
  const [f, setF] = useState({ game: '', description: '', quantity: '1', notes: '' })
  const [photos, setPhotos] = useState<{ blob: Blob; url: string }[]>([])
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (item) setF(x => ({ ...x, description: x.description || `Quiero: ${item.name}` })) }, [item]) // eslint-disable-line react-hooks/set-state-in-effect
  const add = async (files: FileList | null) => {
    const list = Array.from(files ?? []).slice(0, 4 - photos.length)
    const out = await Promise.all(list.map(async file => { const blob = await shrink(file); return { blob, url: URL.createObjectURL(blob) } }))
    setPhotos(p => [...p, ...out])
  }
  const send = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    const body = new FormData()
    body.append('description', f.description); body.append('quantity', f.quantity || '1')
    if (f.game) body.append('game', f.game)
    if (f.notes) body.append('notes', f.notes)
    if (item) body.append('sku_id', String(item.id))
    photos.forEach((p, i) => body.append('photos', p.blob, `foto-${i + 1}.jpg`))
    try {
      const { data } = await api.post('/public/taller/requests', body)
      toast(`Listo: solicitud #${data.id}. Te respondemos por correo.`)
      photos.forEach(p => URL.revokeObjectURL(p.url))
      setF({ game: '', description: '', quantity: '1', notes: '' }); setPhotos([]); clearItem(); onSent()
    } catch (err) { toast(errorText(err), 'error') } finally { setBusy(false) }
  }
  return (
    <form onSubmit={send} className={`${panel} p-5 space-y-3`}>
      {item && <p className="text-sm text-s7-lime">Sobre: {item.name} <button type="button" onClick={clearItem} className="text-gray-400 ml-2">quitar</button></p>}
      <label className="block text-xs text-gray-400">¿Para qué juego?<input value={f.game} onChange={e => setF({ ...f, game: e.target.value })} placeholder="Wingspan, Terraforming Mars, Riftbound…" className={field} maxLength={120} /></label>
      <label className="block text-xs text-gray-400">¿Qué necesitas?<textarea required minLength={5} maxLength={2000} rows={4} value={f.description} onChange={e => setF({ ...f, description: e.target.value })}
        placeholder="Un inserto que guarde las expansiones, con espacio para cartas con funda…" className={field} /></label>
      <div className="grid grid-cols-[6rem_1fr] gap-3">
        <label className="block text-xs text-gray-400">Cantidad<input type="number" min={1} max={50} value={f.quantity} onChange={e => setF({ ...f, quantity: e.target.value })} className={field} /></label>
        <label className="block text-xs text-gray-400">Notas (color, medidas…)<input value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })} className={field} maxLength={1000} /></label>
      </div>
      <div>
        <p className="text-xs text-gray-400 mb-1">Fotos de la caja o de la pieza (hasta 4)</p>
        <div className="flex flex-wrap gap-2">
          {photos.map((p, i) => (
            <div key={p.url} className="relative w-20 h-20 border border-s7-line">
              <img src={p.url} alt="" className="w-full h-full object-cover" />
              <button type="button" onClick={() => { URL.revokeObjectURL(p.url); setPhotos(x => x.filter((_, j) => j !== i)) }} className="absolute -top-2 -right-2 w-5 h-5 bg-s7-pink text-s7-ink text-xs rounded-full" aria-label="Quitar foto">✕</button>
            </div>
          ))}
          {photos.length < 4 && <label className="w-20 h-20 border border-dashed border-s7-line hover:border-s7-neon flex items-center justify-center text-2xl text-gray-400 cursor-pointer">+
            <input type="file" accept="image/jpeg,image/png,image/webp" multiple capture="environment" className="hidden" onChange={e => { add(e.target.files); e.target.value = '' }} /></label>}
        </div>
      </div>
      <button disabled={busy || f.description.trim().length < 5} className={btn}>{busy ? 'Enviando…' : 'Mandar solicitud'}</button>
      <p className="text-xs text-gray-500">No pagas nada hasta que aceptes la cotización. Las fotos solo las ve el equipo de la tienda.</p>
    </form>
  )
}

function MyRequests({ rows, reload }: { rows: TallerRequest[]; reload: () => void }) {
  const toast = useToast()
  const decide = async (r: TallerRequest, accept: boolean) => {
    if (!accept && !confirm(r.status === 'quoted' ? '¿Rechazar la cotización?' : '¿Cancelar la solicitud?')) return
    try { await api.post(`/public/taller/requests/${r.id}/decision`, { accept }); toast(accept ? '¡Aceptada! Te avisamos cuando esté lista.' : 'Listo'); reload() } catch (err) { toast(errorText(err), 'error') }
  }
  if (rows.length === 0) return <p className="text-gray-400 text-sm">Aún no nos has pedido nada.</p>
  return (
    <ul className="space-y-3">
      {rows.map(r => (
        <li key={r.id} className={`${panel} p-4 text-sm`}>
          <div className="flex items-baseline gap-2"><span className="font-s7-mono text-gray-400">#{r.id}</span><span className={`font-semibold ${TALLER_STATUS[r.status]?.cls}`}>{TALLER_STATUS[r.status]?.label ?? r.status}</span></div>
          <p className="text-white mt-1 line-clamp-3">{r.description}</p>
          {r.photos.length > 0 && <div className="flex gap-2 mt-2">{r.photos.map(p => <img key={p} src={`/api/v1/public/taller/requests/${r.id}/photos/${p}`} alt="" className="w-14 h-14 object-cover border border-s7-line" />)}</div>}
          {r.quote_cents !== null && <p className="mt-2 text-gray-300">Cotización: <b className="text-white">{money(r.quote_cents / 100)}</b>{r.quantity > 1 ? ` c/u × ${r.quantity}` : ''} · unos {r.lead_time_days} días</p>}
          {r.staff_reply && <p className="mt-1 text-gray-400 italic">“{r.staff_reply}”</p>}
          <div className="flex gap-3 mt-3">
            {r.status === 'quoted' && <button onClick={() => decide(r, true)} className={`${btn} text-xs`}>Aceptar</button>}
            {(r.status === 'quoted' || r.status === 'new') && <button onClick={() => decide(r, false)} className="text-xs text-gray-400 hover:text-white">{r.status === 'quoted' ? 'Rechazar' : 'Cancelar'}</button>}
            {r.order_id && <Link to={`/mis-pedidos/${r.order_id}`} className="text-xs text-s7-neon">Ver mi pedido #{r.order_id} →</Link>}
          </div>
        </li>
      ))}
    </ul>
  )
}
