// Receipt on screen with paper choice and print (POS, orders and sales history).
import { useState } from 'react'
import { Receipt, type ReceiptData } from './Receipt'
import { Modal } from './ShiftBar'
import { printReceipt, type PaperSize } from './util'

const PAPER_KEY = 's7_receipt_paper'
const savedPaper = () => (localStorage.getItem(PAPER_KEY) as PaperSize) || '80mm'

export function ReceiptModal({ data, title, onClose, closeLabel = 'Cerrar', children }: {
  data: ReceiptData; title?: string; onClose: () => void; closeLabel?: string; children?: React.ReactNode
}) {
  const [paper, setPaper] = useState<PaperSize>(savedPaper)
  return (
    <Modal title={title ?? `Venta ${data.sale.number}`} onClose={onClose}>
      {children}
      <div className="border rounded max-h-72 overflow-y-auto bg-white"><Receipt data={data} paper={paper} /></div>
      <div className="flex items-center gap-2 mt-4">
        <select value={paper} onChange={e => { setPaper(e.target.value as PaperSize); localStorage.setItem(PAPER_KEY, e.target.value) }}
                className="bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-2 text-sm">
          <option value="80mm">Térmica 80 mm</option><option value="letter">Carta</option>
        </select>
        <button onClick={() => printReceipt(paper)} className="flex-1 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded py-2">Imprimir</button>
        <button onClick={onClose} className="flex-1 border dark:border-gray-700 rounded py-2">{closeLabel}</button>
      </div>
      <div id="s7-print" aria-hidden><Receipt data={data} paper={paper} /></div>
    </Modal>
  )
}
