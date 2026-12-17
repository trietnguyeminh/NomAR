# API — hợp đồng server NomAR (phiên bản `api_version: "1"`)

Nguồn sự thật: `server/app.py`, kiểm bằng `server/tests/test_api.py`. Hợp đồng cũ (notebook `nom_ar_demo.ipynb`) được giữ nguyên;
phiên bản này **chỉ thêm** trường và endpoint, nên `web/` hiện tại và `scripts/video_demo.py` không bị phá.

Server chạy: `uvicorn server.app:app --host 0.0.0.0 --port 8000` (từ thư mục gốc repo).

## Cấu hình (biến môi trường)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `NOMAR_OCR_BACKEND` | `fake` | `fake` = FakeBackend (**MOCK**, không phải PaddleOCR); `paddle` = PaddleBackend |
| `NOMAR_DEVICE` | `gpu:0` (chỉ paddle) | `gpu:0` hoặc `cpu`. Yêu cầu GPU mà không xác minh được GPU → **khởi tạo lỗi**, không tự fallback CPU. `cpu` được gắn nhãn `CPU_FALLBACK` |
| `NOMAR_UNIHAN_PATH` | `server/data/unihan_vi.json` | Bảng phiên âm, tạo bằng `python -m server.build_unihan`; thiếu file → mọi chữ ra `[?]`, `/info` báo `loaded:false` |
| `NOMAR_MAX_UPLOAD_MB` | `10` | Giới hạn kích thước upload (vượt → 413) |
| `NOMAR_MAX_PIXELS` | `40000000` | Giới hạn số điểm ảnh (vượt → 413) |
| `NOMAR_CORS_ORIGINS` | `*` | Danh sách origin, cách nhau dấu phẩy. Mặc định `*` vì API không dùng cookie/credential và URL tunnel đổi mỗi phiên; nên siết lại khi triển khai thật |
| `NOMAR_SKIP_DEVICE_CHECK` | (tắt) | `1` = bỏ qua việc từ chối khi không xác minh được GPU; `/info` vẫn báo `actual_device: "unverified"` |

## `GET /health`

`{"ok": true, "backend": "fake"|"paddle"}`

## `GET /info`

Cấu hình thực tế (được cache sau lần gọi đầu). Với `fake`: `mock: true`, `actual_device: "none (mock)"`, `device_label: "MOCK"`.
Với `paddle`:

| Trường | Ý nghĩa |
|---|---|
| `requested_device`, `actual_device` | Thiết bị yêu cầu và thiết bị **đã xác minh** sau suy luận thật; `"unverified"` nếu không xác minh được |
| `device_label` | `GPU` \| `CPU_FALLBACK` \| `UNVERIFIED` \| `MOCK` |
| `device_evidence` | `paddle_default_device`, `compiled_with_cuda`, `nvidia_smi_own_process_mib`, `gpu_used_mib_before_init`, `gpu_used_mib_after_inference`, `gpu_used_delta_mib` |
| `gpu_name`, `nvidia_driver` | từ `nvidia-smi` (chỉ khi yêu cầu GPU) |
| `cuda_runtime`, `cudnn`, `paddle_compiled_with_cuda` | từ Paddle |
| `paddle_version`, `paddleocr_version`, `python_version` | phiên bản thực tế |
| `models`, `options`, `enable_mkldnn` | model và tham số truyền vào PaddleOCR; `enable_mkldnn` chỉ áp dụng cho CPU (`null` với GPU) |
| `init_ms`, `first_inference_ms` | khởi tạo/tải model (cold start) và suy luận đầu tiên trên ảnh tổng hợp |
| `phien_am` | `entries`, `overrides`, `opencc_s2t`, `dictionary` (nguồn, phiên bản Unicode, `loaded`) |
| `limits`, `cors_origins`, `api_version` | giới hạn upload và cấu hình |

`actual_device = "gpu:N"` chỉ khi `paddle.is_compiled_with_cuda()` **và** (nvidia-smi gán bộ nhớ GPU cho đúng tiến trình này **hoặc** bộ nhớ GPU dùng tăng ≥ 200 MiB qua khởi tạo + suy luận). `is_compiled_with_cuda()` hay việc `nvidia-smi` thấy GPU là **không đủ**.

## `POST /ocr?huong=phai_sang_trai|trai_sang_phai`

Request: `multipart/form-data`, trường `file` = một ảnh (JPEG/PNG/...). Server áp dụng EXIF orientation trước khi suy luận.

Response 200:

```jsonc
{
  "boxes": [{
    "points": [[x,y],[x,y],[x,y],[x,y]],   // polygon, pixel của ảnh đầu vào (xem bên dưới)
    "text": "源思河饮",                       // chuỗi thô OCR trả (thứ tự trong ảnh)
    "doc_text": "饮河思源",                   // chuỗi theo thứ tự đọc (đã đảo nếu khung ngang chữ Hán, phải→trái)
    "score": 0.98,                           // null nếu backend không cung cấp
    "phien_am": "ẩm hà tư nguồn",
    "phien_am_coverage": 1.0,                // số chữ Hán tra được / tổng chữ Hán; null nếu khung không có chữ Hán
    "la_han": true,                          // khung chủ yếu là chữ Hán (> 50% ký tự không-khoảng-trắng)
    "doc": false,                            // khung dọc (cao > rộng)
    "cx": 0.0, "cy": 0.0                     // tâm khung (giữ từ hợp đồng cũ)
  }],
  "text": "…",                    // ghép doc_text theo thứ tự đọc
  "phien_am": "…",
  "phien_am_coverage": 1.0,
  "huong": "phai_sang_trai",
  "image_width": 442, "image_height": 694,
  "coordinate_space": "pixels of the decoded, EXIF-corrected input image",
  "latency_ms": 1234,             // tương thích cũ = round(inference_ms)
  "inference_ms": 1234.5,         // chỉ backend.predict, trong khóa suy luận
  "server_ms": 1250.1,            // từ khi handler bắt đầu đến lúc dựng xong dữ liệu (không gồm parse multipart, serialize JSON, mạng)
  "time_unit": "ms",
  "backend": "fake"|"paddle",
  "mock": true|false
}
```

Lỗi: `400` (file rỗng/ảnh không đọc được), `413` (quá lớn / quá nhiều điểm ảnh), `422` (thiếu file hoặc `huong` sai), `500` (backend lỗi, nội dung lỗi không lộ ra client; xem log server). Body lỗi dạng `{"detail": "..."}`.

### Tọa độ polygon (quan trọng cho overlay AR)

- `points` nằm trong hệ tọa độ **pixel của ảnh server nhận được sau khi áp dụng EXIF** — kích thước đúng bằng `image_width × image_height`. Gốc ở góc trên trái, x sang phải, y xuống dưới. Không bị normalize.
- PaddleBackend: tọa độ do PaddleOCR trả về theo ảnh đầu vào (kiểm trên ảnh 442×694: mọi điểm nằm trong ảnh). Nếu sau này server resize ảnh trước khi suy luận, phải đổi lại về hệ tọa độ này.
- Frontend phải vẽ theo tỷ lệ `image_width/height`, **sau** khi tính `object-fit`, letterbox, scale CSS và mirror. Chỉ vẽ lên đúng frame đã gửi.
- Client không gửi cờ mirror: nếu preview camera trước bị lật trong UI, frame gửi OCR phải là frame không lật (hoặc lật cả ảnh lẫn overlay giống nhau).

### Thứ tự đọc và chuỗi

- `phai_sang_trai`: sắp theo `(-cx, cy)`; khung **ngang chủ yếu chữ Hán** bị đảo chuỗi; khung dọc, chữ Latin/số giữ nguyên.
- `trai_sang_phai`: sắp theo `(cy, cx)`, không đảo chuỗi.
- Thay đổi so với notebook: notebook đảo cả khung ngang chữ Latin; bản này không đảo (theo plan T1).

### Phiên âm

Nguồn Unihan `kVietnamese`, lấy **âm đầu tiên**; giản thể→phồn thể qua OpenCC `s2t` khi không tra được; bổ sung thủ công `server/phien_am_overrides.tsv` (hiện chỉ 北→bắc). Chữ không tra được ra `[?]`. `phien_am_coverage` là tỷ lệ tra được, **không phải độ chính xác**. Âm đầu của Unihan có thể là âm thuần Việt (ví dụ 源 → nguồn).

## Đồng thời

Mỗi process serialize `backend.predict` bằng một `threading.Lock`. Không có bảo đảm gì giữa nhiều process/worker; chạy một worker.

## Đọc một vùng trong ảnh tĩnh

POST `/ocr?mode=precision&huong=phai_sang_trai&roi=20,10,280,90`. Tham số roi tùy chọn gồm bốn số nguyên trái, trên, phải, dưới trong ảnh tải lên sau khi xoay EXIF, tính theo pixel. Mép phải và dưới không thuộc vùng. Kích thước nhỏ nhất là 24 × 16. Trả 422 nếu khung không hợp lệ. Payload vẫn là ảnh đầy đủ. Phản hồi có roi khi đã áp dụng, giữ image_width và image_height của cả ảnh, trả points, cx, cy và glyphs trong hệ tọa độ toàn ảnh.

Trong hai chế độ plaque và precision, khi bộ tách nét không chọn được hàng, máy chủ thử chọn hộp ngang 3–8 chữ Hán. Trạng thái plaque.status bằng ocr_box cho biết dùng một hộp, detected_boxes là tổng số hộp và fallback_reason lưu lý do chuyển bước. Trường hợp này chỉ có một lần đọc theo hộp, không có candidates hoặc review. Nếu không có hộp phù hợp thì giữ no_line hoặc weak_read cùng toàn bộ kết quả vùng ảnh. Chế độ full không lọc hộp.

## Đối chiếu ký tự

Chế độ `mode=ensemble` dùng cùng ảnh, tham số roi và hướng đọc như precision. Xem `/info` để kiểm tra cờ ensemble. Thiếu trọng số trả 422. Khi đã đối chiếu, plaque.status bằng voted. plaque.ensemble chứa base_text, base_status, reads (tên mô hình, biến thể, văn bản và điểm theo thứ tự đọc), scores và reason. Các điểm này là tín hiệu của mô hình, chưa hiệu chuẩn thành xác suất đúng. Hộp kết hợp có score bằng null. Trường review dùng chỉ số từ 0 theo thứ tự đọc. Trường hợp không có vùng hoặc không đủ bằng chứng, giữ phản hồi cơ sở và đặt plaque.ensemble.reason thành no_region hoặc insufficient_support. API cũ không bị buộc tải thêm trọng số khi chạy.

## Hybrid trên ảnh tĩnh

Gửi mode=hybrid cùng huong và ảnh, có thể thêm roi gồm 4 số của hình chữ nhật hoặc 8 số x,y của tứ giác lồi theo thứ tự trên trái, trên phải, dưới phải, dưới trái. Cần cờ hybrid trong /info. Khi không có vùng, reason là no_region. Khi dòng không hợp lệ và chưa chọn tay, reason là fallback và giữ kết quả cơ sở.

Khi có dòng, plaque.hybrid.reason ghi medium, server hoặc fusion. reads lưu các phương án theo chiều đọc. Nếu có thay đổi tự động, phương án fusion bổ sung giữ nguyên các phương án gốc. Mỗi phần tử segments có index theo thứ tự đọc từ 0, span là khoảng ngang nửa mở theo pixel trên ảnh đã nắn, chiều rộng crop_width. before và after ghi chữ trước và sau đối chiếu. isolated rỗng nếu không đọc lại, nếu có chứa medium và server cùng text và scores. Điểm kết hợp là trung bình điểm hỗ trợ tốt nhất của mỗi mô hình, không phải xác suất. Giao diện có thể xuất thêm selected và automatic_text để phân biệt quyết định của người dùng. Chế độ full giữ hợp đồng cũ.
