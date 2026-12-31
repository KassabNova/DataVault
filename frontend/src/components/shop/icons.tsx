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
    hobby: <><path d="M14 4l6 6-8.5 8.5a3 3 0 0 1-4.2 0L6.5 17.7a3 3 0 0 1 0-4.2z" /><path d="M4 20c1.5 0 2.5-.5 3-1.5" /></>,
    buylist: <><circle cx="9" cy="9" r="5" /><path d="M15.5 10.2A5 5 0 1 1 10.2 15.5" /><path d="M9 7v4M7.5 9h3" /></>,
    points: <><path d="m12 3 2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.4 6.7 19.4l1.2-6L3.4 9.3l6-.7z" /></>,
    alert: <><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z" /><path d="M10 20a2 2 0 0 0 4 0" /></>,
    party: <><rect x="4" y="10" width="16" height="10" rx="1" /><path d="M3 10h18M12 10v10" /><path d="M12 10c-2-4-6-4-6-1.5S10 10 12 10c2 0 6-0 6-1.5S14 6 12 10z" /></>,
    reserve: <><path d="M5 8h14l-1 12H6z" /><path d="M9 8V6a3 3 0 0 1 6 0v2" /></>,
    printed_3d: <><path d="M4 18h16M6 18V9l6-4 6 4v9" /><path d="M9 18v-5h6v5" /><path d="M12 2v3" /></>,
    events: <><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M8 3v4M16 3v4M4 10h16" /></>,
    visit: <><path d="M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11z" /><circle cx="12" cy="10" r="2" /></>,
  }
  return <svg viewBox="0 0 24 24" className={className} {...base} aria-hidden>{paths[id] ?? paths.single}</svg>
}
