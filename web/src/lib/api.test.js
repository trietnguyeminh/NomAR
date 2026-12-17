import { test } from 'node:test'
import assert from 'node:assert/strict'
import { computeTimings, describeFetchError, describeHttpError, normalizeBase, ocrUrl, postFrame } from './api.js'

const okBody = { boxes: [], text: '', server_ms: 100.5, inference_ms: 90, image_width: 10, image_height: 10 }

test('normalizeBase / ocrUrl', () => {
  assert.equal(normalizeBase(' https://a.trycloudflare.com/// '), 'https://a.trycloudflare.com')
  assert.equal(ocrUrl('http://x/', 'phai_sang_trai'), 'http://x/ocr?huong=phai_sang_trai')
})

test('computeTimings: client_overhead_ms = request_total_ms - server_ms (không gọi là network)', () => {
  assert.deepEqual(computeTimings(1234.4, okBody), {
    request_total_ms: 1234, server_ms: 100.5, inference_ms: 90, client_overhead_ms: 1134,
  })
  // server cũ chỉ có latency_ms
  assert.deepEqual(computeTimings(500, { latency_ms: 300 }), {
    request_total_ms: 500, server_ms: null, inference_ms: 300, client_overhead_ms: null,
  })
})

test('describeHttpError: có thông điệp riêng cho 413/400/500/tunnel', () => {
  assert.match(describeHttpError(413), /quá lớn/)
  assert.match(describeHttpError(400, 'File rỗng'), /File rỗng/)
  assert.match(describeHttpError(500), /500/)
  assert.match(describeHttpError(530), /tunnel/)
  assert.match(describeHttpError(418), /418/)
})

test('describeFetchError: tunnel chết/CORS, timeout, hủy', () => {
  assert.match(describeFetchError(new TypeError('Failed to fetch'), 1000), /tunnel|CORS/)
  const t = new DOMException('x', 'AbortError')
  t.timedOut = true
  assert.match(describeFetchError(t, 5000), /5 s/)
  assert.match(describeFetchError(new DOMException('x', 'AbortError'), 5000), /hủy/)
})

test('postFrame gửi đúng blob lên đúng URL và trả timings', async () => {
  const blob = new Blob(['abc'], { type: 'image/jpeg' })
  let seen
  const fetchImpl = async (url, init) => {
    seen = { url, init }
    return new Response(JSON.stringify(okBody), { status: 200 })
  }
  const ticks = [1000, 1300]
  const r = await postFrame({ base: 'http://h:8000/', huong: 'trai_sang_phai', blob, fetchImpl, now: () => ticks.shift() })
  assert.equal(seen.url, 'http://h:8000/ocr?huong=trai_sang_phai')
  assert.equal(seen.init.method, 'POST')
  const sent = seen.init.body.get('file')
  assert.equal(sent.size, 3)                       // đúng blob đã chụp
  assert.equal(r.timings.request_total_ms, 300)
  assert.equal(r.timings.client_overhead_ms, 200)          // Math.round(300 - 100.5)
})

test('postFrame: HTTP lỗi -> userMessage tiếng Việt kèm detail', async () => {
  const fetchImpl = async () => new Response(JSON.stringify({ detail: 'Không đọc được ảnh: X' }), { status: 400 })
  await assert.rejects(
    postFrame({ base: 'http://h', huong: 'phai_sang_trai', blob: new Blob(['x']), fetchImpl }),
    (e) => /không đọc được ảnh/i.test(e.userMessage) && /Không đọc được ảnh: X/.test(e.userMessage),
  )
})

test('postFrame: mạng lỗi (TypeError) -> hướng dẫn kiểm tra tunnel/CORS', async () => {
  const fetchImpl = async () => { throw new TypeError('Failed to fetch') }
  await assert.rejects(
    postFrame({ base: 'http://h', huong: 'phai_sang_trai', blob: new Blob(['x']), fetchImpl }),
    (e) => /tunnel|CORS/.test(e.userMessage),
  )
})

test('postFrame: phản hồi thiếu boxes bị từ chối', async () => {
  const fetchImpl = async () => new Response(JSON.stringify({ ok: true }), { status: 200 })
  await assert.rejects(
    postFrame({ base: 'http://h', huong: 'phai_sang_trai', blob: new Blob(['x']), fetchImpl }),
    (e) => /boxes/.test(e.userMessage),
  )
})

test('postFrame: timeout hủy yêu cầu và báo quá thời gian', async () => {
  const fetchImpl = (url, init) => new Promise((_, reject) => {
    init.signal.addEventListener('abort', () => reject(init.signal.reason))
  })
  await assert.rejects(
    postFrame({ base: 'http://h', huong: 'phai_sang_trai', blob: new Blob(['x']), fetchImpl, timeoutMs: 20 }),
    (e) => /Quá thời gian/.test(e.userMessage),
  )
})

test('postFrame: người dùng hủy -> báo đã hủy', async () => {
  const user = new AbortController()
  const fetchImpl = (url, init) => new Promise((_, reject) => {
    init.signal.addEventListener('abort', () => reject(init.signal.reason))
  })
  const p = postFrame({ base: 'http://h', huong: 'phai_sang_trai', blob: new Blob(['x']), fetchImpl, signal: user.signal })
  user.abort()
  await assert.rejects(p, (e) => /hủy/.test(e.userMessage))
})

test('Chọn chế độ hoành phi và phát hiện server cũ bỏ qua chế độ', async () => {
  assert.equal(ocrUrl('http://x/', 'phai_sang_trai', 'precision'), 'http://x/ocr?huong=phai_sang_trai&mode=precision')
  await assert.rejects(
    postFrame({ base: 'http://x', huong: 'phai_sang_trai', mode: 'plaque', blob: new Blob(['png'], {type:'image/png'}),
      fetchImpl: async () => ({ok:true, json: async () => okBody}) }),
    e => e.userMessage?.includes('chưa hỗ trợ'),
  )
})

test('manual region requires confirmation from the server', async () => {
  const roi = [4, 7, 92, 31]
  const req = { base: 'http://x', huong: 'phai_sang_trai', blob: new Blob(), roi }
  const fetchImpl = async url => {
    assert.equal(new URL(url).searchParams.get('roi'), roi.join(','))
    return Response.json({ ...okBody, roi })
  }
  await postFrame({ ...req, fetchImpl })
  await assert.rejects(postFrame({ ...req, fetchImpl: async () => Response.json(okBody) }), /unsupported roi/)
})
