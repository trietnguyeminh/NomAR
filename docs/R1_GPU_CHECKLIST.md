# R1 — Checklist chạy GPU (người phụ trách, ~15–25 phút)

> **Launcher EXP-09:** `server/colab_launcher.ipynb` hiện khởi động toàn bộ web + API cùng một địa chỉ HTTPS, dựng Unihan và mặc định `book` (V6 Medium + EXP-09). `plaque` chọn V6 Small; `baseline` chọn V5 Server. Live AR vẫn gọi baseline tường minh. Xem [hướng dẫn mới](RESEARCH-DEMO.md) thay cho các số cell/cấu hình launcher cũ bên dưới.


Mục tiêu: có **log suy luận OCR thật trên GPU NVIDIA** cho PaddleBackend. Agent không có GPU NVIDIA trên máy local
(chỉ Intel Arc), nên bước này cần bạn.

## Trước khi chạy
1. **Push nhánh `demo`** (hoặc nhánh bạn muốn) lên GitHub — phải chứa `server/` (gồm `app.py`, `ocr_backend.py`,
   `smoke_test.py`, `colab_launcher.ipynb`, `requirements.txt`). Agent không tự push. Nếu dùng nhánh khác, sửa `BRANCH` ở cell 1.
2. Mở `server/colab_launcher.ipynb` trên Colab (hoặc Kaggle).
3. Bật GPU: Colab → Runtime → Change runtime type → GPU (T4 trở lên). Kaggle → Accelerator → GPU và bật Internet.

## Chạy
4. Run từng cell **từ trên xuống** (cell 1 → 14). Cell nào in `BLOCKED: ...` → **dừng**, copy nguyên văn thông báo gửi lại.
   Bước cài wheel `paddlepaddle-gpu` nặng ~2 GB, mất vài phút.
5. Cell 8 (smoke test backend) và cell 10 (`/info` + `/ocr` qua localhost) là bằng chứng chính:
   cần thấy `actual_device: gpu:0`, `device_label: GPU`, `mock: False`, `VERIFIED_GPU_INFERENCE`.
6. Cell 11 in URL cloudflared — dán vào ô URL của trang web để demo camera. **Không** commit/chia sẻ công khai URL này.
7. Cell 13 tải `nomar_evidence.zip` về.

## Gửi lại cho agent
- File `nomar_evidence.zip` (giải nén vào `results/evidence/gpu_launcher_<ngày>/`) **hoặc** dán nội dung:
  `nvidia_smi_before_install.txt`, `paddle_cuda_check.json`, `gpu_smoke_backend.json`, `info_localhost.json`, `ocr_localhost.json`.
- Tên GPU/loại runtime, thời điểm chạy, và mọi cell lỗi (nguyên văn).

## Nếu không có GPU
Ghi `BLOCKED` (đúng thực tế). Không dùng CPU để báo đạt P0. Muốn demo dự phòng: đặt `DEVICE = "cpu"` ở cell 1 —
kết quả gắn `CPU_FALLBACK` và không được gộp với số GPU.
