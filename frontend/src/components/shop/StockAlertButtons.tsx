// E11 R6: «Avísame» on a sold-out card. Logged-out visitors are sent to log in and brought back.
import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api } from '../../services/api'
import { useSession } from '../../app/session'
import { useToast } from '../Toast'

export function StockAlertButtons({ cardId, finish }: { cardId: string; finish: string }) {
  const { account } = useSession()
  const location = useLocation()
  const toast = useToast()
  const [done, setDone] = useState<Record<string, boolean>>({})
  const back = `/entrar?from=${encodeURIComponent(location.pathname + location.search)}`
  const ask = async (anyPrinting: boolean) => {
    try {
      await api.post('/public/me/alerts', anyPrinting ? { card_id: cardId, any_printing: true } : { card_id: cardId, finish })
      setDone(d => ({ ...d, [anyPrinting ? 'any' : 'one']: true }))
      toast(anyPrinting ? 'Te avisamos por correo cuando llegue cualquier impresión.' : 'Te avisamos por correo cuando llegue esta versión.')
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      toast(typeof msg === 'string' ? msg : 'No pudimos guardar el aviso.')
    }
  }
  const btn = 's7-cut-sm border border-s7-neon text-s7-neon hover:bg-s7-neon hover:text-s7-ink px-4 py-2 text-sm font-semibold disabled:opacity-60 disabled:hover:bg-transparent disabled:hover:text-s7-neon'
  if (!account || account.type !== 'customer') {
    return (
      <div className="mt-4 text-sm text-gray-300">
        <Link to={back} className={btn}>Avísame cuando llegue</Link>
        <p className="mt-2 text-xs text-gray-500">Entra o crea tu cuenta y te mandamos un correo cuando la tengamos.</p>
      </div>
    )
  }
  return (
    <div className="mt-4 flex flex-wrap items-start gap-2">
      <button type="button" onClick={() => ask(false)} disabled={done.one} className={btn}>{done.one ? 'Te avisaremos ✓' : 'Avísame cuando llegue'}</button>
      <div className="flex flex-col gap-1">
        <button type="button" onClick={() => ask(true)} disabled={done.any} className={btn}>{done.any ? 'Te avisaremos ✓' : 'Avísame de cualquier impresión'}</button>
        <details className="text-xs text-gray-500 max-w-xs">
          <summary className="cursor-pointer select-none">¿Qué es?</summary>
          <p className="mt-1">Te avisamos cuando llegue esta carta en cualquier edición, menos las serializadas o las mucho más caras. Esas pídelas una por una desde su página.</p>
        </details>
      </div>
      <Link to="/cuenta#avisos" className="basis-full text-xs text-gray-500 hover:text-white">Ver mis avisos →</Link>
    </div>
  )
}
