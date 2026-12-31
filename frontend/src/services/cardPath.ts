// Readable card URLs (backend app/catalog/slugs.py): /carta/<game>/<set>/<number>-<name>[/<finish>].
// Cards without a slug yet fall back to the old /carta?id= form, which still works.
/** `explicit`: keep "/normal" in the path (a finish chosen on purpose; without it the page opens the cheapest in stock). */
export const productPath = (slug: string | null | undefined, id: number) => (slug ? `/producto/${slug}` : `/producto/${id}`)

export function cardPath(slug: string | null | undefined, id: string, finish?: string | null, explicit = false): string {
  if (slug) return `/carta/${slug}${finish && (explicit || finish !== 'normal') ? `/${finish.replace(/_/g, '-')}` : ''}`
  return `/carta?id=${encodeURIComponent(id)}${finish ? `&finish=${finish}` : ''}`
}

const FINISHES = new Set(['normal', 'foil', 'etched', 'reverse', 'cold', 'rainbow', 'limited', 'first', 'first_foil', 'first_cold', 'first_rainbow'])

/** 'mtg/dmu/369-sheoldred/foil' → { slug: 'mtg/dmu/369-sheoldred', finish: 'foil' } */
export function splitCardPath(rest: string): { slug: string; finish: string | null } {
  const parts = rest.replace(/^\/+|\/+$/g, '').split('/')
  const last = (parts[parts.length - 1] ?? '').replace(/-/g, '_')
  if (parts.length >= 4 && FINISHES.has(last)) return { slug: parts.slice(0, -1).join('/'), finish: last }
  return { slug: parts.join('/'), finish: null }
}
