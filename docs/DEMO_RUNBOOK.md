# DEMO_RUNBOOK — quy trình trình diễn (bản cuối, 14/12/2026)

> **Launcher EXP-09:** `server/colab_launcher.ipynb` hiện khởi động toàn bộ web + API cùng một địa chỉ HTTPS, dựng Unihan và mặc định `book` (V6 Medium + EXP-09). `plaque` chọn V6 Small; `baseline` chọn V5 Server. Live AR vẫn gọi baseline tường minh. Xem [hướng dẫn mới](RESEARCH-DEMO.md) thay cho các số cell/cấu hình launcher cũ bên dưới.


Mục tiêu: trình diễn ổn định trên GPU thật, với phương án dự phòng rõ ràng. FakeBackend chỉ dùng để minh họa giao diện, luôn gắn nhãn MOCK và không được trình bày là bằng chứng OCR.

## 0. Trước buổi trình diễn (30 phút)
- Kaggle: notebook `server/colab_launcher.ipynb` đã chạy, Accelerator GPU và Internet bật. Kiểm cell 8 (`VERIFIED_GPU_INFERENCE`) và cell 10 (`device_label: GPU`).
- Ghi lại URL tunnel mới khi chạy. **URL đổi theo mỗi phiên**, không ghi vào tài liệu hoặc commit. Gửi qua kênh riêng nếu cần.
- Máy trình diễn: Windows, Edge hoặc Chrome, camera tích hợp, `localhost`.
- Chuẩn bị sẵn: một hoành phi hoặc ảnh in chữ Hán lớn; ảnh dự phòng `data/nom/hoanh_phi/tnvnpf-hp-001.jpg` (tải lên).

## 1. Khởi động backend GPU
Không khởi động lại Kaggle nếu đang chạy. Nếu phải chạy lại: chạy `colab_launcher.ipynb` từ đầu; cell tunnel in URL mới.

## 2. Khởi động frontend cục bộ
```bash
cd web
npm install        # chỉ lần đầu
npm run dev -- --host 127.0.0.1 --port 5173
```
Mở `http://localhost:5173`.

## 3. Kết nối GPU
Dán URL tunnel vào ô URL, bấm **Kiểm tra server**. Dòng thông tin phải hiện `backend paddle · thiết bị GPU (gpu:0) · Tesla T4` và **không có** nhãn MOCK. Nếu không, dừng và dùng mục 7.

## 4. Tải ảnh lên (OCR ảnh tĩnh)
Chọn ảnh hoành phi, bấm **Nhận dạng**. Trình bày: văn bản, phiên âm, tỷ lệ tra được phiên âm, và các thời gian `server_ms`, `request_total_ms`.

## 5. Chế độ Chụp ảnh (snapshot)
Chọn **Chụp ảnh (ổn định)**, bấm **Bật camera**, cấp quyền. Chụp khung hình bằng **Chụp và nhận dạng**. Khung được đóng băng, polygon và chữ hiển thị trên đúng khung đó. Bấm **Xóa kết quả** rồi chụp tiếp để cho thấy có thể lặp lại.

## 6. Chế độ Live AR (thử nghiệm)
1. Chọn **Live AR (thử nghiệm)** ở thanh chế độ (camera snapshot được tắt tự động).
2. Bấm **Bật Live AR**, cấp quyền camera. Preview chạy liên tục.
3. Hướng camera vào chữ, giữ đứng yên 2–3 giây để có kết quả đầu tiên. Polygon và nhãn xuất hiện.
4. **Theo dõi:** di chuyển camera chậm sang trái/phải, xoay nhẹ, tiến/lùi. Polygon bám theo chữ.
5. **Mất và tái bắt:** che camera bằng tay vài giây. HUD chuyển sang "mất theo dõi – đang nhận dạng lại". Bỏ tay ra; polygon trở lại sau vài khung và chu kỳ OCR.
6. **Văn bản và phiên âm:** chỉ ra nhãn chữ và phiên âm gắn với vùng chữ khi camera di chuyển.
7. Nói rõ: đây là **theo dõi cục bộ** giữa các lần OCR theo chu kỳ 2 giây. Không phải nhận dạng thời gian thực trên mọi khung.
8. Bấm **Tắt Live AR**. Đèn camera tắt.

## 7. Quay lại chế độ Chụp ảnh
Bấm **Chụp ảnh (ổn định)** rồi chụp một khung để chứng minh chế độ snapshot vẫn hoạt động (đã kiểm ở R2).

## 8. Phương án dự phòng
| Tình huống | Xử lý |
|---|---|
| Tunnel không khả dụng hoặc HTTP 530/502 | Chạy lại cell tunnel trên Kaggle, nhập URL mới. Nếu Kaggle không khả dụng: dùng ảnh đã chụp sẵn từ `docs/img/camera_gpu_landscape.png` và `results/evidence/` làm minh họa; nói rõ đó là artifact đã lưu |
| Camera không mở | Dùng **Tải ảnh lên** với ảnh hoành phi; hoặc trình diễn từ `docs/img/` |
| Backend trả lỗi 500 / hết bộ nhớ GPU | Giảm **Cạnh dài tối đa** xuống 640 hoặc 960 |
| Live AR không bám | Chuyển về Chụp ảnh; trình bày snapshot và giải thích giới hạn trong `docs/LIMITATIONS.md` |
| GPU hoàn toàn không dùng được | Trình bày bằng artifact đã lưu (`docs/img/`, `results/`). **Không** chuyển sang CPU rồi nói là GPU. CPU chỉ được dùng khi chủ động đặt `NOMAR_DEVICE=cpu`, và phải gắn nhãn `CPU_FALLBACK` |
| Cần minh họa giao diện không có GPU | FakeBackend (`NOMAR_OCR_BACKEND=fake`), trình bày kèm nhãn **MOCK**. Không dùng như bằng chứng OCR |

## 9. Không làm
- Không trình bày FakeBackend hoặc CPU như GPU.
- Không gọi chế độ snapshot hoặc Live AR là nhận dạng thời gian thực.
- Không đưa ra số không có trong `results/SUMMARY.md`.
- Không đưa ra số tăng tốc so với CPU.
- Không ghi, chụp màn hình hay chia sẻ URL tunnel công khai.
