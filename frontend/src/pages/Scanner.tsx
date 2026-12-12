import { useRef, useState, useCallback, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../services/api'
import { playScanMatch } from '../services/sound'
import { useToast } from '../components/Toast'
import { recognizeText, extractCardName } from '../services/ocr'

interface Match {
  card_id: string; confidence: number; name: string; image_url: string | null; set_id: string; distance: number
  source: 'ocr' | 'phash'
}

type CameraState = 'idle' | 'starting' | 'live' | 'error'

// Standard TCG card is 63 × 88 mm.
const CARD_ASPECT = 63 / 88
// The guide box is this fraction of the frame height.
const GUIDE_HEIGHT = 0.88
// Batch mode auto-adds only an image match that is both confident and clearly
// ahead of the runner-up. The current pHash index returns ~0.9 for unrelated
// cards with a 0.01-0.03 lead, so this effectively requires a click until the
// matcher is replaced. OCR text search has no real confidence, so it never auto-adds.
const BATCH_MIN_CONFIDENCE = 0.95
const BATCH_MIN_LEAD = 0.05
const AUTO_INTERVAL_MS = 1500

const GAMES = [
  { id: '', label: 'All' }, { id: 'mtg', label: 'MTG' }, { id: 'pokemon', label: 'Pokémon' },
  { id: 'yugioh', label: 'YGO' }, { id: 'lorcana', label: 'Lorcana' }, { id: 'onepiece', label: 'OP' },
  { id: 'swu', label: 'SWU' }, { id: 'fab', label: 'FaB' }, { id: 'riftbound', label: 'Riftbound' },
]

function cameraErrorMessage(err: unknown, t: (k: string) => string): string {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) return t('scanner.err_insecure')
  const name = (err as DOMException)?.name
  if (name === 'NotAllowedError') return t('scanner.err_denied')
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return t('scanner.err_no_camera')
  if (name === 'NotReadableError') return t('scanner.err_busy')
  return `${t('scanner.err_generic')} (${name || String(err)})`
}

export default function Scanner() {
  const { t } = useTranslation()
  const toast = useToast()
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const scanningRef = useRef(false)
  const [camera, setCamera] = useState<CameraState>('idle')
  const [cameraError, setCameraError] = useState('')
  const [matches, setMatches] = useState<Match[]>([])
  const [scanning, setScanning] = useState(false)
  const [session, setSession] = useState<Match[]>([])
  const [autoMode, setAutoMode] = useState(false)
  const [batchMode, setBatchMode] = useState(false)
  const [gameFilter, setGameFilter] = useState('')
  const [lastCrop, setLastCrop] = useState<string | null>(null)

  const stopCamera = useCallback(() => {
    streamRef.current?.getTracks().forEach(tr => tr.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
    setAutoMode(false)
    setCamera('idle')
  }, [])

  // Release the camera when leaving the page.
  useEffect(() => () => { streamRef.current?.getTracks().forEach(tr => tr.stop()) }, [])

  const startCamera = async () => {
    setCameraError('')
    setCamera('starting')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      })
      streamRef.current = stream
      const video = videoRef.current!
      video.srcObject = stream
      await video.play()
      setCamera('live')
    } catch (err) {
      setCameraError(cameraErrorMessage(err, t))
      setCamera('error')
    }
  }

  /** Crop the region under the on-screen guide, in video pixel coordinates.
   * The guide is centred in the frame, and the video is shown with object-contain
   * in a box of the same aspect ratio, so the mapping is the same fraction of the
   * video's real size (works for landscape webcams and portrait phone cameras). */
  const cropGuide = (video: HTMLVideoElement, canvas: HTMLCanvasElement) => {
    const vw = video.videoWidth, vh = video.videoHeight
    let cropH = Math.round(vh * GUIDE_HEIGHT)
    let cropW = Math.round(cropH * CARD_ASPECT)
    if (cropW > vw * 0.95) { cropW = Math.round(vw * 0.95); cropH = Math.round(cropW / CARD_ASPECT) }
    canvas.width = cropW
    canvas.height = cropH
    canvas.getContext('2d')!.drawImage(video, (vw - cropW) / 2, (vh - cropH) / 2, cropW, cropH, 0, 0, cropW, cropH)
  }

  const addToInventory = useCallback(async (match: Match) => {
    try {
      await api.post('/inventory', { card_id: match.card_id, quantity: 1, condition: 'NM' })
      setSession(s => [match, ...s])
      toast(`✓ ${match.name}`)
    } catch {
      toast(t('scanner.add_failed'), 'error')
    }
  }, [toast, t])

  const capture = useCallback(async () => {
    const video = videoRef.current, canvas = canvasRef.current
    if (!video || !canvas || scanningRef.current || !video.videoWidth) return
    scanningRef.current = true
    setScanning(true)
    setMatches([])
    cropGuide(video, canvas)
    setLastCrop(canvas.toDataURL('image/jpeg', 0.6))

    const blob = await new Promise<Blob | null>(res => canvas.toBlob(res, 'image/jpeg', 0.9))
    let results: Match[] = []
    if (blob) {
      // 1. Image match (pHash). Has a real distance-based confidence.
      try {
        const form = new FormData()
        form.append('image', blob, 'capture.jpg')
        const { data } = await api.post('/scan/match', form, { params: gameFilter ? { game_id: gameFilter } : {} })
        results = (data.matches || []).map((m: Match) => ({ ...m, source: 'phash' as const }))
      } catch { /* fall through to OCR */ }

      // 2. OCR text search when the image match found nothing.
      if (results.length === 0) {
        try {
          const candidates = extractCardName(await recognizeText(blob))
          for (const q of candidates) {
            const { data } = await api.get('/cards/search', { params: { q, per_page: 5, ...(gameFilter ? { game: gameFilter } : {}) } })
            if (data.length > 0) {
              results = data.map((c: any) => ({
                card_id: c.id, name: c.name, image_url: c.image_url, set_id: c.set_id,
                confidence: 0, distance: -1, source: 'ocr' as const,
              }))
              break
            }
          }
        } catch { /* no OCR result */ }
      }
    }

    setMatches(results)
    if (results.length > 0) {
      playScanMatch()
      const best = results[0]
      const lead = best.confidence - (results[1]?.confidence ?? 0)
      if (batchMode && best.source === 'phash' && best.confidence >= BATCH_MIN_CONFIDENCE && lead >= BATCH_MIN_LEAD) await addToInventory(best)
    } else if (!autoMode) {
      toast(t('scanner.no_match'), 'info')
    }
    scanningRef.current = false
    setScanning(false)
  }, [batchMode, autoMode, gameFilter, addToInventory, toast, t])

  // Auto mode: wait for each scan to finish, then schedule the next one,
  // so slow OCR runs never overlap.
  useEffect(() => {
    if (!autoMode || camera !== 'live' || scanning) return
    const id = setTimeout(capture, AUTO_INTERVAL_MS)
    return () => clearTimeout(id)
  }, [autoMode, camera, scanning, capture])

  const live = camera === 'live'

  return (
    <div className="p-4 md:p-6 flex flex-col lg:flex-row gap-4 lg:items-start">
      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
          <h1 className="text-xl md:text-2xl font-bold">{t('scanner.title')}</h1>
          <div className="flex gap-2">
            <button onClick={() => setAutoMode(a => !a)} disabled={!live}
              className={`px-3 py-1 rounded text-xs font-medium disabled:opacity-40 ${autoMode ? 'bg-green-600 text-white' : 'bg-gray-200 dark:bg-gray-700'}`}>
              ⏱ Auto
            </button>
            <button onClick={() => setBatchMode(b => !b)}
              className={`px-3 py-1 rounded text-xs font-medium ${batchMode ? 'bg-amber-600 text-white' : 'bg-gray-200 dark:bg-gray-700'}`}>
              ⚡ Batch
            </button>
            {live && (
              <button onClick={stopCamera} className="px-3 py-1 rounded text-xs font-medium bg-gray-200 dark:bg-gray-700">
                ■ {t('scanner.stop_camera')}
              </button>
            )}
          </div>
        </div>

        <div className="flex gap-1 mb-3 flex-wrap">
          {GAMES.map(g => (
            <button key={g.id} onClick={() => setGameFilter(g.id)}
              className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${gameFilter === g.id ? 'bg-indigo-600 text-white' : 'bg-gray-200 dark:bg-gray-700'}`}>
              {g.label}
            </button>
          ))}
        </div>

        {/* Fixed 16:9 frame, capped to the viewport height so the capture button stays on screen. */}
        <div className="relative bg-black rounded overflow-hidden aspect-video w-full max-w-[min(100%,calc((100vh-16rem)*16/9))]">
          <video ref={videoRef} className={`absolute inset-0 w-full h-full object-contain ${live ? '' : 'invisible'}`} playsInline muted />
          <canvas ref={canvasRef} className="hidden" />

          {live && (
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
              <div className="relative border-2 border-dashed border-indigo-400/80 rounded-lg"
                style={{ height: `${GUIDE_HEIGHT * 100}%`, aspectRatio: `${CARD_ASPECT}` }}>
                <span className="absolute bottom-1 left-1/2 -translate-x-1/2 text-[10px] text-indigo-200 bg-black/50 px-1.5 rounded whitespace-nowrap">
                  {t('scanner.align_hint')}
                </span>
              </div>
            </div>
          )}

          {!live && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-gray-900 p-4 text-center">
              <button onClick={startCamera} disabled={camera === 'starting'}
                className="bg-indigo-600 text-white px-5 py-3 rounded-lg hover:bg-indigo-700 disabled:opacity-60">
                📷 {camera === 'starting' ? t('scanner.starting') : t('scanner.start_camera')}
              </button>
              {cameraError && <p className="text-xs text-red-300 max-w-sm">{cameraError}</p>}
            </div>
          )}

          {autoMode && live && <div className="absolute top-2 right-2 bg-green-600 text-white text-[10px] px-2 py-0.5 rounded animate-pulse">AUTO</div>}
          {batchMode && <div className="absolute top-2 left-2 bg-amber-600 text-white text-[10px] px-2 py-0.5 rounded">BATCH</div>}
        </div>

        {live && !autoMode && (
          <button onClick={capture} disabled={scanning}
            className="mt-3 bg-green-600 text-white px-6 py-2.5 rounded font-medium hover:bg-green-700 disabled:opacity-50 w-full max-w-[min(100%,calc((100vh-16rem)*16/9))]">
            {scanning ? t('scanner.scanning') : t('scanner.capture')}
          </button>
        )}
        {batchMode && <p className="text-[10px] text-amber-600 mt-2">{t('scanner.batch_hint')}</p>}

        {(matches.length > 0 || lastCrop) && (
          <div className="mt-3 flex gap-3 max-w-xl">
            {lastCrop && (
              <div className="shrink-0 text-center">
                <img src={lastCrop} alt="" className="w-20 rounded border dark:border-gray-700" />
                <div className="text-[10px] text-gray-400 mt-0.5">{t('scanner.captured')}</div>
              </div>
            )}
            <div className="flex-1 min-w-0">
              {matches.length > 0 && <h3 className="font-bold mb-2 text-sm">{t('scanner.results')}</h3>}
              <div className="space-y-1">
                {matches.map(m => (
                  <div key={m.card_id} className="flex items-center gap-2 border dark:border-gray-700 rounded p-2">
                    {m.image_url && <img src={m.image_url} alt="" className="w-10 rounded" />}
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-medium truncate">{m.name}</div>
                      <div className="text-[10px] text-gray-400">
                        {m.set_id} · {m.source === 'phash' ? `${(m.confidence * 100).toFixed(0)}%` : t('scanner.text_match')}
                      </div>
                    </div>
                    <button onClick={() => addToInventory(m)} className="bg-indigo-600 text-white px-2 py-1 rounded text-xs hover:bg-indigo-700">+</button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="w-full lg:w-56 shrink-0 bg-white dark:bg-gray-800 rounded shadow p-3">
        <h3 className="font-bold text-sm mb-2">{t('scanner.session')} ({session.length})</h3>
        <div className="space-y-1 overflow-y-auto max-h-[50vh] lg:max-h-[70vh]">
          {session.length === 0 && <p className="text-gray-400 text-xs">{t('scanner.empty_session')}</p>}
          {session.map((m, i) => (
            <div key={i} className="flex items-center gap-1.5 text-xs border-b dark:border-gray-700 pb-1">
              {m.image_url && <img src={m.image_url} alt="" className="w-5 rounded" />}
              <span className="truncate">{m.name}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
