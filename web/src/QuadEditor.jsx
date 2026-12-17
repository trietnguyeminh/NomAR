import { useRef, useState } from 'react'

const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x))
const rectangle = (x,y,r,b) => [[x,y],[r,y],[r,b],[x,b]]
const names = ['Trên trái','Trên phải','Dưới phải','Dưới trái']

export function QuadEditor({ frame, data, busy, onRead, onCancel }) {
  const {w,h} = frame
  function initial() {
    const roi = data?.roi
    if (roi?.length === 8) return names.map((_,i) => roi.slice(i*2,i*2+2))
    if (roi) return rectangle(...roi)
    const points = data?.boxes?.length === 1 && data.boxes[0].points
    return (points || rectangle(w*.1,h*.33,w*.9,h*.67)).map(([x,y]) =>
      [clamp(Math.round(x),0,w),clamp(Math.round(y),0,h)])
  }
  const [pts,set] = useState(initial)
  const drag = useRef(null)
  const valid = pts.every(([x,y],i) => {
    const [a,b] = pts[(i+1)%4], [c,d] = pts[(i+2)%4]
    return Math.hypot(a-x,b-y) >= (i%2 ? 16 : 24) && (a-x)*(d-b)-(b-y)*(c-a) >= 100
  })
  function point(e) {
    const box = e.currentTarget.getBoundingClientRect()
    return [clamp(Math.round((e.clientX-box.left)*w/box.width),0,w),
      clamp(Math.round((e.clientY-box.top)*h/box.height),0,h)]
  }
  function begin(e) {
    if (busy || drag.current || e.button !== 0) return
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = {id:e.pointerId, start:point(e), pts, op:e.target.dataset.op ?? 'draw'}
  }
  function move(e) {
    const d = drag.current
    if (!d || e.pointerId !== d.id || busy) return
    const [x,y] = point(e), [a,b] = d.start
    if (d.op === 'draw') set(rectangle(Math.min(x,a),Math.min(y,b),Math.max(x,a),Math.max(y,b)))
    else if (d.op === 'move') {
      const xs=d.pts.map(p=>p[0]), ys=d.pts.map(p=>p[1])
      const dx=clamp(x-a,-Math.min(...xs),w-Math.max(...xs))
      const dy=clamp(y-b,-Math.min(...ys),h-Math.max(...ys))
      set(d.pts.map(([u,v])=>[u+dx,v+dy]))
    } else set(d.pts.map((p,i)=>i===Number(d.op)?[x,y]:p))
  }
  return <section className="region" data-testid="editor">
    <b>Chỉnh bốn góc · Nắn phối cảnh</b>
    <p>Kéo từng góc sát dòng chữ. Kéo bên trong để di chuyển, kéo từ ngoài để vẽ lại.</p>
    <div className="region-canvas" data-testid="region-canvas" style={{width:'min(100%, '+(65*w/h)+'vh)'}}
      onPointerDown={begin} onPointerMove={move} onLostPointerCapture={e=>{if(drag.current?.id===e.pointerId)drag.current=null}}>
      <img src={frame.url} alt="Ảnh để chỉnh bốn góc" draggable={false}/>
      <svg viewBox={'0 0 '+w+' '+h} style={{position:'absolute',inset:0,width:'100%',height:'100%'}}>
        <polygon data-op="move" points={pts.map(p=>p.join(',')).join(' ')} stroke={valid?'#ffdc42':'#ff5555'}
          strokeWidth="2" vectorEffect="non-scaling-stroke" fill="#ffd9001a" style={{cursor:'move'}}/>
      </svg>
      {pts.map(([x,y],i)=><span key={i} className="corner" data-op={i} title={names[i]}
        style={{left:x/w*100+'%',top:y/h*100+'%'}}/>)}
    </div>
    <details><summary>Chỉnh tọa độ theo điểm ảnh</summary>
      {pts.map((p,i)=><div key={i} className="row wrap">{names[i]} {p.map((v,j)=>
        <label key={j}>{j?'Y':'X'} <input type="number" min="0" max={j?h:w} value={v} disabled={busy}
          onChange={e=>set(pts.map((q,k)=>i===k?q.map((z,l)=>j===l?clamp(Math.round(Number(e.target.value)),0,j?h:w):z):q))}/></label>)}</div>)}
    </details>
    {!valid && <p role="alert">Khung cần lồi, không chéo cạnh, rộng ít nhất 24 px và cao 16 px.</p>}
    <div className="row wrap">
      <button className="primary" data-testid="read-region" disabled={!valid || busy} onClick={()=>onRead(pts.flat())}>Nắn và đọc vùng chọn</button>
      <button disabled={busy} onClick={()=>set(initial())}>Đặt lại khung</button>
      <button disabled={busy} onClick={onCancel}>Quay lại</button>
    </div>
  </section>
}