// Card finishes (E4, D13): one per printing TCGplayer prices apart. Mirrors skus.FINISH_LABEL on the backend.
export const FINISH_LABEL: Record<string, string> = {
  normal: 'Normal', foil: 'Foil', etched: 'Etched', reverse: 'Reverse Holo', cold: 'Cold Foil', rainbow: 'Rainbow Foil',
  limited: 'Limited', first: '1st Edition', first_foil: '1st Ed. Foil', first_cold: '1st Ed. Cold Foil', first_rainbow: '1st Ed. Rainbow Foil',
}
export const FINISHES = Object.keys(FINISH_LABEL)
export const finishName = (f: string | null | undefined) => (f ? FINISH_LABEL[f] ?? f : 'Normal')
// E11 R5: finishes that get the foil sheen (mirrors skus.FOIL_FINISHES)
export const FOIL_FINISHES = new Set(['foil', 'etched', 'reverse', 'cold', 'rainbow', 'first_foil', 'first_cold', 'first_rainbow'])
export const isFoil = (f: string | null | undefined) => !!f && FOIL_FINISHES.has(f)
