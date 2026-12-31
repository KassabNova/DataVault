/** A set's symbol (E11 R3): the cached Scryfall SVG for MTG, else the set code in a small badge. */
export interface SetRef { id: string; name: string; code: string | null; icon_url?: string | null; slug?: string | null }

export function SetSymbol({ set, className = 'h-[0.9em] w-[0.9em]' }: { set: SetRef; className?: string }) {
  const title = set.code ? `${set.name} (${set.code.toUpperCase()})` : set.name
  if (set.icon_url) {
    // Scryfall symbols are black: inverted to read on the dark theme
    return <img src={set.icon_url} alt={set.name} title={title} loading="lazy" className={`inline-block align-baseline object-contain invert ${className}`} />
  }
  if (!set.code) return null
  return (
    <span title={title} className="inline-block align-middle font-s7-mono text-[0.55em] leading-none uppercase tracking-wider border border-s7-line text-gray-300 px-1 py-0.5 rounded-sm">
      {set.code}
    </span>
  )
}
