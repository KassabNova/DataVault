// Privacy notice and loyalty terms with an acceptance checkbox (E2 R11.1).
// Texts come from Configuración → Lealtad.
import { useEffect, useState } from 'react'
import { api } from '../../services/api'

interface Terms { privacy: string; terms: string; version: string }

export function TermsNotice({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  const [t, setT] = useState<Terms | null>(null)
  const [open, setOpen] = useState<'privacy' | 'terms' | null>(null)
  useEffect(() => { api.get<Terms>('/public/loyalty/terms').then(r => setT(r.data)).catch(() => {}) }, [])
  return (
    <div className="text-sm text-gray-300 space-y-2">
      <label className="flex items-start gap-2">
        <input type="checkbox" required checked={checked} onChange={e => onChange(e.target.checked)} className="mt-1 accent-[#5d00ff]" />
        <span>Leí y acepto el{' '}
          <button type="button" onClick={() => setOpen(open === 'privacy' ? null : 'privacy')} className="text-s7-neon hover:text-white underline">aviso de privacidad</button>
          {' '}y los{' '}
          <button type="button" onClick={() => setOpen(open === 'terms' ? null : 'terms')} className="text-s7-neon hover:text-white underline">términos de puntos y crédito</button>.
        </span>
      </label>
      {open && t && (
        <div className="max-h-48 overflow-y-auto bg-s7-night border border-s7-line p-3 text-xs text-gray-300 whitespace-pre-line">
          {open === 'privacy' ? t.privacy : t.terms}
        </div>
      )}
    </div>
  )
}
