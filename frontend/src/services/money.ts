/** Money is integer cents everywhere (D2). Format only at display time. */
const MXN = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN', minimumFractionDigits: 2 })
const MXN_ROUND = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN', maximumFractionDigits: 0 })

export function formatMXN(cents: number | null | undefined, opts: { round?: boolean } = {}): string {
  if (cents === null || cents === undefined) return '—'
  return (opts.round ? MXN_ROUND : MXN).format(cents / 100)
}

/** "123.45" or "123,45" → 12345 cents; null when not a number. */
export function parseMXN(input: string): number | null {
  const clean = input.replace(/[^\d.,-]/g, '').replace(',', '.')
  if (!clean) return null
  const value = Number(clean)
  return Number.isFinite(value) ? Math.round(value * 100) : null
}

export interface EffectivePrice {
  finish: 'normal' | 'foil' | 'etched' | 'reverse' | 'first' | 'none'
  label: string | null
  basis: 'market' | 'mid'
  source: 'tcgcsv' | 'scryfall'
  usd_cents: number
  mxn_cents: number
  prev_mxn_cents: number | null
  change_pct: number | null
  stale: boolean
  fetched_at: string | null
}

export function finishLabel(p: { finish: string; label?: string | null }): string {
  if (p.finish === 'none') return ''
  return p.label || (p.finish === 'foil' ? 'Foil' : p.finish === 'etched' ? 'Etched' : p.finish === 'reverse' ? 'Reverse Holo' : p.finish === 'first' ? '1st Edition' : 'Normal')
}
