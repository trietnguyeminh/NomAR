# Dịch nghĩa hoành phi trên ảnh tĩnh

Bản gốc 7cbca156 và nhánh OCR fb9a4679 có phiên âm Hán Việt. Phần mới bổ sung nghĩa tiếng Việt cho cụm đã biết trên máy chủ OCR, không tải mô hình dịch hay gọi dịch vụ bên thứ ba. Không thay đổi nhận dạng, phiên âm hoặc luồng AR trực tiếp.

## Cách dùng

Chạy máy chủ và web như trong README. Sau khi nhận dạng, xem thẻ **Từ điển hoành phi**. Nếu máy đọc sai, mở **Tra cụm khác hoặc sửa chữ để tra lại**. Ví dụ, tra 華嚴寺 thay cho 華麗寺. Thao tác này chỉ gửi chữ đến máy chủ đang chọn. Tra thủ công không ghi đè OCR hay dữ liệu xuất. Khi máy chủ cũ không có trường meaning, thẻ không hiện.

- `POST /ocr` thêm `boxes[].meaning` theo `doc_text` sau khi sắp chiều đọc. `meaning` ở cấp cao nhất chỉ có giá trị nếu ảnh trả đúng một hộp và khớp toàn cụm. Không nối nhiều hộp để đoán nghĩa.
- `GET /meaning?text=佛光普照` trả `{"meaning":{"headword":"佛光普照","kind":"phrase","vi":"Ánh sáng của Đức Phật soi khắp muôn nơi.","method":"dictionary"}}`. Độ dài từ 1 đến 128 ký tự. Không có mục thì trả `{"meaning":null}`.
- `phrase` là nghĩa tham khảo, `hall` giải thích nơi thờ, `name` diễn đạt tên trên biển theo âm Hán Việt. Ví dụ, 天福寺 là chùa Thiên Phúc. Không dùng tên trên biển để suy ra vị trí thực địa.
- Sửa `server/meanings.txt` theo mẫu `dạng_chính dạng_khác|loại|tiếng Việt` và khởi động lại server. Chỉ bỏ khoảng trắng hai đầu, không tự đổi giản thể hàng loạt hoặc sửa chữ gần giống. Kiểm thử chặn dạng chữ trùng. Không cần Unihan để tra nghĩa, nhưng vẫn cần Unihan để phiên âm như trước.

## Đo bằng chính đầu ra OCR

Từ thư mục gốc chạy `python -m eval.meaning_eval meaning.csv`. Tệp `eval/meaning-input.json` chứa nhãn tham chiếu và danh sách doc_text của từng hộp, từ 73 cặp ảnh của thử nghiệm OCR. Không cần tải ảnh hoặc mô hình cho phép đo lại này. Các khóa main và fork lần lượt là 7cbca156 và fb9a4679. Hai bản trước khi bổ sung tính năng đều chưa trả nghĩa. Bảng sau áp cùng từ điển lên cả hai đầu ra.

| Kết quả theo ảnh | Gốc + từ điển | Fork + từ điển |
|---|---:|---:|
| Chỉ khớp mục tiêu (hit) | 31 | 38 |
| Có mục tiêu và cụm khác (mixed) | 2 | 0 |
| Chỉ có cụm ngoài mục tiêu (other) | 3 | 1 |
| Không tra được (none) | 37 | 34 |

Nếu chỉ tra dạng chính (cột _canonical), số ảnh có đúng mục là 21 và 30. Cho phép các dạng chữ được khai báo cụ thể nâng lên 33 và 38. Ví dụ 佛日增辉 và 佛日增輝 cùng một mục.

Một ảnh được tính có mục tiêu nếu có hộp tra ra cùng mục từ với nhãn. Trong 33 và 38 ảnh có mục tiêu, lần lượt 16 và 16 là câu, 4 và 4 là nơi thờ, 13 và 18 là tên riêng. Chênh lệch 5 ảnh đến từ tên riêng. Ví dụ ảnh review-200700 có chữ 法輪常轉 nhưng mục tiêu là 明善古寺. Tra được nghĩa vẫn có thể sai dòng.

55 mục với 103 dạng chữ được biên soạn thủ công, có tham khảo các cụm trong chính bộ ảnh. Nếu nhập nhãn thay OCR, 62/73 ảnh có mục từ. Các tỷ lệ trên đo khả năng tìm đúng mục trong bộ phát triển. Chưa có chuyên gia thẩm định nghĩa, một số hiện vật lặp lại, và chưa có đánh giá dịch tự do trên dữ liệu mới. Không dùng số này làm độ chính xác dịch. Tham khảo cách dùng tôn hiệu [Đại Hùng](https://phatgiao.org.vn/tu-dien-phat-hoc-online/dai-hung-k3777.html).

## Phát triển tiếp

1. Lưu nguồn và trạng thái duyệt cho từng nghĩa, ưu tiên các cụm thiếu. Tách bộ kiểm tra theo di tích và cụm từ trước khi bổ sung từ điển.
2. Đo riêng chữ chuẩn và đầu ra OCR. Cho hai người đọc Hán Nôm chấm độc lập độ đúng nghĩa, thực thể, phần thêm sai và tỷ lệ từ chối. Ghi độ trễ p50/p95 và RAM trên thiết bị đích.
3. Thử [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) cho cụm chưa có, giữ nguyên tên riêng, hiển thị như gợi ý chưa duyệt. So với [NLLB-200 distilled 600M](https://huggingface.co/facebook/nllb-200-distilled-600M) trong nghiên cứu. Thẻ NLLB nêu hạn chế với văn bản chuyên ngành và triển khai thực tế. Hai mô hình này chưa được chạy trong phép đo trên.
