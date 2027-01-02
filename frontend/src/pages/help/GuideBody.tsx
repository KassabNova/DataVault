// Renders the Markdown subset the staff guides use (see guides.ts) as React elements.
import type { ReactNode } from 'react'

const EMOJI = /\p{Extended_Pictographic}\uFE0F?\s?/gu

function inline(raw: string, plain = false): ReactNode[] {
  const text = plain ? raw.replace(EMOJI, '') : raw
  const out: ReactNode[] = []
  const re = /\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`/g
  let last = 0, k = 0, m: RegExpExecArray | null
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    if (m[1]) out.push(<strong key={k++}>{m[1]}</strong>)
    else if (m[2]) out.push(<em key={k++}>{m[2]}</em>)
    else out.push(<code key={k++} className="s7-help-code">{m[3]}</code>)
    last = m.index + m[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

type Block = { kind: 'h2' | 'h3' | 'p' | 'quote'; text: string } | { kind: 'ul' | 'ol' | 'check'; items: { text: string; sub: string[] }[] }

function blocks(md: string): Block[] {
  const out: Block[] = []
  const lines = md.replace(/\r/g, '').split('\n')
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) { i++; continue }
    if (line.startsWith('### ')) { out.push({ kind: 'h3', text: line.slice(4) }); i++; continue }
    if (line.startsWith('## ')) { out.push({ kind: 'h2', text: line.slice(3) }); i++; continue }
    if (line.startsWith('> ')) {
      const q: string[] = []
      while (i < lines.length && lines[i].startsWith('>')) q.push(lines[i++].replace(/^>\s?/, ''))
      out.push({ kind: 'quote', text: q.join(' ') }); continue
    }
    const item = /^(- \[ \] |- |\d+\. )/
    if (item.test(line)) {
      const first = line.match(item)![1]
      const kind = first.startsWith('- [ ]') ? 'check' : first.startsWith('-') ? 'ul' : 'ol'
      const items: { text: string; sub: string[] }[] = []
      while (i < lines.length && (item.test(lines[i]) || /^\s{2,}\S/.test(lines[i]))) {
        if (/^\s{2,}/.test(lines[i])) items[items.length - 1]?.sub.push(lines[i].trim().replace(/^- /, ''))
        else items.push({ text: lines[i].replace(item, ''), sub: [] })
        i++
      }
      out.push({ kind, items }); continue
    }
    const p: string[] = []
    while (i < lines.length && lines[i].trim() && !/^(#{2,3} |> |- |\d+\. )/.test(lines[i])) p.push(lines[i++])
    out.push({ kind: 'p', text: p.join(' ') })
  }
  return out
}

/** `plain` drops emoji (printed on paper they come out as empty boxes). */
export function GuideBody({ md, plain = false }: { md: string; plain?: boolean }) {
  const inl = (t: string) => inline(t, plain)
  return (
    <div className="s7-help">
      {blocks(md).map((b, i) => {
        if ('text' in b && b.kind === 'h2') return <h2 key={i}>{inl(b.text)}</h2>
        if ('text' in b && b.kind === 'h3') return <h3 key={i}>{inl(b.text)}</h3>
        if ('text' in b && b.kind === 'p') return <p key={i}>{inl(b.text)}</p>
        if ('text' in b && b.kind === 'quote') return <aside key={i} className="s7-help-note">{inl(b.text)}</aside>
        if (!('items' in b)) return null
        const li = b.items.map((it, j) => (
          <li key={j}>{b.kind === 'check' && <span className="s7-help-box" aria-hidden>☐</span>}{inl(it.text)}
            {it.sub.length > 0 && <ul>{it.sub.map((s, k) => <li key={k}>{inl(s)}</li>)}</ul>}</li>))
        return b.kind === 'ol' ? <ol key={i}>{li}</ol> : <ul key={i} className={b.kind === 'check' ? 's7-help-check' : undefined}>{li}</ul>
      })}
    </div>
  )
}
