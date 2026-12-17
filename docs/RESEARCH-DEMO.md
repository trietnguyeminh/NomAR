# NômAR — Launcher ứng dụng EXP-09

## Chạy notebook chính thức

Mở [server/colab_launcher.ipynb](../server/colab_launcher.ipynb) trên Colab/Kaggle, bật GPU NVIDIA và Internet, Run All trong phiên tương tác. Notebook tải đúng commit mã triển khai từ fork (không lấy nhánh demo V5 cũ), dùng Python 3.12 riêng, PaddlePaddle 3.2.0 CUDA 11.8 và PaddleOCR 3.7.0, dựng Unihan/OpenCC, build React, khởi chạy FastAPI tại cổng 8000, kiểm tra localhost, benchmark dev60 rồi mở một URL Cloudflare HTTPS phục vụ cả web và API. Không cần Add Input hay npm trên máy người dùng. Chọn DEVICE='cpu' chỉ khi chủ động chấp nhận CPU_FALLBACK. Dùng một GPU vật lý cho một worker; không báo dùng cả hai GPU.

- Mặc định launcher: book (V6 Medium + EXP-09, đọc phải sang trái).
- plaque: V6 Small; baseline: V5 Server. Chế độ Live AR vẫn gọi baseline tường minh. Không tự phân loại, không Gemini.
- API không có cấu hình NOMAR_DEFAULT_PROFILE vẫn mặc định baseline, để tương thích các ứng dụng cũ. Launcher đặt NOMAR_DEFAULT_PROFILE=book và VITE_NOMAR_DEFAULT_PROFILE=book, VITE_NOMAR_SAME_ORIGIN=1.
- Bằng chứng: info_localhost.json, ocr_localhost.json, ocr_public.json, manifest.json, predictions.jsonl, summary.csv, report.html, ảnh gốc, pip_freeze.txt, log; không lưu URL tunnel vào ZIP. Benchmark V5 gốc với ứng viên chọn loại văn bản thủ công trên cùng 60 ảnh; không mở 70 trang giữ riêng. 38,48% là kết quả ghép sau khi xem dữ liệu phát triển, chưa phải CER của bộ phân loại tự động.
- Sau khi mở HTTPS, chọn ảnh/chụp camera và nhận dạng, xuất JSON. URL công khai tạm thời, chỉ dùng ảnh demo, không gửi dữ liệu nhạy cảm hay công bố URL. Khi Save Version kết thúc, server dừng; KEEP_OPEN_MINUTES giữ phiên batch có giới hạn và chịu quota. Dừng riêng bằng L.stop() hoặc tắt runtime.
- Camera vật lý, hiệu năng Live AR và 70 trang giữ riêng chưa được nghiệm thu bởi launcher. Không coi kiểm thử CPU/giả lập là GPU.

## Chạy cục bộ với mã nguồn gốc

Python 3.12, Node 22.13+; cài server/requirements.txt và wheel Paddle phù hợp với GPU/CPU, PaddleOCR 3.7.0. Dựng Unihan bằng python -m server.build_unihan. Build frontend với VITE_NOMAR_SAME_ORIGIN=1 và VITE_NOMAR_DEFAULT_PROFILE=book; chạy NOMAR_DEFAULT_PROFILE=book NOMAR_OCR_BACKEND=paddle NOMAR_DEVICE=cpu python -m uvicorn server.launcher_web:app --port 8000 (ví dụ CPU). Mở localhost:8000. Để dùng GPU, cài wheel GPU và đặt NOMAR_DEVICE=gpu:0. Không tự fallback. Ba mô hình có thể cùng nằm trong bộ nhớ; cần đo tài nguyên trước khi triển khai thật.

Kiểm thử trình duyệt: scripts/research_demo_e2e.py; CI kiểm mock và OCR thật trên CPU. Các notebook lịch sử nom_ar_demo.ipynb và paddle.ipynb giữ nguyên để tái lập, không phải launcher mới.
