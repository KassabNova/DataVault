// Line icons for the shop (emoji render differently, or not at all, per device).
const base = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round' } as const

export function CartIcon({ className = 'w-6 h-6' }: { className?: string }) {
  return <svg viewBox="0 0 24 24" className={className} {...base} aria-hidden><path d="M3 4h2l2.4 11.2a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.5L21 8H6.2" /><circle cx="10" cy="20" r="1.3" /><circle cx="17" cy="20" r="1.3" /></svg>
}

/** One icon per shop category: single card, sealed box, board game die, accessory sleeve. */
export function CategoryIcon({ id, className = 'w-8 h-8' }: { id: string; className?: string }) {
  const paths: Record<string, React.ReactNode> = {
    single: <><rect x="6" y="3" width="12" height="18" rx="1.5" /><path d="M9 7h6M9 17h6" /><path d="m12 10 1.2 2-1.2 2-1.2-2z" /></>,
    sealed: <><path d="M3 7.5 12 3l9 4.5v9L12 21l-9-4.5z" /><path d="M3 7.5 12 12l9-4.5M12 12v9" /></>,
    board_game: <><rect x="4" y="4" width="16" height="16" rx="2.5" /><circle cx="8.5" cy="8.5" r="1" /><circle cx="15.5" cy="15.5" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="15.5" cy="8.5" r="1" /><circle cx="8.5" cy="15.5" r="1" /></>,
    accessory: <><path d="M12 3 5 6v5c0 5 3 8.5 7 10 4-1.5 7-5 7-10V6z" /><path d="m9 12 2 2 4-4" /></>,
  }
  return <svg viewBox="0 0 24 24" className={className} {...base} aria-hidden>{paths[id] ?? paths.single}</svg>
}
