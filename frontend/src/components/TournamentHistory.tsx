// E3 R10.1: a customer's tournaments (staff customer profile and the shop's "Mi cuenta").
import type { HistoryRow } from '../services/tournamentHistory'
import { formatMXN } from '../services/money'

const DAY = new Intl.DateTimeFormat('es-MX', { timeZone: 'America/Mexico_City', day: 'numeric', month: 'short', year: 'numeric' })
const utc = (iso: string) => new Date(iso.endsWith('Z') ? iso : `${iso}Z`)

function placeText(r: HistoryRow) {
  if (r.status === 'completed' && r.final_place) return `${r.final_place}.º de ${r.players}`
  if (r.status === 'registration') return 'Inscrito'
  return r.player_status === 'dropped' ? 'Se retiró' : 'En juego'
}

function prizeText(r: HistoryRow) {
  if (!r.prize) return ''
  return [r.prize.credit_cents ? `${formatMXN(r.prize.credit_cents)} crédito` : null, r.prize.product_text].filter(Boolean).join(' + ')
}

/** Compact table; `link` turns each name into a link (public player page). */
export function TournamentHistoryTable({ rows, link, dark }: { rows: HistoryRow[]; link?: (r: HistoryRow) => string | null; dark?: boolean }) {
  const line = dark ? 'border-s7-line' : 'dark:border-gray-700'
  const wins = rows.filter(r => r.final_place === 1).length
  const done = rows.filter(r => r.record)
  const tot = done.reduce((a, r) => ({ w: a.w + r.record!.wins, l: a.l + r.record!.losses, d: a.d + r.record!.draws }), { w: 0, l: 0, d: 0 })
  return (
    <div>
      {done.length > 0 && <p className={`text-xs mb-2 ${dark ? 'text-gray-400' : 'text-gray-500'}`}>{rows.length} torneo{rows.length === 1 ? '' : 's'} · récord {tot.w}-{tot.l}-{tot.d}{wins ? ` · ${wins} ${wins === 1 ? 'victoria' : 'victorias'}` : ''}</p>}
      <div className="overflow-x-auto"><table className="w-full text-sm"><tbody>{rows.map(r => {
        const href = link?.(r)
        return (
          <tr key={r.tournament_id} className={`border-t first:border-0 ${line}`}>
            <td className="py-1.5 pr-2 text-xs text-gray-500">{DAY.format(utc(r.starts_at))}</td>
            <td className="py-1.5">{href ? <a href={href} className={dark ? 'text-white hover:text-s7-neon' : 'text-indigo-500 hover:underline'}>{r.name}</a> : r.name}</td>
            <td className="py-1.5 px-2 whitespace-nowrap">{placeText(r)}</td>
            <td className="py-1.5 px-2 font-mono whitespace-nowrap">{r.record ? `${r.record.wins}-${r.record.losses}-${r.record.draws}` : ''}</td>
            <td className={`py-1.5 text-right text-xs ${dark ? 'text-s7-cyan' : 'text-green-600'}`}>{prizeText(r)}</td>
          </tr>)
      })}</tbody></table></div>
    </div>
  )
}
