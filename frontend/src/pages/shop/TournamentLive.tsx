// E3 R7: the public player page (/torneo/:code, phone) and the store screen (/torneo/:code/pantalla, TV).
// Both read GET /public/tournaments/{code}; no login. The countdown runs locally between polls,
// corrected for the difference between this device's clock and the server's.
import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import qrcode from 'qrcode-generator'
import { api } from '../../services/api'

interface Pairing { table: number; p1: string; p2: string | null; reported: boolean; score: string | null }
interface Standing { rank: number; name: string; points: number; record: string; omw: number | null }
interface Live {
  code: string; name: string; game_id: string; format: string | null; status: string; starts_at: string | null; event_id: number
  round: number; stage: string | null; round_complete: boolean; total_rounds: number; players: number
  timer: { state: string; remaining_seconds: number; now: string }
  pairings: Pairing[]; standings: Standing[]
}
const STATUS: Record<string, string> = { registration: 'Inscripción abierta', in_progress: 'En juego', top_cut: 'Eliminación directa', completed: 'Terminado' }
const utc = (s: string) => new Date(s.endsWith('Z') ? s : `${s}Z`).getTime()

function useLive(code: string | undefined, everyMs: number) {
  const [d, setD] = useState<Live | null | false>(null)
  const [base, setBase] = useState<{ at: number; left: number } | null>(null)
  useEffect(() => {
    if (!code) return
    let stop = false
    const load = () => api.get<Live>(`/public/tournaments/${code}`).then(r => {
      if (stop) return
      setD(r.data)
      const skew = Date.now() - utc(r.data.timer.now)
      setBase({ at: utc(r.data.timer.now) + skew, left: r.data.timer.remaining_seconds })
    }).catch(() => !stop && setD(false))
    load()
    const id = setInterval(load, everyMs)
    return () => { stop = true; clearInterval(id) }
  }, [code, everyMs])
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(id) }, [])
  const left = !d || !base ? 0 : d.timer.state === 'running' || d.timer.state === 'overtime' ? Math.round(base.left - Math.max(0, now - base.at) / 1000) : d.timer.remaining_seconds
  return { d, left }
}

function clock(s: number) {
  const neg = s < 0, a = Math.abs(s)
  return `${neg ? '+' : ''}${Math.floor(a / 60)}:${String(a % 60).padStart(2, '0')}`
}

/** Each player once, alphabetically, with table and opponent (the way players look for themselves). */
function byPlayer(ps: Pairing[]) {
  const rows: { name: string; table: number; vs: string | null; score: string | null; reported: boolean }[] = []
  for (const p of ps) {
    rows.push({ name: p.p1, table: p.table, vs: p.p2, score: p.score, reported: p.reported })
    if (p.p2) rows.push({ name: p.p2, table: p.table, vs: p.p1, score: p.score ? p.score.split('-').reverse().join('-') : null, reported: p.reported })
  }
  return rows.sort((a, b) => a.name.localeCompare(b.name, 'es'))
}

export function TournamentLive() {
  const { code } = useParams()
  const { d, left } = useLive(code, 10000)
  const [me, setMe] = useState(() => localStorage.getItem('s7_my_name') ?? '')
  if (d === null) return <p className="text-gray-400 py-12 text-center">Cargando…</p>
  if (d === false) return <p className="text-gray-400 py-12 text-center">No encontramos ese torneo. Revisa el código.</p>
  const rows = byPlayer(d.pairings)
  const q = me.trim().toLowerCase()
  const mine = q ? rows.filter(r => r.name.toLowerCase().includes(q)) : []
  const showStandings = d.status === 'completed' || d.round_complete || (!d.pairings.length && d.standings.length > 0)
  return (
    <div className="max-w-2xl mx-auto py-6 space-y-5">
      <div>
        <p className="font-s7-mono text-xs tracking-[0.3em] text-s7-cyan uppercase">// {STATUS[d.status] ?? d.status} · código {d.code}</p>
        <h1 className="text-3xl font-bold text-white mt-1">{d.name}</h1>
        <p className="text-sm text-gray-400">{d.players} jugadores{d.round ? ` · ronda ${d.round} de ${d.total_rounds}${d.stage === 'top' ? ' (eliminación)' : ''}` : ''} · <Link to={`/eventos/${d.event_id}`} className="text-s7-neon hover:underline">ver evento</Link></p>
      </div>
      {d.pairings.length > 0 && (
        <div className="s7-cut bg-s7-panel border border-s7-line p-4 flex items-center justify-between">
          <span className="text-gray-300">Ronda {d.round}</span>
          <span className={`font-s7-mono text-4xl font-bold ${left < 0 ? 'text-red-400' : left < 300 ? 'text-amber-300' : 'text-white'}`}>{d.timer.state === 'idle' ? '—' : clock(left)}</span>
          {d.timer.state === 'paused' && <span className="text-xs text-amber-300">en pausa</span>}
        </div>
      )}
      {d.pairings.length > 0 && (
        <div className="space-y-2">
          <input value={me} onChange={e => { setMe(e.target.value); localStorage.setItem('s7_my_name', e.target.value) }} placeholder="Escribe tu nombre para ver tu mesa"
            className="w-full bg-s7-night border border-s7-line px-3 py-2 text-white" />
          {mine.map(r => (
            <div key={r.name} className="s7-cut bg-s7-violet/30 border border-s7-neon p-4">
              <p className="text-white text-lg"><b>{r.name}</b>: mesa <b className="text-3xl font-s7-mono">{r.table}</b></p>
              <p className="text-gray-300">{r.vs ? `contra ${r.vs}` : 'BYE: ganas esta ronda'}{r.reported && r.score ? ` · ${r.score}` : ''}</p>
            </div>))}
          {q && mine.length === 0 && <p className="text-sm text-gray-400">No te encontramos en esta ronda.</p>}
        </div>
      )}
      {d.pairings.length > 0 && (
        <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="py-1">Jugador</th><th>Mesa</th><th>Contra</th><th /></tr></thead>
          <tbody>{rows.map(r => (
            <tr key={r.name} className="border-t border-s7-line text-gray-200"><td className="py-1.5">{r.name}</td><td className="font-s7-mono">{r.table}</td><td>{r.vs ?? 'BYE'}</td><td className="text-xs text-gray-500">{r.reported && r.score ? r.score : ''}</td></tr>))}</tbody></table>
      )}
      {showStandings && <Standings rows={d.standings} final={d.status === 'completed'} />}
      {d.status === 'registration' && <p className="text-gray-400">El torneo aún no empieza. Cuando arranque la ronda 1, aquí verás tu mesa.</p>}
    </div>
  )
}

function Standings({ rows, final, big }: { rows: Standing[]; final: boolean; big?: boolean }) {
  return (
    <div>
      <h2 className={`font-semibold text-white mb-2 ${big ? 'text-3xl' : ''}`}>{final ? 'Posiciones finales' : 'Posiciones'}</h2>
      <table className={`w-full ${big ? 'text-2xl' : 'text-sm'}`}><thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="py-1">#</th><th>Jugador</th><th>Puntos</th><th>Récord</th><th>OMW%</th></tr></thead>
        <tbody>{rows.map(r => (
          <tr key={`${r.rank}-${r.name}`} className="border-t border-s7-line text-gray-200"><td className="py-1 font-s7-mono">{r.rank}</td><td>{r.name}</td><td>{r.points}</td><td className="font-s7-mono">{r.record}</td><td>{r.omw ?? ''}</td></tr>))}</tbody></table>
    </div>
  )
}

/** Full screen for the store TV: big timer, pairings by player in columns, QR to the player page. */
export function TournamentScreen() {
  const { code } = useParams()
  const { d, left } = useLive(code, 5000)
  const url = `${window.location.origin}/torneo/${code}`
  const qr = useMemo(() => { const q = qrcode(0, 'M'); q.addData(url); q.make(); return q.createSvgTag({ cellSize: 6, margin: 2, scalable: true }) }, [url])
  if (!d) return <div className="min-h-screen bg-s7-ink text-gray-400 flex items-center justify-center text-2xl">{d === false ? 'Torneo no encontrado' : 'Cargando…'}</div>
  const rows = byPlayer(d.pairings)
  const standingsTime = d.status === 'completed' || d.round_complete || !d.pairings.length
  return (
    <div className="min-h-screen bg-s7-ink text-white p-6 flex flex-col gap-4">
      <header className="flex items-center gap-6">
        <div className="mr-auto">
          <p className="font-s7-mono text-sm tracking-[0.3em] text-s7-cyan uppercase">// Sector Seven · {STATUS[d.status] ?? d.status}</p>
          <h1 className="text-4xl font-bold">{d.name}</h1>
          <p className="text-xl text-gray-400">{d.round ? `Ronda ${d.round} de ${d.total_rounds}${d.stage === 'top' ? ' · eliminación directa' : ''}` : `${d.players} jugadores`}</p>
        </div>
        {d.pairings.length > 0 && <div className={`font-s7-mono font-bold text-8xl ${left < 0 ? 'text-red-400' : left < 300 ? 'text-amber-300' : ''}`}>{d.timer.state === 'idle' ? '--:--' : clock(left)}{d.timer.state === 'paused' && <span className="block text-2xl text-amber-300 text-center">pausa</span>}</div>}
        <div className="bg-white p-2 w-36 h-36 shrink-0" dangerouslySetInnerHTML={{ __html: qr }} title={url} />
      </header>
      <p className="text-right text-gray-400 -mt-2">Escanea para ver tu mesa · {url.replace(/^https?:\/\//, '')}</p>
      {standingsTime ? <Standings rows={d.standings.slice(0, 32)} final={d.status === 'completed'} big /> : (
        <div className={`grid gap-x-10 ${rows.length > 40 ? 'text-xl' : 'text-3xl'} ${rows.length > 10 ? '' : 'max-w-4xl'}`} style={{ gridTemplateColumns: `repeat(${rows.length > 40 ? 3 : rows.length > 10 ? 2 : 1}, minmax(0, 1fr))` }}>
          {rows.map(r => (
            <div key={r.name} className={`flex gap-3 border-b border-s7-line py-1 ${r.reported ? 'opacity-40' : ''}`}>
              <span className="font-s7-mono text-s7-neon w-14 text-right">{r.table}</span><span className="flex-1 truncate">{r.name}</span><span className="text-gray-400 truncate">{r.vs ? `vs ${r.vs}` : 'BYE'}</span>
            </div>))}
        </div>
      )}
    </div>
  )
}
