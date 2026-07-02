import { useState, useRef } from 'react'
import { api } from '../services/api'
import { useToast } from '../components/Toast'

interface ScanResult {
  filename: string
  matches: { card_id: string; name: string; confidence: number; image_url: string | null }[]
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
    socket.onmessage = (event) => {
      const data = JSON.parse(event.data)
      if (data.type === 'scan_result') {
        setResults(prev => [data, ...prev])
      }
    }
    ws.current = socket
  }

  const endSession = async () => {
    if (ws.current) { ws.current.send(JSON.stringify({ action: 'end' })); ws.current.close() }
    if (sessionId) await api.post(`/scan-intake/sessions/${sessionId}/end`)
    setConnected(false)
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
