# Chạy EXP09 (giữ nguyên quy trình V5)

## 1. Khởi động máy chủ trên Kaggle / Colab

Mở `server/colab_launcher.ipynb` của nhánh cần chạy. Kaggle: Settings → Accelerator → GPU (T4) và Internet On; Colab: Runtime → Change runtime type → GPU. Không Add Input. Bấm **Run All** trong phiên tương tác.

- Mặc định `OCR_PROFILE = "exp09"`: PP-OCRv6 Medium det + rec, gom cột khi đọc phải sang trái.
- Muốn V5 gốc: `OCR_PROFILE = "baseline"` trong một phiên GPU mới; không dùng hai server cùng cổng. Backend chạy 1 worker trên GPU đầu tiên, không tự chuyển CPU.
- `SOURCE = "auto"`: lấy mã repo chính main; nếu repo chính chưa chứa EXP09 thì in thông báo và lấy đúng commit đã nghiệm thu `22425dcc0c9208dfa91e2fa1deef071a630c7e93` trên fork. Đặt `SOURCE = "main"` để bắt buộc repo chính sau merge, hoặc `SOURCE = "review"` để kiểm thử đúng commit trước merge. Commit thực tế và hash ảnh được ghi vào gói bằng chứng.
- Giữ môi trường Python 3.12 riêng, PaddlePaddle 3.2.0 (cu118), PaddleOCR 3.7.0; không trộn wheel CPU/GPU.
- Cell kiểm thử localhost xác minh mô hình, GPU, phiên âm, kết quả OCR và tọa độ. Cell Cloudflare in URL; trạng thái `PASS` chỉ khi /health, /info, /ocr qua tunnel đều đạt. Nếu lỗi mạng, không dừng API; kiểm tra lại cell tunnel hoặc /health và /info trên máy cá nhân. Không công bố hoặc commit URL; hết phiên thì URL hết hiệu lực.

## 2. Chạy giao diện web như V5 (Windows)

Nếu đã clone repo nhóm, thư mục làm việc sạch và đang trên main, cập nhật sau khi PR merge:

```powershell
git pull --ff-only origin main
cd web
npm.cmd ci
npm.cmd run dev -- --port 5173 --strictPort
```

Nếu origin là fork cá nhân, lấy main từ remote upstream (kiểm tra `git remote -v` trước; thêm upstream trỏ remiyoo/NomAR nếu chưa có). Nếu cần thử PR trước merge, web trên main vẫn dùng được vì EXP09 giữ API tương thích, không sửa web.

Mở http://localhost:5173; dán URL Cloudflare vào ô URL server, bấm **Kiểm tra server**. /info phải trả backend paddle, mock false, actual_device gpu:0, models PP-OCRv6_medium_det / PP-OCRv6_medium_rec và ocr_profile exp09. Chọn tải ảnh hoặc chụp camera như V5. Giữ phiên Kaggle và terminal web đang mở. Khi xong mới đặt STOP_SERVER=True và chạy riêng cell dừng. Nếu PowerShell chặn npm.ps1, dùng npm.cmd như trên, không cần hạ chính sách bảo mật.

## 3. Đánh giá lại trên cùng bộ dữ liệu

Từ gốc repo chính (có data/ và eval/), cài client đánh giá, không cần cài PaddleOCR trên máy chạy client:

```powershell
py -3 -m venv .venv-eval
$py = ".\.venv-eval\Scripts\python.exe"
& $py -m pip install requests pillow opencc-python-reimplemented
$api = Read-Host "Nhap URL API dang chay"
& $py -m eval.detection_eval --server $api --iou 0.5 --out-dir results/ab/detection
& $py -m eval.run_eval --api $api --labels data/test-set/Label.txt --include-synths --tag exp09 --out results/ab/testset
& $py -m eval.run_eval --api $api --format nom_csv --labels data/nom/label.csv --images . --tag exp09 --out results/ab/hoanhphi
```

Không bật include-photometric cho Detection: số trên slide là 15 ảnh gốc (182 khung nhãn), IoU hình chữ nhật bao ≥ 0,5, ghép tham lam 1-1. CER thô gộp số thao tác sửa trên tổng ký tự nhãn; không thay bằng CER đã chuẩn hóa. Muốn so với số độ trễ dưới đây phải gọi API nội bộ từ Kaggle, không dùng thời gian qua tunnel từ PowerShell.

## 4. Kết quả A/B ngày 18/12/2026

Nguồn kiểm thử: [bằng chứng tóm tắt và bản ghi theo ảnh](../results/exp09_ab_20261218.json). Hai bản chạy trên Tesla T4, cùng phiên bản Paddle/PaddleOCR, ảnh và nhãn đối chiếu giống nhau. Không lỗi API (15/15 ảnh Detection, 90/90 ảnh test-set, 13/13 hoành phi), mock=false, nhãn chưa thẩm định độc lập (UNVERIFIED).

| Chỉ số | V5 Server | V6 Medium + EXP09 |
|---|---:|---:|
| Detection Precision | 83,93% | 83,25% |
| Detection Recall | 77,47% | 87,36% |
| Detection F1 | 80,57% | 85,25% |
| IoU TB cặp ghép | 0,802 | 0,797 |
| TP / predicted / GT | 141 / 168 / 182 | 159 / 191 / 182 |
| CER thô 90 ảnh | 33,07% (4423/13374) | 20,33% (2719/13374) |
| CER chuẩn hóa NFKC + Han-only + S2T 90 ảnh | 30,28% | 17,22% |
| CER thô 13 hoành phi | 58,82% (30/51) | 80,39% (41/51) |
| CER chuẩn hóa 13 hoành phi | 52,94% | 50,98% |
| Server mean 90 ảnh | 176,3 ms | 173,8 ms |
| Server mean 13 hoành phi | 74,7 ms | 55,5 ms |
| Tổng thời gian request **nội bộ** 90 ảnh (mean) | 180,6 ms | 177,8 ms |

EXP09 tốt hơn 89/90 ảnh test-set về CER thô, F1 tăng 4,68 điểm phần trăm; CER thô 90 ảnh giảm 12,74 điểm phần trăm (38,53% tương đối). **Không cải thiện đồng đều:** hoành phi CER thô tăng 21,57 điểm phần trăm; một ảnh nhận đúng 4 chữ nhưng chèn thêm 13 ký tự ngoài nhãn. Không dùng chuẩn hóa để che nhược điểm. Giữ cấu hình baseline làm phương án dự phòng. Không tuyên bố đã đo độ trễ Cloudflare mới, hay độ chính xác dịch nghĩa/phiên âm.

## 5. Tương thích và phạm vi

Giữ API /health, /info, POST /ocr, kiểu tọa độ khung, Unihan và chiều đọc trái sang phải cũ; bổ sung OCR profile / order_reason trong backend. Không sửa React, không đổi thuật toán theo dõi live AR. Các số liệu tracking 300 khung mô phỏng là kết quả cũ với bộ phát hiện giả lập, không phải đánh giá thực địa mới.

Launcher này được chuyển từ notebook A/B đã chạy thực tế và đã kiểm tra cú pháp, nhưng bản sửa cơ chế checkout + xử lý tunnel chưa được chạy toàn bộ lại trên GPU. Cần reviewer chạy Run All và xác nhận URL bằng frontend trước merge. Không trộn PR này với PR #7 (chỉnh vùng / tra nghĩa); nếu tích hợp cả hai, đối chiếu xung đột riêng.
