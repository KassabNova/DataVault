// E15: a drawing of the wear each condition allows, shown until the owner uploads a photo.
const stroke = { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' } as const

export function ConditionArt({ code, className = 'w-28' }: { code: string; className?: string }) {
  const level = ['NM', 'LP', 'MP', 'HP', 'DMG'].indexOf(code)
  return (
    <svg viewBox="0 0 100 140" className={className} role="img" aria-label={`Dibujo de una carta ${code}`}>
      <rect x="6" y="6" width="88" height="128" rx="6" className="fill-s7-panel stroke-s7-line" strokeWidth="2" />
      <rect x="14" y="16" width="72" height="50" rx="2" className="fill-s7-ink" />
      <path d="M16 76h68M16 86h60M16 96h64M16 106h40" className="stroke-gray-600" strokeWidth="3" {...stroke} />
      {level >= 1 && <g className="stroke-white/70" strokeWidth="2" {...stroke}>
        <path d="M6 14v-3a5 5 0 0 1 5-5h3" /><path d="M86 134h3a5 5 0 0 0 5-5v-3" />{/* light corner wear */}
        <path d="M40 22l8 6" className="stroke-white/40" />
      </g>}
      {level >= 2 && <g className="stroke-white/70" strokeWidth="2" {...stroke}>
        <path d="M94 40v20M6 70v24M30 134h24" />{/* edge wear */}
        <path d="M60 30l14 10M22 50l12-6" className="stroke-white/50" />{/* scratches */}
      </g>}
      {level >= 3 && <g className="stroke-amber-300" strokeWidth="2.5" {...stroke}>
        <path d="M6 58c30 6 58 4 88 10" strokeDasharray="4 3" />{/* crease */}
        <path d="M94 14v-3a5 5 0 0 0-5-5h-3M6 126v3a5 5 0 0 0 5 5h3" />
      </g>}
      {level >= 4 && <g {...stroke}>
        <path d="M94 96l-14 6 6 8-10 4" className="stroke-s7-pink" strokeWidth="3" />{/* tear */}
        <ellipse cx="36" cy="112" rx="18" ry="11" className="fill-s7-cyan/20 stroke-s7-cyan/60" strokeWidth="1.5" />{/* water */}
        <path d="M58 80c4-6 8 6 12 0s8 6 12 0" className="stroke-s7-pink" strokeWidth="2" />{/* writing */}
      </g>}
    </svg>
  )
}
