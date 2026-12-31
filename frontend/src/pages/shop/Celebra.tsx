// E9 task 9 (R7.1–R7.2): «Celebra en Sector Seven» on /eventos: spaces, what's included, prices, rules,
// and the request form (logged-in customers; guests are sent to log in and back).
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useSession } from '../../app/session'
import { api } from '../../services/api'
import { SectionHeading } from '../../components/shop/ui'
import { Mascot } from '../../components/Mascot'

interface Info { spaces: { id: number; name: string; capacity: number; description: string | null; photo_url: string | null }[]; included: string[]; prices: string; rules: string[] }
const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line'
const input = 'w-full bg-s7-night border border-s7-line px-3 py-2 text-white mt-1'

export function Celebra() {
  const { account } = useSession()
  const [info, setInfo] = useState<Info | null>(null)
  const [f, setF] = useState({ date: '', start_time: '16:00', hours: '3', people: '8', space_id: '', occasion: '', contact_phone: '', notes: '' })
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [min] = useState(() => new Date(Date.now() + 86400000).toISOString().slice(0, 10))
  useEffect(() => { api.get<Info>('/public/events/private/info').then(r => setInfo(r.data)).catch(() => {}) }, [])
  const isCustomer = account?.type === 'customer'
  const send = async () => {
    setBusy(true); setMsg(null)
    try {
      await api.post('/public/events/private', { ...f, hours: Number(f.hours), people: Number(f.people), space_id: f.space_id ? Number(f.space_id) : null,
        occasion: f.occasion || null, contact_phone: f.contact_phone || null, notes: f.notes || null })
      setMsg({ ok: true, text: 'Recibimos tu solicitud. Te respondemos por correo; puedes ver el estado en Mi cuenta.' })
    } catch (e) { setMsg({ ok: false, text: (e as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? 'No se pudo enviar' }) }
    setBusy(false)
  }
  return (
    <section id="celebra" className={`${panel} mt-12 p-6 scroll-mt-32`}>
      <div className="grid md:grid-cols-[1fr_auto] gap-6">
        <div>
          <SectionHeading kicker="privado" title="CELEBRA AQUI" />
          <p className="text-gray-300 mb-3">Cumpleaños, grupos de amigos, equipos o empresas: reserva una zona de juego o la zona completa.</p>
          <div className="grid sm:grid-cols-3 gap-3 mb-4">{info?.spaces.map(s => (
            <div key={s.id} className="border border-s7-line p-3">
              {s.photo_url && <img src={s.photo_url} alt="" className="w-full aspect-video object-cover mb-2" />}
              <p className="text-white font-semibold">{s.name}</p><p className="text-sm text-gray-400">Hasta {s.capacity} personas</p>
              {s.description && <p className="text-xs text-gray-400 mt-1">{s.description}</p>}
            </div>))}</div>
          {info && <div className="grid sm:grid-cols-3 gap-4 text-sm">
            <div><p className="text-s7-cyan text-xs uppercase tracking-widest mb-1">Incluye</p><ul className="text-gray-300 space-y-1">{info.included.map(x => <li key={x}>· {x}</li>)}</ul></div>
            <div><p className="text-s7-cyan text-xs uppercase tracking-widest mb-1">Precio</p><p className="text-gray-300 whitespace-pre-line">{info.prices}</p></div>
            <div><p className="text-s7-cyan text-xs uppercase tracking-widest mb-1">Reglas</p><ul className="text-gray-300 space-y-1">{info.rules.map(x => <li key={x}>· {x}</li>)}</ul></div>
          </div>}
        </div>
        <Mascot pose="welcome" className="w-40 self-start hidden md:block" />
      </div>
      <div id="pedir" className="mt-6 border-t border-s7-line pt-5 scroll-mt-32">
        <p className="text-white font-semibold mb-3">Pide tu evento</p>
        {!isCustomer ? <p className="text-gray-300 text-sm"><Link to="/entrar?from=/celebra%23pedir" className="text-s7-neon">Entra o crea tu cuenta</Link> para pedirlo; así te avisamos y lo ves en Mi cuenta.</p>
          : msg?.ok ? <p className="text-green-400">{msg.text} <Link to="/cuenta" className="text-s7-neon">Mi cuenta →</Link></p> : (
          <div className="grid sm:grid-cols-4 gap-3 text-sm text-gray-400">
            <label>Fecha<input type="date" min={min} value={f.date} onChange={e => setF({ ...f, date: e.target.value })} className={input} /></label>
            <label>Hora de inicio<input type="time" value={f.start_time} onChange={e => setF({ ...f, start_time: e.target.value })} className={input} /></label>
            <label>Horas<input type="number" min={1} max={12} value={f.hours} onChange={e => setF({ ...f, hours: e.target.value })} className={input} /></label>
            <label>Personas<input type="number" min={1} max={200} value={f.people} onChange={e => setF({ ...f, people: e.target.value })} className={input} /></label>
            <label>Zona<select value={f.space_id} onChange={e => setF({ ...f, space_id: e.target.value })} className={input}><option value="">La que recomienden</option>{info?.spaces.map(s => <option key={s.id} value={s.id}>{s.name} ({s.capacity})</option>)}</select></label>
            <label>Ocasión<input value={f.occasion} onChange={e => setF({ ...f, occasion: e.target.value })} placeholder="Cumpleaños, equipo…" className={input} /></label>
            <label className="sm:col-span-2">WhatsApp o teléfono<input value={f.contact_phone} onChange={e => setF({ ...f, contact_phone: e.target.value })} className={input} /></label>
            <label className="sm:col-span-4">Notas<textarea value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })} rows={2} placeholder="Edades, juegos que quieren, pastel…" className={input} /></label>
            <div className="sm:col-span-4 flex items-center gap-3">
              <button disabled={busy || !f.date} onClick={send} className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-5 py-2 disabled:opacity-40">Enviar solicitud</button>
              {msg && !msg.ok && <span className="text-s7-pink">{msg.text}</span>}
            </div>
          </div>)}
      </div>
    </section>
  )
}


/** /celebra: its own page, with the three steps up front so it's clear how to book (owner feedback). */
export default function CelebraPage() {
  const steps: [string, string][] = [
    ['Elige fecha y zona', 'Dinos cuándo, cuántas horas y cuántas personas. Si no sabes qué zona, te recomendamos una.'],
    ['Manda tu solicitud', 'Con tu cuenta, en el formulario de abajo. No pagas nada todavía.'],
    ['Te confirmamos', 'Te respondemos por correo con el precio y la confirmación. El estado está en Mi cuenta.'],
  ]
  return (
    <div className="py-6">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// celebra en sector seven</p>
      <h1 className="text-3xl sm:text-4xl font-bold text-white">Reserva para tu cumpleaños o tu grupo</h1>
      <ol className="mt-6 grid sm:grid-cols-3 gap-3">
        {steps.map(([t, d], i) => (
          <li key={t} className={`${panel} p-4`}>
            <span className="font-s7-mono text-2xl text-s7-neon">{i + 1}</span>
            <p className="text-white font-semibold mt-1">{t}</p>
            <p className="text-sm text-gray-400 mt-1">{d}</p>
          </li>
        ))}
      </ol>
      <a href="#pedir" className="inline-block mt-6 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3">Pedir mi evento ↓</a>
      <Celebra />
    </div>
  )
}
