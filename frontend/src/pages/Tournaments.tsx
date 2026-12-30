import { useState, useEffect } from 'react'
import { api } from '../services/api'
import { useToast } from '../components/Toast'
import { useGames } from '../services/games'

interface Tournament { id: number; name: string; game_id: string; format: string | null; status: string; max_players: number | null; entry_fee_cents: number; current_round: number }
interface Player { id: number; name: string; wins: number; losses: number; draws: number; dropped: boolean; status?: string }
interface Pairing { p1_id: number; p1_name: string; p2_id: number | null; p2_name: string; reported?: boolean; result?: { p1_wins: number; p2_wins: number; draw: boolean } }

export default function Tournaments() {
  const games = useGames()
  const toast = useToast()
  const [tournaments, setTournaments] = useState<Tournament[]>([])
  const [selected, setSelected] = useState<any>(null)
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', game_id: 'mtg', format: 'standard', max_players: 8, entry_fee_cents: 0 })
  const [playerName, setPlayerName] = useState('')
  const [viewRound, setViewRound] = useState(0)

  useEffect(() => { fetchList() }, [])

  const fetchList = async () => {
    const { data } = await api.get('/tournaments')
    setTournaments(data)
  }

  const fetchDetail = async (id: number) => {
    const { data } = await api.get(`/tournaments/${id}`)
    setSelected(data)
    setViewRound(data.current_round)
  }

  const create = async () => {
    await api.post('/tournaments', form)
    setShowCreate(false)
    fetchList()
    toast('Tournament created')
  }

  const registerPlayer = async () => {
    if (!playerName.trim() || !selected) return
    await api.post(`/tournaments/${selected.id}/players`, { name: playerName })
    setPlayerName('')
    fetchDetail(selected.id)
  }

  const startTournament = async () => {
    const { data } = await api.post(`/tournaments/${selected.id}/start`)
    fetchDetail(selected.id)
    toast(`Round ${data.round} started`)
  }

  const nextRound = async () => {
    const { data } = await api.post(`/tournaments/${selected.id}/next-round`)
    fetchDetail(selected.id)
    toast(`Round ${data.round} started`)
  }

  const submitResult = async (p1_id: number, p2_id: number, winner: 'p1' | 'p2' | 'draw') => {
    try {
      await api.post(`/tournaments/${selected.id}/results`, {
        p1_id, p2_id,
        p1_wins: winner === 'p1' ? 1 : 0,
        p2_wins: winner === 'p2' ? 1 : 0,
        draw: winner === 'draw',
      })
      fetchDetail(selected.id)
    } catch (e: any) {
      toast(e.response?.data?.detail || 'Error', 'error')
    }
  }

  const undoResult = async (p1_id: number, p2_id: number) => {
    try {
      await api.post(`/tournaments/${selected.id}/results/undo`, { p1_id, p2_id, p1_wins: 0, p2_wins: 0 })
      fetchDetail(selected.id)
      toast('Result undone — select new winner')
    } catch (e: any) {
      toast(e.response?.data?.detail || 'Error', 'error')
    }
  }

  const completeTournament = async () => {
    await api.post(`/tournaments/${selected.id}/complete`)
    fetchDetail(selected.id)
    toast('Tournament completed!')
  }

  if (selected) {
    const players: Player[] = selected.players || []
    const rounds: { round: number; pairings: Pairing[] }[] = selected.rounds || []
    const activeRound = viewRound || selected.current_round
    const currentPairings = rounds.find(r => r.round === activeRound)?.pairings || []
    const allReported = currentPairings.every(p => p.reported || !p.p2_id)
    const isCurrentRound = activeRound === selected.current_round

    return (
      <div className="p-6">
        <button onClick={() => setSelected(null)} className="text-indigo-600 text-sm mb-4 hover:underline">← Back to list</button>
        <div className="flex items-center gap-3 mb-4">
          <h1 className="text-2xl font-bold">{selected.name}</h1>
          <span className={`px-2 py-0.5 rounded text-xs font-medium ${selected.status === 'registration' ? 'bg-blue-100 text-blue-800' : selected.status === 'in_progress' ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-600'}`}>{selected.status}</span>
        </div>
        <p className="text-sm text-gray-500 mb-6">{selected.game_id} · {selected.format || 'open'} · Round {selected.current_round} · Fee: ${(selected.entry_fee_cents / 100).toFixed(2)}</p>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Players / Standings */}
          <div className="bg-white dark:bg-gray-800 rounded shadow p-4">
            <h2 className="font-bold mb-3">Players ({players.length}{selected.max_players ? `/${selected.max_players}` : ''})</h2>
            {selected.status === 'registration' && (
              <div className="flex gap-2 mb-3">
                <input value={playerName} onChange={e => setPlayerName(e.target.value)} onKeyDown={e => e.key === 'Enter' && registerPlayer()} placeholder="Player name..." className="border dark:border-gray-700 dark:bg-gray-900 rounded px-3 py-1.5 text-sm flex-1" />
                <button onClick={registerPlayer} className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm">Add</button>
              </div>
            )}
            <table className="w-full text-sm">
              <thead className="text-left text-gray-500"><tr><th className="pb-1">#</th><th className="pb-1">Name</th><th className="pb-1">W</th><th className="pb-1">L</th><th className="pb-1">D</th></tr></thead>
              <tbody>
                {players.sort((a, b) => b.wins - a.wins || a.losses - b.losses).map((p, i) => (
                  <tr key={p.id} className="border-t dark:border-gray-700">
                    <td className="py-1 text-gray-400">{i + 1}</td>
                    <td className="py-1 font-medium">{p.name}
                      {p.status === 'registered' && <><span className="ml-2 text-xs text-amber-500">en línea · sin check-in</span>
                        <button onClick={async () => { await api.post(`/tournaments/${selected.id}/players/${p.id}/check-in`); fetchDetail(selected.id) }} className="ml-2 text-xs text-indigo-500 hover:underline">Check-in</button></>}
                      {p.status === 'waitlist' && <span className="ml-2 text-xs text-gray-500">lista de espera</span>}
                      {p.status === 'cancelled' && <span className="ml-2 text-xs text-gray-500 line-through">canceló</span>}
                    </td>
                    <td className="py-1 text-green-600">{p.wins}</td>
                    <td className="py-1 text-red-500">{p.losses}</td>
                    <td className="py-1 text-gray-400">{p.draws}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pairings */}
          <div className="bg-white dark:bg-gray-800 rounded shadow p-4">
            {/* Round tabs */}
            {rounds.length > 0 && (
              <div className="flex gap-1 mb-3">
                {rounds.map(r => (
                  <button key={r.round} onClick={() => setViewRound(r.round)} className={`px-3 py-1 rounded text-xs font-medium ${activeRound === r.round ? 'bg-indigo-600 text-white' : 'bg-gray-100 dark:bg-gray-700'}`}>
                    R{r.round}
                  </button>
                ))}
              </div>
            )}
            <h2 className="font-bold mb-3">Round {viewRound} Pairings</h2>

            {currentPairings.length === 0 && selected.status === 'registration' && (
              <div className="text-center py-8">
                <p className="text-gray-400 mb-3">Ready to start?</p>
                <button onClick={startTournament} disabled={players.length < 2} className="bg-green-600 text-white px-6 py-2 rounded hover:bg-green-700 disabled:opacity-40">▶ Start Tournament</button>
              </div>
            )}

            {currentPairings.map((p, i) => (
              <div key={i} className={`border dark:border-gray-700 rounded p-3 mb-2 ${p.reported ? 'bg-gray-50 dark:bg-gray-750' : ''}`}>
                <div className="flex items-center justify-between">
                  <span className={`font-medium ${p.result && !p.result.draw && p.result.p1_wins > p.result.p2_wins ? 'text-green-600' : ''}`}>{p.p1_name}</span>
                  <span className="text-xs text-gray-400">vs</span>
                  <span className={`font-medium ${p.result && !p.result.draw && p.result.p2_wins > p.result.p1_wins ? 'text-green-600' : ''}`}>{p.p2_name}</span>
                </div>
                {p.reported && p.result && (
                  <div className="flex items-center justify-center gap-2 mt-1">
                    <span className="text-xs text-gray-500">
                      {p.result.draw ? '🤝 Draw' : p.result.p1_wins > p.result.p2_wins ? `✓ ${p.p1_name} wins` : `✓ ${p.p2_name} wins`}
                    </span>
                    {isCurrentRound && selected.status === 'in_progress' && (
                      <button onClick={() => undoResult(p.p1_id, p.p2_id!)} className="text-[10px] text-indigo-600 hover:underline">edit</button>
                    )}
                  </div>
                )}
                {!p.reported && p.p2_id && isCurrentRound && selected.status === 'in_progress' && (
                  <div className="flex gap-1 mt-2 justify-center">
                    <button onClick={() => submitResult(p.p1_id, p.p2_id!, 'p1')} className="text-[10px] bg-green-100 dark:bg-green-900/30 px-2 py-0.5 rounded hover:bg-green-200">{p.p1_name} wins</button>
                    <button onClick={() => submitResult(p.p1_id, p.p2_id!, 'draw')} className="text-[10px] bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded hover:bg-gray-200">Draw</button>
                    <button onClick={() => submitResult(p.p1_id, p.p2_id!, 'p2')} className="text-[10px] bg-green-100 dark:bg-green-900/30 px-2 py-0.5 rounded hover:bg-green-200">{p.p2_name} wins</button>
                  </div>
                )}
              </div>
            ))}

            {selected.status === 'in_progress' && isCurrentRound && (
              <div className="flex gap-2 mt-4">
                <button onClick={nextRound} disabled={!allReported} className="bg-indigo-600 text-white px-4 py-1.5 rounded text-sm hover:bg-indigo-700 disabled:opacity-40" title={!allReported ? 'Submit all results first' : ''}>
                  Next Round {!allReported && `(${currentPairings.filter(p => !p.reported && p.p2_id).length} pending)`}
                </button>
                <button onClick={completeTournament} className="border dark:border-gray-700 px-4 py-1.5 rounded text-sm hover:bg-gray-50 dark:hover:bg-gray-700">End Tournament</button>
              </div>
            )}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold">🏆 Torneos</h1>
        <button onClick={() => setShowCreate(true)} className="bg-indigo-600 text-white px-4 py-2 rounded text-sm hover:bg-indigo-700">+ New Tournament</button>
      </div>

      {/* Tournament list */}
      <div className="space-y-2">
        {tournaments.length === 0 && <p className="text-gray-400 text-center py-12">No tournaments yet</p>}
        {tournaments.map(t => (
          <button key={t.id} onClick={() => fetchDetail(t.id)} className="w-full flex items-center justify-between bg-white dark:bg-gray-800 rounded shadow-sm p-4 hover:shadow-md transition text-left">
            <div>
              <span className="font-medium">{t.name}</span>
              <span className={`ml-2 px-2 py-0.5 rounded text-[10px] font-medium ${t.status === 'registration' ? 'bg-blue-100 text-blue-800' : t.status === 'in_progress' ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-600'}`}>{t.status}</span>
            </div>
            <div className="text-sm text-gray-400">{t.game_id} · {t.format} · R{t.current_round}</div>
          </button>
        ))}
      </div>

      {/* Create modal */}
      {showCreate && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={() => setShowCreate(false)}>
          <div className="bg-white dark:bg-gray-800 rounded-lg shadow-xl p-6 w-full max-w-sm" onClick={e => e.stopPropagation()}>
            <h2 className="font-bold mb-4">New Tournament</h2>
            <div className="space-y-3">
              <input placeholder="Tournament name" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} className="border dark:border-gray-700 dark:bg-gray-900 rounded w-full px-3 py-2 text-sm" />
              <select value={form.game_id} onChange={e => setForm(f => ({ ...f, game_id: e.target.value }))} className="border dark:border-gray-700 dark:bg-gray-900 rounded w-full px-3 py-2 text-sm">
                {games.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
              <input placeholder="Format (e.g., standard, modern)" value={form.format} onChange={e => setForm(f => ({ ...f, format: e.target.value }))} className="border dark:border-gray-700 dark:bg-gray-900 rounded w-full px-3 py-2 text-sm" />
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-xs text-gray-500">Max players</label>
                  <input type="number" value={form.max_players} onChange={e => setForm(f => ({ ...f, max_players: +e.target.value }))} className="border dark:border-gray-700 dark:bg-gray-900 rounded w-full px-3 py-1.5 text-sm" />
                </div>
                <div>
                  <label className="text-xs text-gray-500">Entry fee (MXN)</label>
                  <input type="number" value={form.entry_fee_cents / 100} onChange={e => setForm(f => ({ ...f, entry_fee_cents: Math.round(+e.target.value * 100) }))} className="border dark:border-gray-700 dark:bg-gray-900 rounded w-full px-3 py-1.5 text-sm" />
                </div>
              </div>
              <button onClick={create} disabled={!form.name} className="w-full bg-indigo-600 text-white py-2 rounded hover:bg-indigo-700 disabled:opacity-40">Create Tournament</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
