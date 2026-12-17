import { useState } from 'react'
import { fetchJson } from './lib/api.js'

const labels = { name: 'Tên ghi trên biển', hall: 'Nơi thờ', phrase: 'Dịch nghĩa' }

function Gloss({ value }) {
  return <p><strong>{labels[value.kind]}</strong> · {value.vi}</p>
}

export default function Meaning({ data, base }) {
  const [query, setQuery] = useState(data.text.slice(0, 128))
  const [answer, setAnswer] = useState(null)
  const [busy, setBusy] = useState(false)
  if (!Object.hasOwn(data, 'meaning')) return null

  async function search(event) {
    event.preventDefault()
    if (!query.trim() || busy) return
    setBusy(true)
    setAnswer(null)
    try {
      setAnswer(await fetchJson(base, '/meaning?text=' + encodeURIComponent(query.trim())))
    } catch {
      setAnswer({ error: true })
    } finally {
      setBusy(false)
    }
  }

  const hits = data.boxes.filter(b => b.meaning)
  return <section className="meaning" data-testid="meaning">
    <small>TỪ ĐIỂN HOÀNH PHI · THAM KHẢO</small>
    {data.meaning ? <Gloss value={data.meaning} /> : hits.length ?
      hits.map((b, i) => <div key={i}><b>{b.doc_text}</b><Gloss value={b.meaning} /></div>) :
      <p>Chưa có nghĩa cho cụm này. Hãy kiểm tra chữ và chiều đọc.</p>}
    <small>Đối chiếu chữ với ảnh. Tên trên biển có thể khác tên thường gọi.</small>
    <details>
      <summary>Tra cụm khác hoặc sửa chữ để tra lại</summary>
      <form className="row wrap" onSubmit={search}>
        <input className="grow" aria-label="Cụm chữ cần tra" maxLength={128} value={query}
          disabled={busy} onChange={e => { setQuery(e.target.value); setAnswer(null) }} />
        <button disabled={busy || !query.trim()}>{busy ? 'Đang tra…' : 'Tra nghĩa'}</button>
      </form>
      <div role="status">{answer && (answer.error ? 'Không kết nối được từ điển.' :
        answer.meaning ? <Gloss value={answer.meaning} /> : 'Chưa có mục phù hợp.')}</div>
      <small>Tra riêng, không thay đổi kết quả OCR hoặc tệp JSON.</small>
    </details>
  </section>
}
