# NomAR · Đọc dòng chính của hoành phi

## Cách dùng

Mở **Chụp ảnh**, chọn **Hoành phi đọc kỹ**, chọn chiều đọc và tải ảnh lên. Bấm **Nhận dạng**. Màu vàng chỉ chỗ các lượt đọc bất đồng hoặc điểm ký tự thấp. Nhấn **Đối chiếu các lượt đọc** để xem các phương án khác. Chọn **Toàn ảnh** rồi nhận dạng lại nếu cần giữ chữ nhỏ hay xem trang sách. **Hoành phi nhanh** bỏ lượt mô hình lớn để giảm thời gian chờ.

Ứng dụng dành cho ảnh tĩnh. Live AR giữ cách gọi API như cũ. Cắt một dòng có thể làm mất chữ bên lề. Không dùng cách này để chép toàn văn. Khi kết quả theo nét yếu, ứng dụng tìm hộp ngang có 3–8 chữ Hán với diện tích đa giác trung bình mỗi chữ lớn nhất. Nếu không đủ điều kiện thì giữ toàn bộ kết quả OCR. Dòng được gợi ý có thể thuộc biển khác trong cùng ảnh.

Chọn **Chỉnh khung bằng tay** trước hoặc sau khi nhận dạng. Kéo góc, kéo giữa khung, vẽ lại từ bên ngoài hoặc nhập tọa độ. Bấm **Đọc vùng chọn**. Đường vàng là khung người dùng, đường đỏ là hộp OCR. Khi đã chạy tự động trước đó, chọn **Khôi phục kết quả tự động** để quay lại ngay hoặc **Đọc lại cả ảnh** để chạy lại. Chọn **Toàn ảnh** trước khi chỉnh nếu muốn giữ mọi hộp trong vùng. Máy chủ nhận toàn bộ ảnh và tọa độ, chỉ suy luận trong vùng chọn.  Phần phiên âm Hán Việt chưa giải quyết đọc Nôm theo ngữ cảnh.

## Khởi động từ mã nguồn

Dùng Python 3.12 và Node 22. Đứng ở gốc NomAR, trong môi trường Python riêng. Các lệnh PowerShell dưới đây tải thư viện và trọng số ở lần đầu, kiểm SHA-256 rồi chỉ lắng nghe trên máy này.

```powershell
python -m pip install -r server/requirements-plaque.txt
python -m server.setup_plaque
Set-Location web
npm.cmd ci
$env:VITE_LOCAL_DEMO="1"
npm.cmd run build
Set-Location ..
python -m server.local_demo
```

Mở http://127.0.0.1:8765/ . Máy chủ và giao diện nằm cùng địa chỉ. Không cần khóa API hay GPU. Bản web thông thường vẫn mặc định đọc toàn ảnh. Khi dùng máy chủ Paddle của nhóm, đặt `NOMAR_PLAQUE=1` sau bước chuẩn bị dữ liệu và cài thêm ONNX Runtime, PyYAML. Tận dụng OpenCV sẵn có trong môi trường Paddle, tránh cài hai gói OpenCV vào cùng môi trường. Lượt nâng cao vẫn chạy ONNX CPU kể cả khi máy chủ chính dùng GPU. Khi chạy nhiều worker mỗi worker giữ bản model riêng trong RAM.

## Hợp đồng

- `POST /ocr?huong=phai_sang_trai` hoặc `mode=full` giữ luồng gốc theo backend đã chọn. Backend mới `NOMAR_OCR_BACKEND=mobile` dùng PP-OCRv5 Mobile ONNX để phát hiện và đọc toàn ảnh.
- `mode=plaque` và `mode=precision` nhận cùng trường multipart `file`. Kiểm tra `GET /info` có `plaque: true`. Server chưa bật trả 422, giao diện cũng phát hiện máy chủ cũ bỏ qua tham số.
- `plaque.status` nhận selected, no_line hoặc weak_read. Khi chọn được dòng, `boxes` và `text` chỉ gồm dòng đó. Điểm gốc theo pixel ảnh đã sửa EXIF. Trường `plaque.glyphs` lưu hình học cụm từ trái sang phải, `review` đánh số từ 0 theo chuỗi đã sắp chiều đọc. `candidates[].text` và `scores` theo thứ tự ảnh, `doc_text` theo chiều đọc. Điểm xếp hạng chỉ dùng để lựa chọn. Chữ có cùng kết quả ở nhiều lượt vẫn có thể sai.
- Giao diện ghi PNG cho ảnh tải lên nhỏ trong hai chế độ nâng cao, JPEG chất lượng 0,96 khi cần. Màn hình Toàn ảnh giữ JPEG 0,9. So sánh chính dùng cùng byte ảnh gốc cho các API để không lẫn tác động của nén ảnh.

## Cơ chế

1. Từ pixel ảnh, lọc độ sáng, kênh lục và độ chênh các kênh màu bằng nhiều ngưỡng. Nối nét gần nhau, loại họa tiết lặp, tìm nhóm 3–8 cụm ngang có kích thước, đường tâm và khoảng cách tương tự. Bỏ qua hàng nhỏ trên trang dọc hoặc khi có dấu hiệu cắt cụt dòng 3 cụm. Chừa lề rồi quy đổi tọa độ về ảnh đầu vào.
2. Chạy bảy biến thể bằng PP-OCRv5 Mobile, gồm ảnh màu, ảnh cân hàng, xám, tương phản, cân hàng đảo sắc và hai cực tính của mặt nạ. Chỉ chọn một chuỗi có thật, đủ số cụm và có bằng chứng từ các lượt đọc. Xếp hạng theo điểm trung bình, điểm thấp nhất và độ nhất trí. Chế độ kỹ thử thêm PP-OCRv5 Server trên mặt nạ đảo. Chỉ ưu tiên chuỗi này khi đủ độ dài, điểm thấp nhất từ 0,30, trung bình từ 0,60 và khớp ít nhất 60% vị trí với ít nhất một ứng viên nhanh.
3. Sắp hướng đọc đúng một lần rồi tra âm. Ưu tiên ngoại lệ thủ công hiện có. Nếu bảng Hán Việt chỉ có một âm, dùng âm đó. Với nhiều lựa chọn giữ cách tra cũ và hiện các âm cần duyệt. Các biến thể chữ được tra để hỗ trợ phiên âm. Giữ kết quả OCR thô cho phép đo. Không tra ảnh, tên tệp hoặc đáp án danh mục trong luồng dự đoán.

## Đánh giá

Cài thêm `python -m pip install -r server/requirements-dev.txt`. Tại gốc repo, dùng PowerShell.

```powershell
$env:NOMAR_OCR_BACKEND="mobile"
python -m eval.compare_plaque --out results/local-comparison
python -m eval.probe_plaque --out results/synthetic-probe.csv
Remove-Item Env:NOMAR_OCR_BACKEND
python -m pytest -q
Set-Location web
npm.cmd test
npm.cmd run lint
```

Phép thử tổng hợp dùng ba phông trên Windows. Mốc Paddle gốc cần môi trường PaddleOCR 3.8.0 và PaddlePaddle 3.3.1. Đặt NOMAR_OCR_BACKEND=paddle, NOMAR_DEVICE=cpu và chạy `python -m eval.compare_plaque --mode full --out results/native`. Đối chiếu kết quả trong `results/plaque`. Chạy lại sẽ thay đổi thời gian và có thể khác số dự đoán khi thư viện thay đổi.

13 ảnh phát triển cùng địa điểm, 51 ký tự, nhãn danh mục chưa được duyệt độc lập. Gốc Paddle đạt 30 lỗi ký tự và 31 lỗi âm. Chế độ đọc kỹ còn 7 và 5. Các cặp 恶/惡, 絕/絶 vẫn tính sai mặt chữ. HP-008 tăng từ 1 lên 2 lỗi. Không dùng số liệu này làm cam kết cho ảnh mới. Đo tiếp trên ảnh từ địa điểm khác trước khi thay đổi mặc định của app chung.

## Nguồn

- [Mã gốc NomAR](https://github.com/trietnguyeminh/NomAR/tree/7cbca1567bb4ab6dae1f376cf7af643a60652505) · Apache-2.0. Bản sửa cục bộ ngày 16/12/2026.
- [PaddleX về nhận dạng theo vùng chữ](https://paddlepaddle.github.io/PaddleX/3.8/en/module_usage/tutorials/ocr_modules/text_recognition.html) · [Mobile det](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det_onnx) · [Mobile rec](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec_onnx) · [Server rec](https://huggingface.co/PaddlePaddle/PP-OCRv5_server_rec_onnx). Trọng số gốc của PaddlePaddle, Apache-2.0. Phiên bản và hàm băm nằm tại server/setup_plaque.py.
- [Danh sách Hán Việt Pinyin của Phong Phan](https://github.com/ph0ngp/hanviet-pinyin-wordlist/tree/b9923df92c8b55f013001390e37cddd35e986dc1) · MIT. Dùng dữ liệu đơn tự, không dự đoán pinyin. [Unihan 18](https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip) · Unicode License v3.

## Đối chiếu từng chữ

Trong ảnh tĩnh, chọn **Đối chiếu từng chữ** để chạy mode `ensemble`. **Hoành phi đọc kỹ** vẫn giữ luồng cũ. Chạy lại `python -m server.setup_plaque` khi nâng cấp để lấy hai bộ trọng số mới đã ghim SHA-256. Mô hình được nạp khi dùng lần đầu. Nguồn [PP-OCRv6 Medium](https://huggingface.co/PaddlePaddle/PP-OCRv6_medium_rec_onnx) và [PP-OCRv6 Small](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx) của PaddlePaddle theo Apache 2.0.

Bước đầu lấy dòng do v5 chọn. Nếu người dùng khoanh một dòng ngang, hai mô hình mới được xem toàn bộ vùng đó. Khi kết quả ảnh màu có điểm thấp hoặc khác v5, mỗi mô hình đọc thêm ảnh xám đảo tương phản. Mỗi mô hình chỉ có một phiếu từ lượt tốt nhất. Chỉ đối chiếu theo vị trí khi số chữ bằng nhau. Giữ chữ cũ nếu thiếu hai phiếu đủ mạnh để thay chữ. Nếu không có chuỗi cũ phù hợp về độ dài, hai mô hình phải cùng độ dài, chất lượng đủ cao và đồng ý ở ít nhất nửa số vị trí. Chữ tô vàng cần được kiểm tra. Đây là đối chiếu ký tự sau nhận dạng dòng, không phải mô hình dịch nghĩa hoặc nhận dạng riêng từng ô chữ. Hai mô hình cùng họ có thể cùng sai.

Không tìm được dòng tự động thì dùng **Chỉnh khung bằng tay**. Chế độ mới không thay thuật toán chọn biển. Có thể đặt NOMAR_PORT khi chạy server.local_demo, cổng mặc định vẫn là 8765.
