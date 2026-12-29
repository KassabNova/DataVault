import { createElement } from 'react'
import ExplodingText, { type ExplodingTextOptions, type ExplodingTextProps } from './ExplodingText.tsx'

/**
 * Make a preset: a component with your defaults baked in. Props passed at the
 * call site still win.
 *
 *   const NeonText = defineExplodingText({ trigger: 'word', colorMode: 'pixel', rotate: 180 })
 *   <NeonText text="Torneo hoy" />
 */
export function defineExplodingText(defaults: ExplodingTextOptions & Pick<ExplodingTextProps, 'className' | 'style'>) {
  function Preset(props: ExplodingTextProps) {
    return createElement(ExplodingText, { ...defaults, ...props })
  }
  return Preset
}
