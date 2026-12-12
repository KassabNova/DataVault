import { useState } from 'react'

/**
 * Card image with a card-back fallback.
 *
 * Shown when the card has no image URL (TCGplayer has no picture; TCGCSV
 * imageCount=0) or the image fails to load. If a real card back is placed at
 * /card-backs/<game>.webp (or .png/.jpg) it is used; otherwise a drawn back.
 */
const GAME_STYLE: Record<string, { from: string; to: string; label: string }> = {
  riftbound: { from: '#1e1b4b', to: '#7c3aed', label: 'RIFTBOUND' },
  mtg: { from: '#3b2412', to: '#7c4a1e', label: 'MAGIC' },
  pokemon: { from: '#1e3a8a', to: '#dc2626', label: 'POKÉMON' },
  lorcana: { from: '#0c4a6e', to: '#a16207', label: 'LORCANA' },
  yugioh: { from: '#431407', to: '#78350f', label: 'YU-GI-OH!' },
  onepiece: { from: '#7f1d1d', to: '#1e3a8a', label: 'ONE PIECE' },
  swu: { from: '#0f172a', to: '#334155', label: 'STAR WARS' },
  fab: { from: '#450a0a', to: '#1c1917', label: 'FLESH & BLOOD' },
}

function DrawnBack({ game, name }: { game: string; name?: string }) {
  const s = GAME_STYLE[game] ?? { from: '#374151', to: '#111827', label: 'TCG' }
  return (
    <div className="aspect-[63/88] w-full rounded-[4%] p-[6%] flex flex-col items-center justify-between text-center"
      style={{ background: `linear-gradient(145deg, ${s.from}, ${s.to})` }}>
      <div className="w-full h-full rounded-[4%] border-2 border-white/25 flex flex-col items-center justify-center gap-2 p-2">
        <div className="w-1/2 aspect-square rounded-full border-4 border-white/30 flex items-center justify-center">
          <div className="w-1/2 aspect-square rotate-45 border-2 border-white/40" />
        </div>
        <div className="text-[10px] font-bold tracking-widest text-white/70">{s.label}</div>
        {name && <div className="text-[9px] leading-tight text-white/80 line-clamp-3">{name}</div>}
        <div className="text-[8px] text-white/50">Sin imagen</div>
      </div>
    </div>
  )
}

export default function CardImage({ src, game, name, className = '' }: {
  src: string | null | undefined; game: string; name?: string; className?: string
}) {
  // 0: card image, 1-3: uploaded card back in each format, 4: drawn back
  const backs = [`/card-backs/${game}.webp`, `/card-backs/${game}.png`, `/card-backs/${game}.jpg`]
  const [step, setStep] = useState(src ? 0 : 1)
  if (step >= 4) return <DrawnBack game={game} name={name} />
  const url = step === 0 ? src! : backs[step - 1]
  return (
    <img src={url} alt={name ?? ''} loading="lazy" onError={() => setStep(n => n + 1)}
      className={`${className} ${step > 0 ? 'opacity-90' : ''}`} />
  )
}
