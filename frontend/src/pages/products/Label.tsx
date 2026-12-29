// Shelf labels (E1 R10.5): code, name, price and a Code 128 barcode, sized for
// the store's Brother QL-1110NWB (62 mm continuous tape) or 102 mm tape.
import { code128Widths } from '../../services/barcode'
import { formatMXN } from '../../services/money'

export interface LabelSku { id: number; code: string; name: string; shelf_price_cents: number | null; barcodes?: string[] }

export function Barcode({ value, height = 40 }: { value: string; height?: number }) {
  const widths = code128Widths(value)
  const total = widths.reduce((a, b) => a + b, 0) + 20  // 10-module quiet zone each side
  let x = 10
  const bars: { x: number; w: number }[] = []
  widths.forEach((w, i) => { if (i % 2 === 0) bars.push({ x, w }); x += w })
  return (
    <svg viewBox={`0 0 ${total} ${height}`} preserveAspectRatio="none" className="w-full" style={{ height: `${height / 4}mm` }} aria-label={value}>
      <rect width={total} height={height} fill="#fff" />
      {bars.map((b, i) => <rect key={i} x={b.x} y={0} width={b.w} height={height} fill="#000" />)}
    </svg>
  )
}

export function Label({ sku, tape }: { sku: LabelSku; tape: '62' | '102' }) {
  return (
    <div className="s7-label bg-white text-black flex flex-col justify-between"
         style={{ width: `${tape === '62' ? 58 : 98}mm`, height: tape === '62' ? '29mm' : '40mm', padding: '1.5mm', fontFamily: 'system-ui' }}>
      <div className="flex justify-between items-start gap-2">
        <span className="font-semibold leading-tight" style={{ fontSize: tape === '62' ? '8pt' : '10pt' }}>{sku.name}</span>
        <span className="font-bold whitespace-nowrap" style={{ fontSize: tape === '62' ? '11pt' : '14pt' }}>{formatMXN(sku.shelf_price_cents, { round: (sku.shelf_price_cents ?? 0) % 100 === 0 })}</span>
      </div>
      <div>
        <Barcode value={sku.code} />
        <div className="flex justify-between" style={{ fontSize: '6.5pt' }}><span>{sku.code}</span><span>Sector Seven · IVA incluido</span></div>
      </div>
    </div>
  )
}
