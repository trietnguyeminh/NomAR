export function RegionChoices({ frame, regions, onRead, busy, roi }) {
  if (!regions?.length) return null
  return <details className="plaque region-choices" data-testid="regions">
    <summary>Chọn vùng khác · {regions.length} vùng chữ</summary>
    <p>Bấm vào ảnh cắt để nắn và đọc lại. Chữ gợi ý có thể sai.</p>
    <div className="region-list">{regions.map((region, i) => {
      const xs = region.roi.filter((_, j) => j % 2 === 0)
      const ys = region.roi.filter((_, j) => j % 2 === 1)
      const x = Math.min(...xs), y = Math.min(...ys)
      return <button key={i} disabled={busy} aria-pressed={roi?.join() === region.roi.join()}
        data-testid={'region-'+i} onClick={() => onRead(region.roi)}>
        <svg aria-hidden="true" viewBox={[x,y,Math.max(...xs)-x,Math.max(...ys)-y].join(' ')}>
          <image href={frame.url} width={frame.w} height={frame.h} />
          <polygon points={region.roi.join(' ')} fill="none" stroke="#feca68" strokeWidth="2" vectorEffect="non-scaling-stroke"/>
        </svg>
        <span>Vùng {i+1} · {region.preview || 'Chưa rõ chữ'}</span>
      </button>
    })}</div>
  </details>
}

export function ModelChoices({ data, busy, onChoose }) {
  const h = data?.plaque?.hybrid
  const rows = h?.reads?.filter(r => r.characters && r.text) ?? []
  if (!h?.points || !rows.length || (h.reason !== 'fallback' && new Set(rows.map(r => r.text)).size < 2)) return null
  return <section className="plaque model-options" data-testid="model-options">
    <b>{h.reason === 'fallback' ? 'Các cách đọc chưa chắc chắn' : 'Các phương án đọc khác nhau'}</b>
    <p>So với ảnh gốc rồi chọn cả dòng. Phiên âm và nhãn ảnh sẽ đổi theo.</p>
    <div className="row wrap">{rows.map(row =>
      <button key={row.model} data-testid={'choose-'+row.model} disabled={busy}
        aria-pressed={(h.selected ?? h.reason) === row.model} onClick={() => onChoose(row.model)}>
        {row.model === 'fusion' ? 'Kết hợp từng chữ' : row.model === 'medium' ? 'V6 Medium' : 'V5 Server'} · <b>{row.text}</b>
        <small>{row.phien_am}</small>
      </button>)}
      {h.selected && <button disabled={busy} data-testid="default-reading" onClick={() => onChoose(null)}>Dùng lại đề xuất</button>}
    </div>
  </section>
}
