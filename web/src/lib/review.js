// Project a model choice onto the displayed/exported response without mutating
// the API result. Returning to automatic always restores that original object.
export function selectReading(data, model) {
  const h = data?.plaque?.hybrid
  const row = h?.reads?.find(r => r.model === model)
  if (!row?.text || !row.characters || !h.points) return data
  const points = h.points
  const center = axis => points.reduce((s, p) => s + p[axis], 0) / points.length
  const raw = data.huong === 'phai_sang_trai' ? Array.from(row.text).reverse().join('') : row.text
  const box = { points, text: raw, doc_text: row.text, score: null, doc: false,
    cx: center(0), cy: center(1), la_han: /\p{Script=Han}/u.test(raw),
    meaning: row.meaning ?? null, phien_am: row.phien_am, phien_am_coverage: row.coverage }
  const review = row.characters.flatMap((ch, i) => ch.low || ch.different ? [i] : [])
  return { ...data, text: row.text, meaning: box.meaning, phien_am: row.phien_am, phien_am_coverage: row.coverage,
    boxes: [box], plaque: { status: 'voted', requested: 'hybrid', review,
      characters: row.characters, hybrid: { ...h, selected: model, automatic_text: data.text } } }
}
