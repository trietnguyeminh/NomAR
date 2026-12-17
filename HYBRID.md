# Đọc hoành phi bằng V6 Medium

Trong chế độ ảnh tĩnh, giao diện chọn V6 Medium mặc định. Chọn Toàn ảnh nếu dùng máy chủ cũ. Chế độ AR trực tiếp không đổi.

## Chạy cục bộ

Từ thư mục dự án trong PowerShell, dùng Python 3.12 và Node có npm.

```powershell
python -m pip install -r server/requirements-plaque.txt
python -m server.setup_plaque
Set-Location web
npm ci
$env:VITE_LOCAL_DEMO='1'
npm run build
Set-Location ..
$env:NOMAR_PORT='8767'
python -m server.local_demo
```

Mở http://127.0.0.1:8767 rồi tải một ảnh, chọn chiều đọc và bấm Nhận dạng. Chọn Chỉnh khung 4 góc để kéo bốn điểm theo mép dòng chữ, kéo bên trong để di chuyển hoặc vẽ lại từ bên ngoài. Chọn Nắn và đọc vùng chọn. Có thể khôi phục đầu ra tự động. Tọa độ số nằm ngay dưới ảnh.

## Giao thức

GET /info có hybrid=true khi máy chủ hỗ trợ. POST /ocr giữ mặc định full cho khách cũ. Dùng mode=hybrid và huong=phai_sang_trai hoặc trai_sang_phai. roi tùy chọn, nhận hình chữ nhật x0,y0,x1,y1 như cũ hoặc tám số nguyên xTL,yTL,xTR,yTR,xBR,yBR,xBL,yBL theo chiều kim đồng hồ từ góc trên trái. Đơn vị là pixel ảnh đã xử lý EXIF. Phản hồi trả roi và points trong hệ tọa độ ảnh gốc. Tứ giác cần lồi, hai cạnh ngang tối thiểu 24 px và hai cạnh bên tối thiểu 16 px. Bốn góc dành cho một dòng chữ ngang.

Ứng dụng tự tìm dòng bằng bộ chọn cũ và V5 Mobile. Khung bốn góc bỏ qua phát hiện và dùng biến đổi phối cảnh. Medium đọc vùng màu trước. Nếu đầu ra không gồm 3–8 chữ Hán hoặc có điểm ký tự dưới 0,80, V5 Server ONNX đọc lại cùng vùng. Chỉ nhận cả dòng của Server nếu hợp lệ, mọi điểm từ 0,65 và Medium không hợp lệ hoặc điểm tổng hợp cao hơn Medium trên 0,12. Điểm tổng hợp bằng 80% trung bình cộng 20% điểm thấp nhất. Các ngưỡng là lựa chọn thử nghiệm, chưa hiệu chuẩn xác suất giữa hai mô hình.

plaque.hybrid.reads lưu các lượt đọc và điểm. reason nhận medium, server, no_region khi thiếu vùng hoặc fallback khi không có kết quả hợp lệ trên vùng tự động. Hai trường hợp sau giữ kết quả bộ chọn ban đầu. Khi người dùng khoanh tay, có thể xem cả dự đoán ngắn hoặc chứa ký tự ngoài Hán. Ký tự độ tin cậy thấp và vị trí hai mô hình bất đồng được đánh dấu để kiểm tra.

## Rà soát trong chế độ ảnh tĩnh

- Sau khi nhận dạng, mở **Chọn vùng khác** để xem tối đa 12 ảnh cắt ngang theo diện tích. Bấm ảnh cắt để nắn và đọc lại bằng chính tệp đã gửi. Các hộp có thể chứa chữ khác hoặc bị cắt. Nếu thiếu vùng, dùng Chỉnh khung 4 góc. Có thể khôi phục kết quả tự động.
- Nếu V6 và V5 trả hai dòng khác nhau, bấm tên mô hình để dùng cả dòng cho phiên âm, nhãn và JSON. Bấm **Dùng lại đề xuất** để hoàn tác. Không ghép chữ theo vị trí khi hai dòng khác độ dài.
- Điểm dưới 0,80 hoặc thiếu điểm được đánh dấu. Hai mô hình bất đồng cũng có cảnh báo riêng. Điểm mô hình chưa hiệu chuẩn thành xác suất đúng. Khi không tìm được vùng, không có điểm chi tiết V6.
- API hybrid trả thêm plaque.hybrid.regions (roi gồm 8 số nguyên theo ảnh gốc, preview là gợi ý), points và các trường characters, phien_am, coverage của từng lượt trong reads. Bản xuất khi người dùng đổi dòng ghi selected và automatic_text, giữ nguyên reason của thuật toán. Chọn mô hình không gửi thêm ảnh. Chọn vùng gửi một yêu cầu /ocr mới.
- Chế độ mobile có thể chạy thêm bước phát hiện hộp ngay cả khi tìm được hoành phi sớm. Các lượt bổ sung chỉ phục vụ lựa chọn, không đổi ngưỡng quyết định. Không áp dụng cho AR trực tiếp.

## Tách và đối chiếu từng chữ

Chế độ hybrid trên ảnh tĩnh giữ cách chọn dòng của V6 Medium và V5 Server. Khi dòng hợp lệ, hệ thống ước lượng khoảng cách chữ rồi tìm vị trí ít cạnh ảnh giữa các chữ. Phần **Tách chữ** trong kết quả hiển thị những ô đã đọc lại, đầu ra riêng của mỗi mô hình và các thay đổi. Khi có phương án kết hợp, có thể chọn lại kết quả ban đầu.

Vị trí có điểm dưới 0,88 hoặc bất đồng được đọc riêng bằng cả V6 và V5. Ngưỡng này quyết định đọc lại, khác ngưỡng cảnh báo giao diện 0,80. Không dùng vị trí cùng chỉ số trên hai dòng khác độ dài. Đề xuất phải có bằng chứng từ cả hai mô hình và có ít nhất một lượt đọc ô đơn ủng hộ. Khi cả hai ô đều đọc cùng dạng phồn thể tương ứng, hệ thống có thể ưu tiên dạng chữ đó. Việc đọc lại có thể làm tăng độ trễ. Không suy ra chữ khi thiếu dòng, không thêm hoặc xóa vị trí. Cần xem lại ảnh khi các chữ cách nhau không đều hoặc bị che.
