import { useEffect, useRef, useState } from 'react'
import './App.css'
import PlaqueResult from './PlaqueResult.jsx'
import { RegionChoices, ModelChoices } from './ReviewPanel.jsx'
import { selectReading } from './lib/review.js'
import ResultView from './ResultView.jsx'
import { QuadEditor } from './QuadEditor.jsx'
import RectEditor from './RegionEditor.jsx'
import LiveAR from './LiveAR.jsx'
import Meaning from './Meaning.jsx'
import { HUONG_OPTIONS, fetchJson, normalizeBase, postFrame } from './lib/api.js'
import {
  cameraSupport, captureFrame, explainCameraError, frameFromFile, startStream, stopStream,
} from './lib/camera.js'

// URL mặc định lấy từ biến môi trường build (không commit URL tunnel). Xem web/.env.example.
const LOCAL = import.meta.env.VITE_LOCAL_DEMO === '1'
const DEFAULT_API = LOCAL ? window.location.origin : import.meta.env.VITE_DEFAULT_API_URL ?? ''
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
  const [profile, setProfile] = useState('hybrid')
  const RegionEditor = profile === 'hybrid' ? QuadEditor : RectEditor
  const [serverInfo, setServerInfo] = useState(null)
  const [huong, setHuong] = useState('phai_sang_trai')
  const [maxSide, setMaxSide] = useState(1280)
  const [facing, setFacing] = useState('environment')
  const [cam, setCam] = useState({ state: 'off', message: '' })
  const [permission, setPermission] = useState('không rõ')
  const [frame, setFrame] = useState(null)
  const [pendingFile, setPendingFile] = useState(null)
  const [result, setResult] = useState(null)
  const [editing, setEditing] = useState(false)
  const [sending, setBusy] = useState(false)
  const [preparing, setPreparing] = useState(false)
  const busy = preparing || sending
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
    setEditing(false)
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

  async function recognize(f, roi) {
    if (busyRef.current) return
    if (!base) {
      setError('Cần nhập URL server.')
      return
    }
    busyRef.current = true
    setBusy(true)
    setError('')
    if (!roi) setResult(null)
    const ctl = new AbortController()
    abortRef.current = ctl
    try {
      const { data, timings } = await postFrame({ base, huong, mode: profile, roi, blob: f.blob, signal: ctl.signal })
      if (ctl.signal.aborted) return
      setEditing(false)
      const automatic = roi && result?.frameId === f.id
        ? result.automatic ?? (!result.data.roi ? { ...result, data: result.original } : null)
        : null
      setResult({ frameId: f.id, data, original: data, timings, profile, huong, automatic })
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
      setPreparing(true)
      const cap = await captureFrame(videoRef.current, maxSide)
      setPendingFile(null)
      const f = makeFrame(cap, 'camera', ++seqRef.current)
      replaceFrame(f)          // đóng băng đúng frame vừa chụp; chính blob này được gửi đi
      await recognize(f)
    } catch (e) {
      setError(e.message)
    } finally {
      setPreparing(false)
    }
  }

  async function onPickFile(e, autoRun) {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file || busy) return
    setPreparing(true)
    replaceFrame(null)
    setPendingFile(null)
    setError('')
    try {
      const f = makeFrame(await frameFromFile(file, maxSide, profile !== 'full'), autoRun ? 'capture-input' : 'upload', ++seqRef.current)
      f.maxSideUsed = maxSide
      f.profileUsed = profile
      setPendingFile(file)
      replaceFrame(f)
      if (autoRun) await recognize(f)
    } catch {
      setError('Không đọc được ảnh đã chọn.')
    } finally {
      setPreparing(false)
    }
  }

  async function recognizeUpload() {
    if (!frame || busy) return
    let f = frame
    if (pendingFile && frame.source !== 'camera' && (frame.maxSideUsed !== maxSide || frame.profileUsed !== profile)) {   // áp dụng cạnh dài tối đa hiện tại
      setPreparing(true)
      try {
        f = makeFrame(await frameFromFile(pendingFile, maxSide, profile !== 'full'), frame.source, ++seqRef.current)
        f.maxSideUsed = maxSide
        f.profileUsed = profile
        replaceFrame(f)
      } catch {
        setError('Không mã hóa được ảnh. Hãy chọn ảnh lại.')
        return
      } finally {
        setPreparing(false)
      }
    }
    await recognize(f)
  }

  function cancel() {
    abortRef.current?.abort()
  }

  function clearResult() {
    setEditing(false)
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
      request: { huong: result.huong, mode: result.profile, roi: result.data.roi, max_side: maxSide || 'original', frame_source: frame.source, frame_size: [frame.w, frame.h], frame_bytes: frame.blob.size },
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
      <button className={mode === 'live' ? 'primary' : ''} disabled={busy} onClick={() => switchMode('live')} data-testid="mode-live">Live AR (thử nghiệm)</button>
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
      <p className="hint">Chọn cách đọc, sau đó chụp hoặc tải ảnh lên. Với hoành phi, giữ đủ hai đầu dòng trong khung hình.</p>
      <div className="profiles" role="group" aria-label="Cách đọc">
        {[
          ['hybrid', 'V6 Medium', 'V5 Server kiểm tra khi chưa chắc · Chỉnh 4 góc'],
          ['full', 'Toàn ảnh', 'Trang sách và nhiều dòng'],
          ['plaque', 'Hoành phi nhanh', 'Tìm một dòng ngang, đọc 7 cách'],
          ['precision', 'Hoành phi đọc kỹ', 'Thêm lượt kiểm tra bằng mô hình lớn'],
          ['ensemble', 'Đối chiếu từng chữ', 'Kết hợp PP-OCRv5 và hai mô hình v6'],
        ].map(([id, label, note]) => (
          <button key={id} type="button" aria-pressed={id === profile} data-testid={'profile-' + id}
            disabled={busy} onClick={() => { if (profile !== id) { setProfile(id); clearResult() } }}>
            <b>{label}</b><span>{note}</span>
          </button>
        ))}
      </div>
      {profile !== 'full' && <p className="hint">Tìm dòng ngang 3–8 chữ. Khi khó tách nét, ứng dụng gợi ý hộp chữ Hán nổi bật. Bạn có thể chỉnh khung và đọc lại.</p>}

      <div className="row">
        <input
          className="grow" placeholder="URL server, ví dụ https://xxxx.trycloudflare.com" value={apiUrl}
          disabled={busy} onChange={(e) => { setApiUrl(e.target.value); setServerInfo(null); clearResult() }} data-testid="api-url"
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
        <select value={huong} disabled={busy} onChange={(e) => { setHuong(e.target.value); clearResult() }} aria-label="Hướng đọc">
          {HUONG_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <label>Cạnh dài tối đa{' '}
          <select value={maxSide} disabled={busy} onChange={(e) => { setMaxSide(Number(e.target.value)); clearResult() }} data-testid="max-side">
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
          ? <button onClick={() => startCamera()} disabled={busy || cam.state === 'starting'} data-testid="camera-on">Bật camera</button>
          : <button onClick={stopCamera} data-testid="camera-off">Tắt camera</button>}
        {frame
          ? <button disabled={preparing} onClick={backToCamera} data-testid="next-frame">
              {live ? 'Chụp tiếp (quay lại camera)' : 'Bỏ khung này'}
            </button>
          : <button className="primary" onClick={captureAndRecognize} disabled={!live || busy} data-testid="capture">Chụp và nhận dạng</button>}
        {sending && <button onClick={cancel} data-testid="cancel">Hủy</button>}
        {shown && !editing && <button onClick={clearResult} data-testid="clear">Xóa kết quả</button>}
        {shown && !editing && <button onClick={exportJson} data-testid="export">Xuất JSON</button>}
      </div>

      <div className="row wrap">
        <label className="file">Tải ảnh lên
          <input type="file" disabled={busy} accept="image/*" onChange={(e) => onPickFile(e, false)} data-testid="upload" />
        </label>
        <label className="file">Chụp bằng ứng dụng camera (di động)
          <input type="file" disabled={busy} accept="image/*" capture="environment" onChange={(e) => onPickFile(e, true)} data-testid="capture-input" />
        </label>
        {frame && !editing && !busy && !shown && <button className="primary" onClick={recognizeUpload} data-testid="recognize">{live ? 'Nhận dạng khung này' : 'Nhận dạng'}</button>}
      </div>

      <p className="status" data-testid="camera-status">
        Camera: <b>{{ off: 'tắt', starting: 'đang mở', live: 'đang chạy', error: 'lỗi' }[cam.state]}</b>
        {cam.message ? ` — ${cam.message}` : ''} · quyền: {permission}
        {facing === 'user' && live ? ' · xem trước đang lật gương; ảnh gửi OCR và overlay không lật.' : ''}
      </p>
      {busy && <p className="busy" data-testid="busy">Đang xử lý… (không gửi chồng yêu cầu)</p>}
      {error && <p className="error" role="alert" data-testid="error">❌ {error}</p>}
      {mock && data && <p className="banner mock" data-testid="mock-banner">MOCK — kết quả giả lập từ FakeBackend, không phải PaddleOCR.</p>}

      {frame && !editing && <div className="row wrap">
        <button className="primary" disabled={busy} data-testid="edit-region" onClick={() => setEditing(true)}>{profile === 'hybrid' ? 'Chỉnh khung 4 góc' : 'Chỉnh khung bằng tay'}</button>
        {data?.roi && <><span>Đã đọc vùng chọn</span><button disabled={busy} onClick={recognizeUpload} data-testid="reset-region">Đọc lại cả ảnh</button></>}
      </div>}
      {!editing && shown?.automatic && <div className="previous-auto">
        <div>Trước khi chỉnh khung · <b>{shown.automatic.data.text || '(trống)'}</b></div>
        <small>{shown.automatic.data.phien_am}</small>
        <button type="button" data-testid="restore-auto" disabled={busy}
          onClick={() => { setResult(shown.automatic); setError('') }}>Khôi phục kết quả tự động</button>
      </div>}
      {editing && frame && <RegionEditor frame={frame} data={data} busy={busy}
        onCancel={() => { setEditing(false); setError('') }} onRead={roi => recognize(frame, roi)} />}
      {!editing && data?.plaque?.ensemble?.reason === 'insufficient_support' &&
        <p className="warn">Các mô hình chưa đủ thống nhất. Giữ kết quả Đọc kỹ.</p>}
      {!editing && !data?.plaque?.hybrid?.selected && ['fallback','no_region'].includes(data?.plaque?.hybrid?.reason) &&
        <p className="banner mock" role="status">V6 chưa đọc được một dòng hợp lệ. Đang giữ kết quả ban đầu. Hãy chỉnh bốn góc sát dòng cần đọc.</p>}
      {!editing && data?.plaque?.hybrid && <>
        <RegionChoices frame={frame} busy={busy} roi={data.roi}
          regions={(shown.automatic?.data ?? data).plaque.hybrid.regions}
          onRead={roi => recognize(frame, roi)} />
        <ModelChoices data={data} busy={busy}
          onChoose={model => setResult(prev => ({...prev, data: selectReading(prev.original, model)}))} />
      </>}
      {!editing && data?.plaque && <PlaqueResult data={data} />}
      <div className="stagewrap">
        <video
          ref={videoRef} playsInline muted autoPlay data-testid="video"
          className={`preview ${live && !frame ? '' : 'hidden'}`}
          style={{ transform: facing === 'user' ? 'scaleX(-1)' : 'none' }}
        />
        {frame && !editing && (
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

      {data && !editing && (
        <div className="result" data-testid="result">
          <div className="row wrap">
            <label><input type="checkbox" checked={showLabels} onChange={(e) => setShowLabels(e.target.checked)} /> Hiện nhãn</label>
            <label><input type="checkbox" checked={showPinyin} onChange={(e) => setShowPinyin(e.target.checked)} /> Hiện phiên âm</label>
            <label><input type="checkbox" checked={hideNonHan} onChange={(e) => setHideNonHan(e.target.checked)} /> Ẩn khung không phải chữ Hán</label>
          </div>
          {!['selected', 'ocr_box', 'voted'].includes(data.plaque?.status) && <p>
            <b>Văn bản:</b> {data.text || '(trống)'}<br />
            <b>Phiên âm:</b> {data.phien_am || '(trống)'}<br />
            <b>Tỷ lệ tra được phiên âm:</b>{' '}
            {typeof data.phien_am_coverage === 'number' ? `${(data.phien_am_coverage * 100).toFixed(0)}%` : 'n/a'}{' '}
            <small>(số chữ Hán tra được trong bảng, không phải độ chính xác)</small>
          </p>}
          <Meaning key={data.text} data={data} base={base} />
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
