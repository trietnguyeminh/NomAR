// Gọi API OCR. Tách khỏi React để kiểm bằng node --test.

export const HUONG_OPTIONS = [
  { value: 'phai_sang_trai', label: 'Đọc phải → trái (hoành phi)' },
  { value: 'trai_sang_phai', label: 'Đọc trái → phải' },
]

export function normalizeBase(url) {
  return (url || '').trim().replace(/\/+$/, '')
}

export function ocrUrl(base, huong, mode = 'full') {
  return `${normalizeBase(base)}/ocr?huong=${encodeURIComponent(huong)}` + (mode === 'full' ? '' : `&mode=${encodeURIComponent(mode)}`)
}

// request_total_ms: đo phía client từ lúc gửi đến lúc đọc xong JSON.
// client_overhead_ms = request_total_ms - server_ms: phần ngoài server (mạng, tunnel, encode, parse...);
// KHÔNG phải độ trễ mạng riêng.
export function computeTimings(requestTotalMs, data) {
  const server = typeof data.server_ms === 'number' ? data.server_ms : null
  return {
    request_total_ms: Math.round(requestTotalMs),
    server_ms: server,
    inference_ms: typeof data.inference_ms === 'number' ? data.inference_ms : (data.latency_ms ?? null),
    client_overhead_ms: server === null ? null : Math.round(requestTotalMs - server),
  }
}

export function describeHttpError(status, detail) {
  const d = detail ? ` (${detail})` : ''
  if (status === 413) return `Ảnh quá lớn so với giới hạn của server${d}. Chọn cạnh dài nhỏ hơn.`
  if (status === 400) return `Server không đọc được ảnh${d}.`
  if (status === 422) return `Yêu cầu không hợp lệ${d}.`
  if (status === 500) return `Backend OCR báo lỗi (HTTP 500)${d}. Xem log server (có thể GPU hết bộ nhớ).`
  if (status === 502 || status === 503 || status === 504 || status === 530) {
    return `Server/tunnel không phản hồi (HTTP ${status}). URL tunnel có thể đã chết hoặc runtime GPU đã ngắt.`
  }
  return `Server trả mã ${status}${d}.`
}

export function describeFetchError(err, timeoutMs) {
  if (err?.name === 'AbortError') {
    return err.timedOut
      ? `Quá thời gian chờ ${Math.round(timeoutMs / 1000)} s.`
      : 'Đã hủy yêu cầu.'
  }
  if (err instanceof TypeError) {
    return 'Không gọi được server: URL tunnel có thể đã chết/đổi, server chưa chạy, mất kết nối, hoặc bị chặn CORS / mixed content (trang HTTPS không gọi được http://).'
  }
  return String(err?.message || err)
}

async function readDetail(res) {
  try {
    const j = await res.json()
    return typeof j.detail === 'string' ? j.detail : ''
  } catch {
    return ''
  }
}

// Gửi đúng `blob` (frame đã chụp) và trả { data, timings }. Ném Error có `.userMessage` tiếng Việt.
export async function postFrame({ base, huong, mode = 'full', roi, blob, signal, timeoutMs = 120000, fetchImpl = fetch, now = () => performance.now() }) {
  const ctl = new AbortController()
  const onAbort = () => ctl.abort()
  if (signal) signal.addEventListener('abort', onAbort)
  const timer = setTimeout(() => {
    const e = new DOMException('timeout', 'AbortError')
    e.timedOut = true
    ctl.abort(e)
  }, timeoutMs)
  const fd = new FormData()
  fd.append('file', blob, blob.type === 'image/png' ? 'frame.png' : 'frame.jpg')
  const t0 = now()
  try {
    const url = ocrUrl(base, huong, mode) + (roi ? '&roi=' + roi.join(',') : '')
    const res = await fetchImpl(url, { method: 'POST', body: fd, signal: ctl.signal })
    if (!res.ok) {
      const err = new Error(`HTTP ${res.status}`)
      err.userMessage = describeHttpError(res.status, await readDetail(res))
      throw err
    }
    const data = await res.json()
    if (roi && data.roi?.join(',') !== roi.join(',')) {
      const err = new Error('unsupported roi')
      err.userMessage = 'Máy chủ chưa xác nhận vùng chọn. Hãy cập nhật máy chủ NomAR.'
      throw err
    }
    const total = now() - t0
    if (!Array.isArray(data.boxes)) {
      const err = new Error('invalid response')
      err.userMessage = 'Phản hồi của server không đúng định dạng (thiếu "boxes").'
      throw err
    }
    if (mode !== 'full' && data.plaque?.requested !== mode) {
      const e = new Error('unsupported mode')
      e.userMessage = 'Máy chủ chưa hỗ trợ đọc hoành phi. Chọn Toàn ảnh hoặc dùng máy chủ đã nâng cấp.'
      throw e
    }
    return { data, timings: computeTimings(total, data) }
  } catch (err) {
    if (err.userMessage) throw err
    const timedOut = ctl.signal.aborted && ctl.signal.reason?.timedOut === true
    const e = new Error(String(err?.message || err))
    e.userMessage = describeFetchError(timedOut ? ctl.signal.reason : err, timeoutMs)
    throw e
  } finally {
    clearTimeout(timer)
    if (signal) signal.removeEventListener('abort', onAbort)
  }
}

export async function fetchJson(base, path, { fetchImpl = fetch, timeoutMs = 15000 } = {}) {
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), timeoutMs)
  try {
    const res = await fetchImpl(`${normalizeBase(base)}${path}`, { signal: ctl.signal })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    return await res.json()
  } finally {
    clearTimeout(timer)
  }
}
