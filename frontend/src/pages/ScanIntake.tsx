import { useState, useRef } from 'react'
import { api } from '../services/api'
import { useToast } from '../components/Toast'
import { recognizeText } from '../services/ocr'

interface ScanResult {
  filename: string
  matches: { card_id: string; name: string; confidence: number; image_url: string | null }[]
  debug?: { method?: string; closest_match?: string; closest_distance?: number; top_distance?: number; size_bytes?: number; ocr_text?: string }
  timestamp: string
  confirmed?: boolean
  rejected?: boolean
}

const GAMES = [
  { id: '', label: 'All' }, { id: 'mtg', label: 'MTG' }, { id: 'pokemon', label: 'Pokémon' },
  { id: 'yugioh', label: 'YGO' }, { id: 'lorcana', label: 'Lorcana' },
  { id: 'onepiece', label: 'OP' }, { id: 'swu', label: 'SWU' },
  { id: 'fab', label: 'FaB' }, { id: 'riftbound', label: 'Riftbound' },
]

export default function ScanIntake() {
  const toast = useToast()
  const [sessionId, setSessionId] = useState<number | null>(null)
  const [gameFilter, setGameFilter] = useState('riftbound')
  const [condition, setCondition] = useState('NM')
  const [results, setResults] = useState<ScanResult[]>([])
  const [connected, setConnected] = useState(false)
  const ws = useRef<WebSocket | null>(null)

  const startSession = async () => {
    const { data } = await api.post('/scan-intake/sessions', { game_id: gameFilter || null, condition })
    setSessionId(data.session_id)
    setResults([])
    connectWS(data.session_id)
  }

  const connectWS = (sid: number) => {
    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const wsUrl = `${protocol}://${window.location.hostname}:8000/api/v1/scan-intake/ws/${sid}`
    const socket = new WebSocket(wsUrl)

    socket.onopen = () => { setConnected(true); toast('Scanner connected', 'info') }
    socket.onclose = () => { setConnected(false) }
    socket.onmessage = async (event) => {
      const data = JSON.parse(event.data)
      if (data.type === 'scan_result') {
        if (data.debug?.cropped_b64) {
          try {
            const blob = await fetch(`data:image/jpeg;base64,${data.debug.cropped_b64}`).then(r => r.blob())
            const ocrText = await recognizeText(blob)
            const lines = ocrText.split('\n').map((l: string) => l.trim()).filter((l: string) => l.length >= 3)

            data.debug.ocr_text = lines
              .filter((l: string) => {
                // Only show lines that look like real text (not gibberish)
                const alphaRatio = (l.match(/[a-zA-Z]/g) || []).length / l.length
                return alphaRatio > 0.5 && l.length >= 3
              })
              .slice(0, 5).join(' | ') || '(no readable text)'

            // Strategy 0: Look for collector number patterns
            // Riftbound: "OGN * 168/298" or "168/298"
            // MTG: "C0267" or "0271" with set code "EOE"
            const collectorMatch = ocrText.match(/(\d{1,3})\s*\/\s*(\d{2,3})/);
            const setCodeMatch = ocrText.match(/([A-Z]{3})\s*[\*\-·]\s*(\d{1,3})/);
            const mtgCollector = ocrText.match(/[CO]?(\d{3,4})\b/);
            const mtgSetCode = ocrText.match(/([A-Z]{3})\s*\+\s*EN/);

            if (collectorMatch || setCodeMatch || (mtgCollector && mtgSetCode)) {
              let searchQ = ''
              if (collectorMatch) {
                // Riftbound style: 168/298
                searchQ = `${collectorMatch[1]}/${collectorMatch[2]}`
              } else if (setCodeMatch) {
                // OGN-168 style
                searchQ = `${setCodeMatch[1]}-${setCodeMatch[2]}`
              } else if (mtgCollector && mtgSetCode) {
                // MTG style: set EOE, number 0267 → search as "267" in that set
                const num = mtgCollector[1].replace(/^0+/, '')  // strip leading zeros
                searchQ = num
              }

              if (searchQ) {
                const params: Record<string, string> = { q: searchQ, per_page: '5' }
                if (gameFilter) params.game = gameFilter

                // For collector number with slash
                if (collectorMatch) {
                  const fullNum = `${collectorMatch[1]}/${collectorMatch[2]}`
                  const resp2 = await api.get('/cards/search', { params: { ...params, q: fullNum } })
                  if (resp2.data.length === 1) {
                    data.matches = [{ card_id: resp2.data[0].id, name: resp2.data[0].name, image_url: resp2.data[0].image_url, confidence: 0.98, distance: 0 }]
                    data.debug.method = 'collector_number'
                  }
                }

                // For MTG: search by collector number in the detected set
                if (data.matches.length === 0 && mtgSetCode) {
                  const setCode = mtgSetCode[1].toLowerCase()
                  const num = (mtgCollector?.[1] || '').replace(/^0+/, '')
                  // Try to find card by set + number
                  const resp = await api.get('/cards/search', { params: { q: `${setCode}:${num}`, per_page: '3', game: gameFilter || '' } })
                  if (resp.data.length >= 1) {
                    data.matches = [{ card_id: resp.data[0].id, name: resp.data[0].name, image_url: resp.data[0].image_url, confidence: 0.98, distance: 0 }]
                    data.debug.method = 'collector_number'
                  }
                }

                if (data.matches.length === 0) {
                  const resp = await api.get('/cards/search', { params })
                  if (resp.data.length === 1) {
                    data.matches = [{ card_id: resp.data[0].id, name: resp.data[0].name, image_url: resp.data[0].image_url, confidence: 0.95, distance: 0 }]
                    data.debug.method = 'collector_number'
                  }
                }
              }
            }

            // Strategy: Search for known card names WITHIN the OCR text
            // This is the reverse approach — instead of searching DB with OCR text,
            // we check if any card name appears in the OCR output
            const params: Record<string, string> = { per_page: '5' }
            if (gameFilter) params.game = gameFilter

            // Try each line as a direct search — but ONLY accept if the DB result name
            // appears as a standalone phrase in the OCR text (not as part of rules text)
            for (const line of lines.slice(0, 10)) {
              if (data.matches.length > 0) break
              if (line.length < 3 || line.length > 35) continue

              // Skip obvious rules text
              const wordCount = line.split(' ').length
              if (wordCount > 5) continue

              const resp = await api.get('/cards/search', { params: { ...params, q: line } })
              for (const card of resp.data) {
                // Strict: card name must exactly match an OCR line (not substring)
                const cardNameLower = card.name.toLowerCase()
                const exactMatch = lines.some((l: string) => l.toLowerCase() === cardNameLower)
                if (exactMatch) {
                  data.matches = [{ card_id: card.id, name: card.name, image_url: card.image_url, confidence: 0.95, distance: 0 }]
                  data.debug.method = 'ocr_name_match'
                  break
                }
              }
            }

            // Fallback: show candidates but at LOW confidence (user must confirm)
            if (data.matches.length === 0 && lines.length > 0) {
              // Try the shortest lines first (more likely to be card names)
              const shortLines = [...lines].filter(l => l.length >= 3 && l.length <= 25 && l.split(' ').length <= 3).slice(0, 3)
              for (const line of shortLines) {
                if (data.matches.length > 0) break
                const resp = await api.get('/cards/search', { params: { ...params, q: line } })
                if (resp.data.length > 0) {
                  data.matches = resp.data.slice(0, 3).map((c: any) => ({ card_id: c.id, name: c.name, image_url: c.image_url, confidence: 0.5, distance: 0 }))
                  data.debug.method = 'ocr_candidates'
                }
              }
            }

            if (data.matches.length === 0) data.debug.method = 'no_match'
          } catch (e) { console.error('OCR failed:', e); data.debug.method = 'ocr_error' }
          delete data.debug.cropped_b64
        }
        setResults(prev => [data, ...prev])
      }
    }
    ws.current = socket
  }

  const endSession = async () => {
    if (ws.current) { ws.current.send(JSON.stringify({ action: 'end' })); ws.current.close() }
    if (sessionId) await api.post(`/scan-intake/sessions/${sessionId}/end`)
    setConnected(false)
    setSessionId(null)
    setResults([])
    toast('Session ended')
  }

  const confirmAll = async () => {
    if (!sessionId) return
    const items = results
      .filter(r => !r.rejected && r.matches.length > 0)
      .map(r => ({ card_id: r.matches[0].card_id, quantity: 1, condition }))

    // Group by card_id and sum quantities
    const grouped: Record<string, { card_id: string; quantity: number; condition: string }> = {}
    for (const item of items) {
      if (grouped[item.card_id]) grouped[item.card_id].quantity++
      else grouped[item.card_id] = { ...item }
    }

    const { data } = await api.post(`/scan-intake/sessions/${sessionId}/confirm`, {
      session_id: sessionId, items: Object.values(grouped),
    })
    toast(`✓ ${data.cards_added} cards added to inventory`)
    setSessionId(null)
    setResults([])
  }

  const toggleReject = (idx: number) => {
    setResults(prev => prev.map((r, i) => i === idx ? { ...r, rejected: !r.rejected } : r))
  }

  const matchedCount = results.filter(r => r.matches.length > 0 && !r.rejected).length
  const unmatchedCount = results.filter(r => r.matches.length === 0).length

  // Group results by card for summary
  const summary: Record<string, { name: string; count: number; image_url: string | null }> = {}
  for (const r of results) {
    if (r.matches.length > 0 && !r.rejected) {
      const m = r.matches[0]
      if (summary[m.card_id]) summary[m.card_id].count++
      else summary[m.card_id] = { name: m.name, count: 1, image_url: m.image_url }
    }
  }

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">📠 Scanner Intake</h1>

      {!sessionId ? (
        <div className="max-w-md">
          <p className="text-sm text-gray-500 mb-4">Start a session, then feed cards through your scanner. Images dropped in the watch folder will be matched automatically.</p>

          <div className="space-y-3 mb-4">
            <div>
              <label className="text-xs text-gray-500 block mb-1">Game filter</label>
              <div className="flex gap-1 flex-wrap">
                {GAMES.map(g => (
                  <button key={g.id} onClick={() => setGameFilter(g.id)} className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${gameFilter === g.id ? 'bg-indigo-600 text-white' : 'bg-gray-100 dark:bg-gray-700'}`}>{g.label}</button>
                ))}
              </div>
            </div>
            <div>
              <label className="text-xs text-gray-500 block mb-1">Default condition</label>
              <select value={condition} onChange={e => setCondition(e.target.value)} className="border dark:border-gray-700 dark:bg-gray-800 rounded px-3 py-1.5 text-sm">
                {['NM','LP','MP','HP','DMG'].map(c => <option key={c}>{c}</option>)}
              </select>
            </div>
          </div>

          <button onClick={startSession} className="bg-green-600 text-white px-6 py-2.5 rounded font-medium hover:bg-green-700 w-full">
            ▶ Start Session
          </button>
        </div>
      ) : (
        <div className="flex gap-6">
          {/* Left: live results */}
          <div className="flex-1">
            <div className="flex items-center gap-3 mb-4">
              <span className={`w-3 h-3 rounded-full ${connected ? 'bg-green-500 animate-pulse' : 'bg-gray-400'}`} />
              <span className="text-sm font-medium">{connected ? 'Listening...' : 'Disconnected'}</span>
              <span className="text-xs text-gray-400 ml-auto">Drop images in: <code className="bg-gray-100 dark:bg-gray-800 px-1 rounded">data/scans/incoming/</code></span>
            </div>

            <div className="space-y-2 max-h-[60vh] overflow-y-auto">
              {results.length === 0 && (
                <p className="text-gray-400 text-center py-12">Waiting for scans... Feed cards through your scanner.</p>
              )}
              {results.map((r, idx) => (
                <div key={idx} className={`flex items-center gap-3 border dark:border-gray-700 rounded p-2 ${r.rejected ? 'opacity-40' : ''}`}>
                  {r.matches[0]?.image_url && <img src={r.matches[0].image_url} className="w-10 h-auto rounded" />}
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium truncate">
                      {r.matches.length > 0 ? r.matches[0].name : <span className="text-red-500">❌ No match</span>}
                    </div>
                    <div className="text-[10px] text-gray-400">
                      {r.filename} · {r.matches[0] ? `${(r.matches[0].confidence * 100).toFixed(0)}%` : ''}
                      {r.debug?.method && <span className="text-blue-500">via {r.debug.method}</span>}
                      {r.debug?.ocr_text && <span className="ml-1 text-gray-300 truncate block max-w-xs">OCR: "{r.debug.ocr_text}"</span>}
                      {r.debug && !r.matches.length && (
                        <span className="ml-1 text-amber-500">
                          closest: {r.debug.closest_match} (dist: {r.debug.closest_distance}) · {r.debug.size_bytes ? `${Math.round(r.debug.size_bytes/1024)}KB` : ''}
                        </span>
                      )}
                    </div>
                  </div>
                  <button onClick={() => toggleReject(idx)} className={`text-xs px-2 py-1 rounded ${r.rejected ? 'bg-gray-200 dark:bg-gray-700' : 'text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20'}`}>
                    {r.rejected ? 'Undo' : '✕'}
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Right: summary + actions */}
          <div className="w-72 bg-white dark:bg-gray-800 rounded shadow p-4 h-fit sticky top-4">
            <h3 className="font-bold mb-3">Session Summary</h3>
            <div className="grid grid-cols-2 gap-2 text-center mb-4">
              <div className="bg-green-50 dark:bg-green-900/20 rounded p-2"><div className="text-xl font-bold text-green-600">{matchedCount}</div><div className="text-[10px] text-gray-500">Matched</div></div>
              <div className="bg-red-50 dark:bg-red-900/20 rounded p-2"><div className="text-xl font-bold text-red-500">{unmatchedCount}</div><div className="text-[10px] text-gray-500">Unmatched</div></div>
            </div>

            {Object.keys(summary).length > 0 && (
              <div className="mb-4 max-h-48 overflow-y-auto space-y-1">
                <h4 className="text-xs text-gray-400 mb-1">Cards to add:</h4>
                {Object.entries(summary).map(([id, s]) => (
                  <div key={id} className="flex justify-between text-xs">
                    <span className="truncate">{s.name}</span>
                    <span className="font-medium ml-2">×{s.count}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="space-y-2">
              <button onClick={confirmAll} disabled={matchedCount === 0} className="w-full bg-indigo-600 text-white py-2 rounded font-medium hover:bg-indigo-700 disabled:opacity-40">
                ✓ Add {matchedCount} cards to inventory
              </button>
              <button onClick={endSession} className="w-full border dark:border-gray-700 py-2 rounded text-sm hover:bg-gray-50 dark:hover:bg-gray-700">
                End Session
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
