// The Sector Seven red panda (docs/DESIGN.md → Brand assets). One component
// so every page picks a pose by meaning and gets the matching motion.
//   welcome   waving hello: login, set password, staff greeting, kiosk idle
//   thumbsup  done / it worked: order placed, purchase paid, count closed, import done
//   tablet    working through a list: counts, imports, reports, empty staff tables
//   wink      showing a card: buylist, card pages, "no la tenemos" hints
//   card, throw, pack, tableflip: the original shop poses
const POSES = {
  welcome: { src: '/brand/mascot-welcome.webp', motion: 's7-m-wave' },
  thumbsup: { src: '/brand/mascot-thumbsup.webp', motion: 's7-m-bounce' },
  tablet: { src: '/brand/mascot-tablet.webp', motion: 's7-m-peek' },
  wink: { src: '/brand/mascot-wink.webp', motion: 's7-m-pop' },
  card: { src: '/brand/mascot-card.webp', motion: 's7-float' },
  throw: { src: '/brand/mascot-throw.webp', motion: 's7-float' },
  pack: { src: '/brand/mascot-pack.webp', motion: 's7-float' },
  tableflip: { src: '/brand/mascot-tableflip.webp', motion: 's7-m-pop' },
} as const

export type MascotPose = keyof typeof POSES

export function Mascot({ pose, className = 'w-32', still, alt = '' }: { pose: MascotPose; className?: string; still?: boolean; alt?: string }) {
  const p = POSES[pose]
  return <img src={p.src} alt={alt} draggable={false} className={`${className} select-none pointer-events-none ${still ? '' : p.motion}`} />
}

/** Empty state for staff tables: mascot + one line + optional action. */
export function MascotEmpty({ pose = 'tablet', title, hint, children }: { pose?: MascotPose; title: string; hint?: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col sm:flex-row items-center justify-center gap-4 py-8 text-center sm:text-left">
      <Mascot pose={pose} className="w-28" />
      <div>
        <p className="font-semibold">{title}</p>
        {hint && <p className="text-sm text-gray-500 mt-1 max-w-sm">{hint}</p>}
        {children && <div className="mt-3">{children}</div>}
      </div>
    </div>
  )
}
