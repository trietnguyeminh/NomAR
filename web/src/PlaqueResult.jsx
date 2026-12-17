export default function PlaqueResult({ data }) {
  const p = data.plaque
  if (p.hybrid && p.status === 'voted') {
    const h = p.hybrid
    const active = h.reads.find(r => r.model === (h.selected ?? h.reason))
    const chars = active?.characters ?? p.characters
    return <section className="plaque" data-testid="plaque-result">
      <div className="plaque-top">{h.selected ? 'Bạn chọn · ' : ''}{active?.model === 'fusion' ? 'Kết hợp từng chữ' : active?.model === 'server' ? 'V5 Server' : 'V6 Medium'}
        <span>{h.reads.length >= 2 || h.segments?.some(s => s.isolated.server) ? 'Đã đối chiếu' : 'Một lượt đọc'}{data.roi?.length === 8 && ' · Đã nắn ảnh'}</span>
      </div>
      <div className="reading">{chars.map((c,i)=>
        <div key={i} className={(c.low || c.different || p.review.includes(i))?'check':''}>
          <b lang="zh-Hant">{c.char}</b><span>{c.reading}</span>
          {active?.characters && <small>
            {c.score == null ? 'Thiếu điểm' : c.score.toFixed(3)}
            {c.low && <strong>Điểm thấp</strong>}
            {c.different && <strong>Khác kết quả</strong>}
          </small>}
        </div>)}</div>
      {!data.text && <p>Chưa đọc được chữ. Thử chỉnh lại bốn góc.</p>}
      {active?.characters && <small>Điểm OCR dưới 0,80 cần kiểm tra. Điểm cao vẫn có thể sai.</small>}
      {(p.review.length>0 || chars.some(c => c.low || c.different)) &&
        <p className="attention">Đối chiếu chữ màu vàng với ảnh. Nếu độ dài khác nhau, kiểm tra cả dòng.</p>}
      {h.segments?.length > 0 && <details data-testid="segments">
        <summary>Tách {h.segments.length} chữ · {h.segments.filter(s=>s.before!==s.after).length} thay đổi tự động</summary>
        <p>Các ô theo chiều đọc. Chỉ đọc lại những vị trí chưa chắc chắn. Điểm kết hợp là điểm hỗ trợ, không phải xác suất.</p>
        {h.segments.map(s=><div className="model-read" key={s.index}>
          <b>{s.index+1} · {s.before}{s.before!==s.after && ' → '+s.after}</b>
          <small>{s.isolated.server
            ? 'V6 '+(s.isolated.medium.text||'∅')+' · V5 '+(s.isolated.server.text||'∅')
            : 'Giữ chữ trên dòng'}</small>
        </div>)}
      </details>}
      <details data-testid="model-reads"><summary>Xem từng mô hình đọc gì</summary>
        {h.reads.map(r=><div key={r.model} className="model-read"><small>{r.model==='fusion'?'Kết hợp từng chữ':r.model==='medium'?'V6 Medium':'V5 Server'}</small><b>{r.text||'Trống'}</b></div>)}
      </details>
    </section>
  }
  if (p.status === 'ocr_box') {
    return <section className="plaque" data-testid="ocr-proposal">
      <div className="plaque-top">Gợi ý từ {p.detected_boxes} hộp OCR</div>
      <strong className="suggested-text" lang="zh-Hant">{data.text}</strong>
      <div>{data.phien_am}</div>
      <small>Kiểm tra hai đầu dòng. Nếu chọn nhầm biển, hãy chỉnh khung bằng tay.</small>
    </section>
  }
  if (p.status !== 'selected' && p.status !== 'voted') {
    return <p className="banner mock" role="status">
      {p.status === 'weak_read' ? 'Các lượt đọc chưa đủ rõ.' : 'Chưa tìm thấy dòng chữ ngang nổi bật.'}
      {' '}Đang hiển thị mọi chữ trong {data.roi ? 'vùng chọn' : 'ảnh'}. Hãy thử chỉnh khung sát dòng chữ.
    </p>
  }
  const reverse = data.huong === 'phai_sang_trai'
  const ambiguous = p.characters.filter(c => c.alternatives.length > 1)
  const voted = p.status === 'voted'
  const others = p.candidates?.slice(1, 4) ?? []
  return (
    <section className="plaque" data-testid="plaque-result" aria-label="Kết quả hoành phi">
      <div className="plaque-top">Dòng chính · {reverse ? 'Đã đọc từ phải sang trái' : 'Đã đọc từ trái sang phải'}
        <span>{voted ? 'Đối chiếu từng chữ · v5 + v6' : p.views + ' lượt đọc'}</span>
      </div>
      <div className="reading">
        {p.characters.map((item, i) =>
          <div key={i} className={p.review.includes(i) ? 'check' : ''}>
            <b lang="zh-Hant">{item.char}</b>
            <span>{item.reading}</span>
          </div>)}
      </div>
      {p.review.length > 0 && <p className="attention">Kiểm tra chữ màu vàng. Đây là vị trí đã thay đổi, có cách đọc khác hoặc còn ít bằng chứng.</p>}
      {p.traditional && p.traditional !== data.text && <p>Gợi ý phồn thể theo Unihan <strong lang="zh-Hant">{p.traditional}</strong></p>}
      {ambiguous.length > 0 && <p>Chữ có nhiều âm · {ambiguous.map(c => c.char+' '+c.alternatives.join(' / ')).join(' · ')}</p>}
      {voted ? <details data-testid="model-reads">
        <summary>Xem từng mô hình đọc gì</summary>
        <div className="model-read"><small>Đọc kỹ · v5</small><b>{p.ensemble.base_text || 'Trống'}</b></div>
        {p.ensemble.reads.map(r => <div key={r.model+r.view} className="model-read">
          <small>v6 {r.model === 'medium' ? 'Medium' : 'Small'} · {r.view === 'color' ? 'màu' : 'tăng tương phản'}</small>
          <b lang="zh-Hant">{r.text || 'Trống'}</b>
        </div>)}
        <p>Kết quả kết hợp · <b>{data.text}</b> · {data.phien_am}</p>
        <small>Mỗi mô hình chỉ góp một lượt cho mỗi vị trí. Hãy so lại với ảnh gốc, kể cả khi các mô hình đồng ý.</small>
      </details> : <details>
        <summary>Đối chiếu các lượt đọc</summary>
        <p>Dòng gốc chưa xử lý màu · <b>{p.crop_text || 'Không nhận ra chữ'}</b> · {p.crop_phien_am}</p>
        <p>Đã chọn · <b>{data.text}</b> · {data.phien_am}</p>
        {others.map(c => <p key={c.text}>Khả năng khác · <b>{c.doc_text}</b> · {c.phien_am}</p>)}
        <small>{p.model} · Các đánh dấu chỉ hỗ trợ rà soát. Những chữ còn lại cũng có thể sai.</small>
      </details>}
    </section>
  )
}
