import { defineExplodingText } from './exploding'

/** The store name as exploding letters: pulses once on load, then per letter on hover.
 *  Colour comes from the parent's text colour (e.g. text-white, text-indigo-600). */
const StoreLogo = defineExplodingText({ trigger: 'hover', pulseOnMount: true, stagger: 40 })

export default function Logo({ className = 'w-full', text = 'TCG Store' }: { className?: string; text?: string }) {
  return <StoreLogo text={text} className={className} />
}
