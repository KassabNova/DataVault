// E17: a small SVG price line (no chart library). Daily points are change days; the line steps between them.
interface Pt { t: number; v: number }

export function PriceChart({ points, height = 160, rate, today, pesos = false }: { points: { day: string; usd_cents: number }[]; height?: number; rate: number; today: string; pesos?: boolean }) {
  if (points.length === 0) return <p className="text-sm text-gray-500">Sin historial.</p>
  const data: Pt[] = points.map(p => ({ t: new Date(p.day + 'T12:00:00').getTime(), v: p.usd_cents }))
  const now = new Date(today + 'T12:00:00').getTime()
  if (data[data.length - 1].t < now) data.push({ t: now, v: data[data.length - 1].v })
  const W = 600, H = height, pad = 28
  const t0 = data[0].t, t1 = Math.max(data[data.length - 1].t, t0 + 1)
  const lo = Math.min(...data.map(d => d.v)), hi = Math.max(...data.map(d => d.v))
  const span = hi - lo || Math.max(1, hi * 0.1)
  const x = (t: number) => pad + ((t - t0) / (t1 - t0)) * (W - pad * 2)
  const y = (v: number) => H - pad - ((v - lo) / span) * (H - pad * 2)
  let d = `M${x(data[0].t)},${y(data[0].v)}`
  for (let i = 1; i < data.length; i++) d += ` H${x(data[i].t)} V${y(data[i].v)}`
  const usd = (c: number) => (pesos ? '' : `US$${(c / 100).toFixed(2)}`)
  const mxn = (c: number) => `$${Math.round((c * rate) / 100).toLocaleString('es-MX')}`
  const fmt = (t: number) => new Date(t).toLocaleDateString('es-MX', { day: 'numeric', month: 'short' })
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Historial de precio">
      <line x1={pad} x2={W - pad} y1={y(hi)} y2={y(hi)} className="stroke-gray-600" strokeDasharray="3 3" />
      <line x1={pad} x2={W - pad} y1={y(lo)} y2={y(lo)} className="stroke-gray-600" strokeDasharray="3 3" />
      <text x={W - pad} y={y(hi) - 4} textAnchor="end" className="fill-gray-400 text-[11px]">{[usd(hi), mxn(hi)].filter(Boolean).join(' · ')}</text>
      <text x={W - pad} y={y(lo) + 13} textAnchor="end" className="fill-gray-400 text-[11px]">{[usd(lo), mxn(lo)].filter(Boolean).join(' · ')}</text>
      <path d={d} fill="none" className="stroke-indigo-400" strokeWidth="2" />
      {data.slice(0, -1).map((p, i) => <circle key={i} cx={x(p.t)} cy={y(p.v)} r="2.5" className="fill-indigo-300" />)}
      <text x={pad} y={H - 6} className="fill-gray-500 text-[11px]">{fmt(t0)}</text>
      <text x={W - pad} y={H - 6} textAnchor="end" className="fill-gray-500 text-[11px]">hoy</text>
    </svg>
  )
}
