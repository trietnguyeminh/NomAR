import { fontSizeFor, labelPosition, referenceSize } from './lib/geometry.js'

const FONT = '"Noto Serif CJK SC","Songti SC","PingFang SC","Microsoft JhengHei","SimSun",serif'

// Hiển thị frame đã chụp làm nền và vẽ polygon/chữ/phiên âm trong CÙNG một SVG.
// viewBox = kích thước ảnh mà polygon tham chiếu tới (image_width × image_height do server báo), nên overlay
// luôn khớp với ảnh dù CSS co giãn, letterbox hay object-fit thế nào. Overlay chỉ gắn với đúng frame này.
export default function ResultView({ frame, data, hideNonHan, showLabels, showPinyin }) {
  const ref = data ? referenceSize(data, frame) : { w: frame.w, h: frame.h, assumed: false, aspectMismatch: false }
  const fs = fontSizeFor(ref.w)
  const boxes = data
    ? data.boxes.map((b, i) => ({ b, i })).filter(({ b }) => !(hideNonHan && b.la_han === false))
    : []

  return (
    <div>
      {data && ref.assumed && (
        <p className="warn">Server không trả image_width/height; giả định polygon theo kích thước ảnh đã gửi ({frame.w}×{frame.h}).</p>
      )}
      {data && ref.aspectMismatch && (
        <p className="warn">Tỷ lệ ảnh server báo khác ảnh đã gửi — overlay có thể lệch.</p>
      )}
      <svg
        data-testid="stage"
        className="stage"
        viewBox={`0 0 ${ref.w} ${ref.h}`}
        style={{ aspectRatio: `${ref.w} / ${ref.h}` }}
        role="img"
        aria-label="Khung hình đã chụp kèm vùng chữ nhận dạng"
      >
        <image href={frame.url} x="0" y="0" width={ref.w} height={ref.h} preserveAspectRatio="none" />
        {data?.roi && <rect x={data.roi[0]} y={data.roi[1]} width={data.roi[2]-data.roi[0]} height={data.roi[3]-data.roi[1]}
          fill="none" stroke="#ffd64c" strokeWidth="2" strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />}
        {boxes.map(({ b, i }) => {
          const pts = b.points.map((p) => p.join(',')).join(' ')
          const label = `${i + 1}. ${b.doc_text}${showPinyin && b.phien_am ? ' – ' + b.phien_am : ''}`
          const pos = labelPosition(b.points, ref.w, ref.h, fs, [...label].length * 0.9)
          return (
            <g key={i} data-testid="box" data-index={i}>
              <polygon points={pts} className="poly" vectorEffect="non-scaling-stroke" />
              {showLabels && (
                <text
                  x={pos.x}
                  y={pos.y}
                  fontSize={fs}
                  fontFamily={FONT}
                  fill="#fff"
                  stroke="#000"
                  strokeWidth={fs / 5}
                  strokeLinejoin="round"
                  paintOrder="stroke"
                >
                  {label}
                </text>
              )}
            </g>
          )
        })}
      </svg>
    </div>
  )
}
