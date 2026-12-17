// Camera qua getUserMedia: kiểm hỗ trợ, giải thích lỗi, chụp frame, giải phóng stream.
import { fitWithin } from './geometry.js'

// env: { isSecureContext, mediaDevices } — truyền vào để kiểm bằng node --test.
export function cameraSupport(env) {
  if (!env.mediaDevices || typeof env.mediaDevices.getUserMedia !== 'function') {
    if (env.isSecureContext === false) {
      return { ok: false, reason: 'insecure', message: 'Trang không ở secure context nên trình duyệt chặn camera. Mở bằng http://localhost hoặc HTTPS (ví dụ tunnel cloudflared cho web).' }
    }
    return { ok: false, reason: 'unsupported', message: 'Trình duyệt không hỗ trợ getUserMedia. Dùng nút "Chụp bằng ứng dụng camera" hoặc tải ảnh lên.' }
  }
  if (env.isSecureContext === false) {
    return { ok: false, reason: 'insecure', message: 'Trang không ở secure context nên trình duyệt chặn camera. Mở bằng http://localhost hoặc HTTPS.' }
  }
  return { ok: true }
}

export function explainCameraError(err) {
  switch (err?.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return { reason: 'denied', message: 'Bạn đã từ chối (hoặc trình duyệt chặn) quyền camera. Cấp lại quyền ở biểu tượng ổ khóa trên thanh địa chỉ rồi bật lại camera.' }
    case 'NotFoundError':
    case 'OverconstrainedError':
      return { reason: 'not_found', message: 'Không tìm thấy camera phù hợp (hoặc không có camera ' + 'theo hướng đã chọn). Thử đổi camera trước/sau hoặc tải ảnh lên.' }
    case 'NotReadableError':
    case 'AbortError':
      return { reason: 'busy', message: 'Camera đang bị ứng dụng khác dùng hoặc không đọc được. Đóng ứng dụng đó rồi thử lại.' }
    default:
      return { reason: 'error', message: `Không mở được camera: ${err?.name || 'lỗi'} ${err?.message || ''}`.trim() }
  }
}

export function stopStream(stream) {
  if (!stream) return
  stream.getTracks().forEach((t) => t.stop())
}

export async function startStream(facing, mediaDevices = navigator.mediaDevices) {
  return mediaDevices.getUserMedia({
    audio: false,
    video: { facingMode: { ideal: facing }, width: { ideal: 1920 }, height: { ideal: 1080 } },
  })
}

// Vẽ frame hiện tại của <video> vào canvas (KHÔNG lật gương), thu nhỏ theo maxSide, mã hóa JPEG.
// Canvas/blob trả về chính là ảnh được gửi tới /ocr và được dùng làm nền cho overlay.
export async function captureFrame(video, maxSide) {
  const vw = video.videoWidth
  const vh = video.videoHeight
  if (!vw || !vh) throw new Error('Camera chưa sẵn sàng (chưa có khung hình).')
  const { w, h } = fitWithin(vw, vh, maxSide)
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  canvas.getContext('2d').drawImage(video, 0, 0, w, h)
  const blob = await new Promise((res) => canvas.toBlob(res, 'image/jpeg', 0.9))
  if (!blob) throw new Error('Không mã hóa được khung hình.')
  return { blob, w, h, sourceW: vw, sourceH: vh }
}

// Ảnh upload / từ <input capture>: createImageBitmap với from-image áp dụng EXIF, rồi thu nhỏ.
export async function frameFromFile(file, maxSide, lossless = false) {
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
  const { w, h } = fitWithin(bmp.width, bmp.height, maxSide)
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  canvas.getContext('2d').drawImage(bmp, 0, 0, w, h)
  const sourceW = bmp.width
  const sourceH = bmp.height
  bmp.close()
  // Preserve fine strokes on small plaques. Canvas strips metadata from uploads.
  let blob = null
  if (lossless && w * h <= 2000000) {
    blob = await new Promise((res) => canvas.toBlob(res, 'image/png'))
  }
  if (!blob || blob.size > 9 * 1024 * 1024) {
    blob = await new Promise((res) => canvas.toBlob(res, 'image/jpeg', lossless ? 0.96 : 0.9))
  }
  if (!blob) throw new Error('Không mã hóa được ảnh.')
  return { blob, w, h, sourceW, sourceH }
}
