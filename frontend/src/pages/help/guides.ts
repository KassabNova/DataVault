// Staff help (manual): the guides are Markdown files in src/help/*.md with a small front matter block.
// Only the Markdown we write is supported: ## / ### headings, paragraphs, - and 1. lists, - [ ] checklists,
// > callouts, **bold**, *italic* and `code`. Rendered as React elements (no HTML injection).

export interface Guide {
  slug: string; title: string; group: string; order: number; summary: string; owner: boolean; routes: string[]; body: string
}

export const GROUPS = ['Rutina diaria', 'Caja', 'Pedidos en línea', 'Compras de cartas', 'Inventario', 'Eventos y ludoteca', 'Administración']

const files = import.meta.glob('../../help/*.md', { query: '?raw', import: 'default', eager: true }) as Record<string, string>

function parse(path: string, raw: string): Guide {
  const slug = path.split('/').pop()!.replace(/\.md$/, '').replace(/^\d+-/, '')
  const m = raw.match(/^---\n([\s\S]*?)\n---\n?/)
  const meta: Record<string, string> = {}
  for (const line of (m?.[1] ?? '').split('\n')) {
    const i = line.indexOf(':')
    if (i > 0) meta[line.slice(0, i).trim()] = line.slice(i + 1).trim()
  }
  return {
    slug, title: meta.title ?? slug, group: meta.group ?? 'Otros', order: Number(meta.order ?? 99), summary: meta.summary ?? '',
    owner: meta.owner === 'true', routes: (meta.routes ?? '').split(',').map(s => s.trim()).filter(Boolean),
    body: m ? raw.slice(m[0].length) : raw,
  }
}

export const GUIDES: Guide[] = Object.entries(files).map(([p, raw]) => parse(p, raw))
  .sort((a, b) => GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group) || a.order - b.order)

/** The guide for a staff page (most specific route wins), e.g. /tienda/caja → «Cobrar una venta». */
export function guideFor(pathname: string): Guide | undefined {
  const path = pathname.replace(/\/+$/, '') || '/tienda'
  return GUIDES.find(g => g.routes[0] === path) ?? GUIDES.find(g => g.routes.includes(path))
}
