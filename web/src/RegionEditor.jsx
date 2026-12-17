import { useRef, useState } from 'react'

const clamp = (n, min, max) => Math.max(min, Math.min(max, n))

function initialRegion({ w, h }, data) {
  if (data?.roi) return data.roi
  if (data?.boxes?.length === 1 && data.image_width === w && data.image_height === h) {
    const points = data.boxes[0].points
    const xs = points.map(p => p[0]), ys = points.map(p => p[1])
    return [Math.floor(Math.min(...xs)), Math.floor(Math.min(...ys)),
      Math.ceil(Math.max(...xs)), Math.ceil(Math.max(...ys))]
      .map((n, i) => clamp(n, 0, i % 2 ? h : w))
  }
  return [w*.1, h*.33, w*.9, h*.67].map(Math.round)
}

export default function RegionEditor({ frame, data, busy, onRead, onCancel }) {
  const { w, h } = frame
  const [rect, setRect] = useState(() => initialRegion(frame, data))
  const drag = useRef(null)
  const [l,t,r,b] = rect
  const valid = r-l >= 24 && b-t >= 16
  function point(e) {
    const bounds = e.currentTarget.getBoundingClientRect()
    return [clamp(Math.round((e.clientX-bounds.left)*w/bounds.width),0,w),
      clamp(Math.round((e.clientY-bounds.top)*h/bounds.height),0,h)]
  }
  function begin(e) {
    if (busy || drag.current || e.button !== 0) return
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { id:e.pointerId, start:point(e), rect, op:e.target.dataset.op || 'draw' }
  }
  function update(e) {
    const d = drag.current
    if (!d || d.id !== e.pointerId || busy) return
    const [x,y] = point(e)
    const [sx,sy] = d.start
    const [x0,y0,x1,y1] = d.rect
    if (d.op === 'move') {
      const dx = clamp(x-sx, -x0, w-x1), dy = clamp(y-sy, -y0, h-y1)
      setRect([x0+dx,y0+dy,x1+dx,y1+dy])
    } else {
      const ax = d.op === 'draw' ? sx : d.op.includes('w') ? x1 : x0
      const ay = d.op === 'draw' ? sy : d.op.includes('n') ? y1 : y0
      setRect([Math.min(ax,x), Math.min(ay,y), Math.max(ax,x), Math.max(ay,y)])
    }
  }
  return <section className="region" data-testid="editor">
    <div className="row wrap"><b>Chọn dòng cần đọc</b><span>{r-l} × {b-t} px</span></div>
    <p>Kéo góc để đổi kích thước, kéo bên trong để di chuyển hoặc kéo từ ngoài để vẽ lại.</p>
    <div className="region-canvas" data-testid="region-canvas"
      style={{width: 'min(100%, '+(65*w/h)+'vh)'}}
      onPointerDown={begin} onPointerMove={update}
      onLostPointerCapture={e => { if (drag.current?.id === e.pointerId) drag.current = null }}>
      <img src={frame.url} alt="Ảnh gốc để chỉnh vùng đọc" draggable={false}/>
      <div className="region-box" data-op="move" style={{left:l/w*100+'%',top:t/h*100+'%',width:(r-l)/w*100+'%',height:(b-t)/h*100+'%'}}>
        {['nw','ne','sw','se'].map(k => <span key={k} data-op={k} />)}
      </div>
    </div>
    <details><summary>Chỉnh tọa độ theo điểm ảnh</summary>
      <div className="row wrap">{['Trái','Trên','Phải','Dưới'].map((label,i) =>
        <label key={label}>{label} <input type="number" min="0" max={i%2?h:w} value={rect[i]} disabled={busy}
          onChange={e => setRect(rect.map((v,j)=> i===j ? clamp(Math.round(Number(e.target.value)),0,i%2?h:w) : v))}/></label>)}</div>
    </details>
    {!valid && <p role="alert">Hãy chọn vùng rộng tối thiểu 24 px, cao 16 px.</p>}
    <div className="row wrap">
      <button className="primary" data-testid="read-region" disabled={!valid || busy} onClick={() => onRead(rect)}>Đọc vùng chọn</button>
      <button disabled={busy} onClick={() => setRect(initialRegion(frame,data))}>Đặt lại khung</button>
      <button disabled={busy} onClick={onCancel}>Quay lại</button>
    </div>
    <small>Máy chủ nhận ảnh và tọa độ, chỉ chạy OCR trong khung vàng.</small>
  </section>
}
