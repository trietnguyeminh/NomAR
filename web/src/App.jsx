import { useEffect, useRef, useState } from 'react'
import './App.css'
import ResultView from './ResultView.jsx'
import LiveAR from './LiveAR.jsx'
import { HUONG_OPTIONS, fetchJson, normalizeBase, postFrame } from './lib/api.js'
import {
  cameraSupport, captureFrame, explainCameraError, frameFromFile, startStream, stopStream,
} from './lib/camera.js'

// URL mặc định lấy từ biến môi trường build (không commit URL tunnel). Xem web/.env.example.
const DEFAULT_API = import.meta.env.VITE_NOMAR_SAME_ORIGIN === '1' ? window.location.origin : (import.meta.env.VITE_DEFAULT_API_URL ?? '')
const DEFAULT_PROFILE = ['baseline', 'plaque', 'book'].includes(import.meta.env.VITE_NOMAR_DEFAULT_PROFILE) ? import.meta.env.VITE_NOMAR_DEFAULT_PROFILE : 'baseline'
const MAX_SIDE_OPTIONS = [640, 960, 1280, 0] // 0 = giữ kích thước gốc

function makeFrame(cap, source, id) {
  return {
    id, source, url: URL.createObjectURL(cap.blob), blob: cap.blob, w: cap.w, h: cap.h,
    sourceW: cap.sourceW, sourceH: cap.sourceH, takenAt: new Date(),
  }
}

export default function App() {
  const [apiUrl, setApiUrl] = useState(DEFAULT_API)
  const [mode, setMode] = useState('snapshot')   // 'snapshot' (ổn định, baseline) | 'live' (P1 thử nghiệm)
  const [serverInfo, setServerInfo] = useState(null)
  const [huong, setHuong] = useState('phai_sang_trai')
  const [profile, setProfile] = useState(DEFAULT_PROFILE)
  const [maxSide, setMaxSide] = useState(0)
  const [facing, setFacing] = useState('environment')
  const [cam, setCam] = useState({ state: 'off', message: '' })
  const [permission, setPermission] = useState('không rõ')
  const [frame, setFrame] = useState(null)
  const [pendingFile, setPendingFile] = useState(null)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [hideNonHan, setHideNonHan] = useState(false)
  const [showLabels, setShowLabels] = useState(true)
  const [showPinyin, setShowPinyin] = useState(true)

  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const busyRef = useRef(false)
  const abortRef = useRef(null)
  const seqRef = useRef(0)
  const frameUrlRef = useRef(null)

  const base = normalizeBase(apiUrl)
  const live = cam.state === 'live'

  // Giải phóng camera khi rời trang / unmount (MediaStreamTrack.stop()).
  useEffect(() => {
    const release = () => stopStream(streamRef.current)
    window.addEventListener('pagehide', release)
    return () => {
      window.removeEventListener('pagehide', release)
      release()
      if (frameUrlRef.current) URL.revokeObjectURL(frameUrlRef.current)
    }
  }, [])

  // Trạng thái quyền camera (nếu trình duyệt hỗ trợ Permissions API cho 'camera').
  useEffect(() => {
    let status
    const update = () => setPermission(status.state)
    navigator.permissions?.query({ name: 'camera' }).then((s) => {
      status = s
      update()
      s.onchange = update
    }).catch(() => {})
    return () => { if (status) status.onchange = null }
  }, [])

  function replaceFrame(next) {
    if (frameUrlRef.current) URL.revokeObjectURL(frameUrlRef.current)
    frameUrlRef.current = next ? next.url : null
    setFrame(next)
    setResult(null)
  }

  function stopCamera() {
    stopStream(streamRef.current)
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
    setCam({ state: 'off', message: '' })
  }

  async function startCamera(facingMode = facing) {
    setError('')
    stopStream(streamRef.current)
    streamRef.current = null
    const support = cameraSupport({ isSecureContext: window.isSecureContext, mediaDevices: navigator.mediaDevices })
    if (!support.ok) {
      setCam({ state: 'error', message: support.message })
      return
    }
    setCam({ state: 'starting', message: 'Đang xin quyền camera…' })
    try {
      const stream = await startStream(facingMode)
      streamRef.current = stream
      const video = videoRef.current
      video.srcObject = stream
      await video.play()
      const s = stream.getVideoTracks()[0]?.getSettings?.() ?? {}
      setCam({ state: 'live', message: `${stream.getVideoTracks()[0]?.label || 'camera'} · ${s.width ?? '?'}×${s.height ?? '?'}` })
      replaceFrame(null)
    } catch (err) {
      stopStream(streamRef.current)
      streamRef.current = null
      setCam({ state: 'error', message: explainCameraError(err).message })
    }
  }

  function onFacingChange(v) {
    setFacing(v)
    if (live) startCamera(v)
  }

  async function checkServer() {
    setNote('Đang kiểm tra server…')
    setError('')
    setServerInfo(null)
    try {
      const health = await fetchJson(base, '/health')
      if (!health.ok) throw new Error('health')
      let info = null
      try { info = await fetchJson(base, '/info') } catch { /* server cũ chưa có /info */ }
      setServerInfo(info ?? { legacy: true })
      setNote('')
    } catch {
      setNote('')
      setError('Không gọi được server. Kiểm tra URL (tunnel có thể đã đổi), server đã chạy chưa, CORS, hoặc mixed content (trang HTTPS không gọi được http://).')
    }
  }

  async function recognize(f) {
    if (busyRef.current) return
    if (!base) {
      setError('Cần nhập URL server.')
      return
    }
    busyRef.current = true
    setBusy(true)
    setError('')
    setResult(null)
    const ctl = new AbortController()
    abortRef.current = ctl
    try {
      const { data, timings } = await postFrame({ base, huong, profile, blob: f.blob, signal: ctl.signal })
      setResult({ frameId: f.id, data, timings })
    } catch (e) {
      setError(e.userMessage || String(e))
    } finally {
      busyRef.current = false
      abortRef.current = null
      setBusy(false)
    }
  }

  async function captureAndRecognize() {
    if (busyRef.current || !live) return
    setError('')
    try {
      const cap = await captureFrame(videoRef.current, maxSide)
      const f = makeFrame(cap, 'camera', ++seqRef.current)
      replaceFrame(f)          // đóng băng đúng frame vừa chụp; chính blob này được gửi đi
      await recognize(f)
    } catch (e) {
      setError(e.message)
    }
  }

  async function onPickFile(e, autoRun) {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file) return
    setError('')
    try {
      const f = makeFrame(await frameFromFile(file, maxSide), autoRun ? 'capture-input' : 'upload', ++seqRef.current)
      f.maxSideUsed = maxSide
      setPendingFile(file)
      replaceFrame(f)
      if (autoRun) await recognize(f)
    } catch {
      setError('Không đọc được ảnh đã chọn.')
    }
  }

  async function recognizeUpload() {
    if (!frame) return
    let f = frame
    if (pendingFile && frame.maxSideUsed !== maxSide) {   // áp dụng cạnh dài tối đa hiện tại
      f = makeFrame(await frameFromFile(pendingFile, maxSide), frame.source, ++seqRef.current)
      f.maxSideUsed = maxSide
      replaceFrame(f)
    }
    await recognize(f)
  }

  function cancel() {
    abortRef.current?.abort()
  }

  function clearResult() {
    setResult(null)
    setError('')
  }

  function backToCamera() {
    abortRef.current?.abort()
    replaceFrame(null)
    setPendingFile(null)
    setError('')
  }

  function exportJson() {
    if (!result) return
    const payload = {
      exported_at: new Date().toISOString(),
      client: 'NomAR web',
      request: { huong: result.data.huong ?? huong, profile: result.data.profile ?? 'baseline', max_side: maxSide || 'original', frame_source: frame.source, frame_size: [frame.w, frame.h], frame_bytes: frame.blob.size },
      timings: result.timings,
      response: result.data,
    }
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }))
    a.download = `nomar_ocr_${Date.now()}.json`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const shown = result && frame && result.frameId === frame.id ? result : null   // không gắn kết quả vào frame khác
  const data = shown?.data
  const mock = data?.mock ?? serverInfo?.mock

  // Chuyển chế độ: tắt camera snapshot trước khi sang Live AR (mỗi chế độ giữ camera riêng).
  function switchMode(next) {
    if (next === 'live') stopCamera()
    setMode(next)
  }

  const modeSwitch = (
    <div className="row wrap" data-testid="mode-switch">
      <button className={mode === 'snapshot' ? 'primary' : ''} onClick={() => switchMode('snapshot')}>Chụp ảnh (ổn định)</button>
      <button className={mode === 'live' ? 'primary' : ''} onClick={() => switchMode('live')} data-testid="mode-live">Live AR (thử nghiệm)</button>
    </div>
  )

  if (mode === 'live') {
    return (
      <div className="app">
        <h2>NomAR — AR Hán–Nôm (Live AR, thử nghiệm)</h2>
        {modeSwitch}
        <div className="row">
          <input className="grow" placeholder="URL server" value={apiUrl} onChange={(e) => setApiUrl(e.target.value)} data-testid="api-url-live" />
        </div>
        <LiveAR base={base} huong={huong} />
      </div>
    )
  }

  return (
    <div className="app">
      <h2>NomAR — AR Hán–Nôm (camera snapshot)</h2>
      {modeSwitch}
      <p className="hint">Chụp một khung hình → OCR → kết quả được vẽ lên <b>đúng khung hình đã chụp</b>. Không phải theo dõi thời gian thực.</p>

      <div className="row">
        <input
          className="grow" placeholder="URL server, ví dụ https://xxxx.trycloudflare.com" value={apiUrl}
          onChange={(e) => setApiUrl(e.target.value)} data-testid="api-url"
        />
        <button onClick={checkServer} data-testid="check-server">Kiểm tra server</button>
      </div>
      {serverInfo && !serverInfo.legacy && (
        <p className={serverInfo.mock ? 'banner mock' : 'ok'} data-testid="server-info">
          backend <b>{serverInfo.backend}</b> · thiết bị <b>{serverInfo.device_label}</b>
          {serverInfo.actual_device ? ` (${serverInfo.actual_device})` : ''}
          {serverInfo.gpu_name ? ` · ${serverInfo.gpu_name}` : ''}
          {serverInfo.paddle_version ? ` · paddle ${serverInfo.paddle_version}` : ''}
          {serverInfo.mock ? ' — MOCK: kết quả giả lập, không phải PaddleOCR' : ''}
        </p>
      )}
      {serverInfo?.legacy && <p className="ok">Server sống (phiên bản cũ, không có /info).</p>}
      {note && <p>{note}</p>}

      <div className="row wrap">
        <select value={huong} disabled={busy || profile === 'book'} onChange={(e) => { setHuong(e.target.value); setResult(null) }} aria-label="Hướng đọc">
          {HUONG_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <label>OCR{' '}
          <select value={profile} disabled={busy} data-testid="ocr-profile" onChange={(e) => { setProfile(e.target.value); setResult(null); if (e.target.value === 'book') setHuong('phai_sang_trai') }}>
            <option value="baseline">Repo gốc — V5 Server</option>
            <option value="plaque">Hoành phi — V6 Small (thử nghiệm)</option>
            <option value="book">Sách cổ — V6 Medium + gom cột (thử nghiệm)</option>
          </select>
        </label>
        <label>Cạnh dài tối đa{' '}
          <select value={maxSide} onChange={(e) => setMaxSide(Number(e.target.value))} data-testid="max-side">
            {MAX_SIDE_OPTIONS.map((v) => <option key={v} value={v}>{v || 'gốc'}</option>)}
          </select>
        </label>
        <label>Camera{' '}
          <select value={facing} onChange={(e) => onFacingChange(e.target.value)} data-testid="facing">
            <option value="environment">Sau</option>
            <option value="user">Trước</option>
          </select>
        </label>
      </div>

      <div className="row wrap">
        {!live
          ? <button onClick={() => startCamera()} disabled={cam.state === 'starting'} data-testid="camera-on">Bật camera</button>
          : <button onClick={stopCamera} data-testid="camera-off">Tắt camera</button>}
        {frame
          ? <button onClick={backToCamera} data-testid="next-frame">
              {live ? 'Chụp tiếp (quay lại camera)' : 'Bỏ khung này'}
            </button>
          : <button className="primary" onClick={captureAndRecognize} disabled={!live || busy} data-testid="capture">Chụp và nhận dạng</button>}
        {busy && <button onClick={cancel} data-testid="cancel">Hủy</button>}
        {shown && <button onClick={clearResult} data-testid="clear">Xóa kết quả</button>}
        {shown && <button onClick={exportJson} data-testid="export">Xuất JSON</button>}
      </div>

      <div className="row wrap">
        <label className="file">Tải ảnh lên
          <input type="file" accept="image/*" onChange={(e) => onPickFile(e, false)} data-testid="upload" />
        </label>
        <label className="file">Chụp bằng ứng dụng camera (di động)
          <input type="file" accept="image/*" capture="environment" onChange={(e) => onPickFile(e, true)} data-testid="capture-input" />
        </label>
        {frame && !live && !busy && !shown && <button className="primary" onClick={recognizeUpload} data-testid="recognize">Nhận dạng</button>}
        {frame && live && !busy && !shown && <button className="primary" onClick={recognizeUpload} data-testid="recognize">Nhận dạng khung này</button>}
      </div>

      <p className="status" data-testid="camera-status">
        Camera: <b>{{ off: 'tắt', starting: 'đang mở', live: 'đang chạy', error: 'lỗi' }[cam.state]}</b>
        {cam.message ? ` — ${cam.message}` : ''} · quyền: {permission}
        {facing === 'user' && live ? ' · xem trước đang lật gương; ảnh gửi OCR và overlay không lật.' : ''}
      </p>
      {busy && <p className="busy" data-testid="busy">Đang xử lý… (không gửi chồng yêu cầu)</p>}
      {error && <p className="error" role="alert" data-testid="error">❌ {error}</p>}
      {mock && data && <p className="banner mock" data-testid="mock-banner">MOCK — kết quả giả lập từ FakeBackend, không phải PaddleOCR.</p>}

      <div className="stagewrap">
        <video
          ref={videoRef} playsInline muted autoPlay data-testid="video"
          className={`preview ${live && !frame ? '' : 'hidden'}`}
          style={{ transform: facing === 'user' ? 'scaleX(-1)' : 'none' }}
        />
        {frame && (
          <ResultView
            frame={frame} data={data} hideNonHan={hideNonHan} showLabels={showLabels} showPinyin={showPinyin}
          />
        )}
        {!frame && !live && <div className="placeholder">Bật camera hoặc tải ảnh lên để bắt đầu.</div>}
      </div>

      {frame && (
        <p className="meta" data-testid="frame-meta">
          Khung {frame.source === 'camera' ? 'chụp từ camera' : 'từ ảnh'} lúc {frame.takenAt.toLocaleTimeString()} ·
          ảnh gửi đi {frame.w}×{frame.h} px, {Math.round(frame.blob.size / 1024)} KB
          {frame.sourceW ? ` (nguồn ${frame.sourceW}×${frame.sourceH})` : ''}
        </p>
      )}

      {data && (
        <div className="result" data-testid="result">
          <div className="row wrap">
            <label><input type="checkbox" checked={showLabels} onChange={(e) => setShowLabels(e.target.checked)} /> Hiện nhãn</label>
            <label><input type="checkbox" checked={showPinyin} onChange={(e) => setShowPinyin(e.target.checked)} /> Hiện phiên âm</label>
            <label><input type="checkbox" checked={hideNonHan} onChange={(e) => setHideNonHan(e.target.checked)} /> Ẩn khung không phải chữ Hán</label>
          </div>
          <p>
            <b>Văn bản:</b> {data.text || '(trống)'}<br />
            <b>Phiên âm:</b> {data.phien_am || '(trống)'}<br />
            <b>Tỷ lệ tra được phiên âm:</b>{' '}
            {typeof data.phien_am_coverage === 'number' ? `${(data.phien_am_coverage * 100).toFixed(0)}%` : 'n/a'}{' '}
            <small>(số chữ Hán tra được trong bảng, không phải độ chính xác)</small>
          </p>
          <p data-testid="ocr-profile-result">Chế độ: {data.profile ?? 'baseline'} · {data.order_reason ?? 'original_order'}{data.models && ` · ${data.models.recognition}`}</p>
          <p data-testid="timings">
            <b>Trên server:</b> suy luận {shown.timings.inference_ms ?? '?'} ms · server_ms {shown.timings.server_ms ?? '?'} ms<br />
            <b>Tổng gửi → nhận (request_total_ms):</b> {shown.timings.request_total_ms} ms<br />
            <b>Ngoài server (client_overhead_ms):</b> {shown.timings.client_overhead_ms ?? '?'} ms{' '}
            <small>(= total − server_ms; gồm mạng/tunnel, mã hóa, phân tích JSON; không phải độ trễ mạng riêng)</small><br />
            <b>Backend:</b> {data.backend ?? '?'}{data.mock ? ' (MOCK)' : ''}
          </p>
          <ol>
            {data.boxes.map((b, i) => (
              <li key={i}>
                {b.doc_text} · tin cậy {typeof b.score === 'number' ? b.score.toFixed(2) : '—'}
                {b.phien_am ? ` · ${b.phien_am}` : ''}
                {b.la_han === false ? ' · (không phải chữ Hán)' : ''}
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  )
}
