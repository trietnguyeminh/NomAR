import test from 'node:test'
import assert from 'node:assert/strict'
import { selectReading } from './review.js'

test('select another reading and revert without changing the original API result', () => {
  const row = { model: 'server', text: '國恩寺', phien_am: 'quốc ân tự', coverage: 1,
    characters: [{}, { different: true }, { low: true }] }
  const data = { text: '國思寺', huong: 'phai_sang_trai', roi: [1,2,31,2,31,20,1,20],
    plaque: { hybrid: { reason: 'medium', reads: [row], points: [[1,2],[31,2],[31,20],[1,20]] } } }
  const result = selectReading(data, 'server')
  assert.equal(result.boxes[0].text, '寺恩國')
  assert.equal(result.boxes[0].doc_text, result.text)
  assert.equal(result.boxes[0].phien_am, 'quốc ân tự')
  assert.equal(result.boxes[0].cx, 16)
  assert.deepEqual(result.roi, data.roi)
  assert.deepEqual(result.plaque.review, [1,2])
  assert.equal(result.plaque.hybrid.automatic_text, '國思寺')
  assert.equal(data.text, '國思寺')
  assert.equal(selectReading(data, null), data)
  assert.equal(selectReading(data, 'missing'), data)
})

test('preserve codepoints outside the BMP when reversing a selected reading', () => {
  const row = {model:'server', text:'𠀀字', characters:[{},{}]}
  const data = {huong:'phai_sang_trai', plaque:{ hybrid:{ reads:[row], points:[[1,2],[31,2],[31,20],[1,20]] }}}
  assert.equal(selectReading(data,'server').boxes[0].text, '字𠀀')
  assert.equal(selectReading({...data,huong:'trai_sang_phai'},'server').boxes[0].text, '𠀀字')
})

test('a manual OCR choice replaces or clears the automatic meaning', () => {
  const row = {model:'server', text:'國恩寺', characters:[]}
  const data = {meaning:{vi:'khác'}, plaque:{hybrid:{reads:[row],points:[[0,0],[4,0],[4,3],[0,3]]}}}
  assert.equal(selectReading(data,'server').meaning, null)
  row.meaning = {vi:'Chùa Quốc Ân'}
  const result = selectReading(data,'server')
  assert.deepEqual(result.meaning, row.meaning)
  assert.deepEqual(result.boxes[0].meaning, row.meaning)
  assert.equal(data.meaning.vi, 'khác')
})
