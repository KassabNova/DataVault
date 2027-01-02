// Small helpers shared by the POS components (kept out of component files).
import axios from 'axios'

export const errorText = (e: unknown) => {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data?.detail
    if (typeof d === 'string') return d
    if (d?.message) return d.message as string
  }
  return 'Algo salió mal'
}

const METHOD: Record<string, string> = { cash: 'Efectivo', card: 'Tarjeta', transfer: 'Transferencia', store_credit: 'Crédito tienda', mercadopago: 'Mercado Pago' }
export const methodLabel = (m: string) => METHOD[m] ?? m

export type PaperSize = '80mm' | 'letter'

/** Print the receipt mounted in #s7-print at the chosen paper size. */
export function printReceipt(paper: PaperSize) {
  document.documentElement.dataset.printPaper = paper
  window.print()
}

/** API timestamps are naive UTC. */
export const utc = (iso: string) => new Date(iso.endsWith('Z') ? iso : `${iso}Z`)
