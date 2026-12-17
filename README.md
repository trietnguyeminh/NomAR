# NomAR

OCR Hán–Nôm theo hướng **Augmented Reality (snapshot)**: chụp một khung hình từ camera (hoặc tải ảnh) → PaddleOCR (V5 đối chứng hoặc V6) → sắp thứ tự đọc → phiên âm Hán–Việt → vẽ polygon/chữ/phiên âm lên **đúng khung hình đã chụp**.
Đây không phải theo dõi thời gian thực liên tục. Trạng thái bằng chứng: xem [`results/SUMMARY.md`](results/SUMMARY.md) (GPU và camera thật hiện **chưa được xác minh**).

```mermaid
flowchart LR
  Cam[Camera / ảnh tải lên<br/>web React] -- frame JPEG --> API[FastAPI /ocr]
  API --> B{Backend}
  B -- fake --> F[FakeBackend MOCK]
  B -- paddle --> P[PaddleOCR V5 / V6<br/>gpu:0 hoặc cpu]
  F & P --> O[sắp thứ tự đọc] --> H[phiên âm Unihan]
  H -- JSON + image_width/height --> Cam
  Cam -- vẽ SVG trên frame đã chụp --> UI[overlay khớp frame]
```

## Chạy thử với FakeBackend (không cần GPU/mạng model)
```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r server/requirements-dev.txt   # Linux/Mac: .venv/bin/python
.venv/Scripts/python -m server.build_unihan                      # tải Unihan (~8 MB) → server/data/ (không commit)
NOMAR_OCR_BACKEND=fake .venv/Scripts/python -m uvicorn server.app:app --port 8000
cd web && npm install && npm run dev                             # mở http://localhost:5173, nhập http://localhost:8000
.venv/Scripts/python -m pytest -q && (cd web && npm test)        # test offline
```
FakeBackend trả kết quả cố định, được gắn nhãn **MOCK** ở `/info`, `/ocr` và trên giao diện.

## Chạy ứng dụng EXP-09 trên GPU (Colab/Kaggle)
Mở [server/colab_launcher.ipynb](server/colab_launcher.ipynb), bật GPU NVIDIA và Internet rồi Run All trong phiên tương tác. Notebook tải đúng commit triển khai, dựng Unihan, build React, khởi động FastAPI, kiểm tra OCR thật qua HTTP và mở URL HTTPS chứa cả web lẫn API. Không cần Add Input hay chạy frontend riêng. Mặc định sách cổ = V6 Medium + gom cột EXP-09; chọn Hoành phi = V6 Small; V5 Server vẫn là đối chứng. Một worker trên một GPU; không tự fallback CPU. Benchmark dev60 chạy qua API, không dùng 70 trang giữ riêng. Xem [hướng dẫn launcher](docs/RESEARCH-DEMO.md). URL tunnel tạm thời không đưa vào Git. Save Version kết thúc sẽ dừng dịch vụ; dùng phiên tương tác để demo.

## Camera
Chỉ chạy ở secure context (`localhost` hoặc HTTPS). Kiểm tra trên thiết bị thật theo [`docs/R2_CAMERA_CHECKLIST.md`](docs/R2_CAMERA_CHECKLIST.md).

## Đánh giá
`python -m eval.run_eval --api URL --labels data/test-set/Label.txt --include-synths --out results/` và `python -m eval.latency_sweep --api URL --image <ảnh> --out results/`. Nhãn hiện có đều `UNVERIFIED`.

## Trạng thái và kết quả
- **Báo cáo cuối:** [`docs/FINAL_REPORT.md`](docs/FINAL_REPORT.md) (kiến trúc, kết quả, xác nhận, hạn chế, tái lập).
- **P0 Snapshot MVP:** PASS — [`docs/MVP_GATE.md`](docs/MVP_GATE.md).
- **P1 Live AR (chức năng):** PASS trong phạm vi đóng băng — [`docs/LIVE_AR_GATE.md`](docs/LIVE_AR_GATE.md).
- **P1 T5 nghiên cứu đầy đủ:** NOT_RUN / DEFERRED (chưa có clip video thật; thu hẹp phạm vi có chủ đích).
- Số liệu có nguồn: [`results/SUMMARY.md`](results/SUMMARY.md). Trạng thái cuối và hạng mục chờ: [`docs/TASK_STATUS.md`](docs/TASK_STATUS.md).

**Live AR (thử nghiệm):** theo dõi cục bộ giữa các lần OCR theo chu kỳ; không phải nhận dạng thời gian thực. Đánh giá theo dõi là tổng hợp (SYNTHETIC), dữ liệu tại [`results/tracking/`](results/tracking/).

## Tài liệu
[API](docs/API.md) · [Metric](docs/METRICS.md) · [Giới hạn](docs/LIMITATIONS.md) · [Demo runbook](docs/DEMO_RUNBOOK.md) · [QA](docs/QA.md) · [Repo map](docs/REPO_MAP.md) · [Nhật ký](docs/AGENT_LOG.md) · [Trạng thái](docs/TASK_STATUS.md)

## Dữ liệu
`data/` (NomNaOCR, `test-set`, `nom/`) và `synth_images.py` là dữ liệu gốc của nhóm; không sửa/di chuyển. Không commit weights, video, `.env`, URL tunnel.
