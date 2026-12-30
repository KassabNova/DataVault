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

/** Drawer / stack / binder label (E5 R8.4): the furniture name large, the internal code and its barcode. */
export function LocationLabel({ code, label, sub, tape }: { code: string; label: string | null; sub?: string | null; tape: '62' | '102' }) {
  return (
    <div className="s7-label bg-white text-black flex flex-col justify-between"
         style={{ width: `${tape === '62' ? 58 : 98}mm`, height: tape === '62' ? '29mm' : '40mm', padding: '1.5mm', fontFamily: 'system-ui' }}>
      <div className="flex justify-between items-start gap-2">
        <span className="font-bold leading-tight" style={{ fontSize: tape === '62' ? '12pt' : '16pt' }}>{label || code}</span>
        <span className="font-mono font-bold whitespace-nowrap" style={{ fontSize: tape === '62' ? '11pt' : '14pt' }}>{code}</span>
      </div>
      <div>
        <Barcode value={code} />
        <div className="flex justify-between" style={{ fontSize: '6.5pt' }}><span>{sub ?? ''}</span><span>Sector Seven</span></div>
      </div>
    </div>
  )
}

/** Card label without a price (E5): the barcode is the SKU code, so the till always charges the current price. */
export function CardLabel({ code, name, tape }: { code: string; name: string; tape: '62' | '102' }) {
  return (
    <div className="s7-label bg-white text-black flex flex-col justify-between"
         style={{ width: `${tape === '62' ? 58 : 98}mm`, height: tape === '62' ? '20mm' : '29mm', padding: '1.5mm', fontFamily: 'system-ui' }}>
      <span className="font-semibold leading-tight line-clamp-2" style={{ fontSize: tape === '62' ? '7.5pt' : '9pt' }}>{name}</span>
      <div>
        <Barcode value={code} height={32} />
        <div className="flex justify-between" style={{ fontSize: '6pt' }}><span>{code}</span><span>Precio en caja</span></div>
      </div>
    </div>
  )
}
