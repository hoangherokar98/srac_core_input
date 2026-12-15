---
name: srac-core-input
description: "Create one SRAC2006 reactor core input set from existing successful cases and supplied parameters, with a change table. Use for SRAC (also called srax) PIJ, PDStoPS, HIST and COREBN deck review, YAML generation, run logs or BEAVRS checks."
---

# SRAC Core Input

Mặc định bàn giao **một thư mục input và một bảng thay đổi**. Nếu người dùng đang sửa chính skill, dùng ca được nêu để kiểm tra quy trình. Chỉ chạy mô phỏng hoặc nộp job khi được yêu cầu.

## Tạo từ các ca đã chạy

1. Xác định cấu hình đích từ yêu cầu và bảng thông số có sẵn. Kiểm tra đơn vị, trạng thái và nguồn. Nếu có nhiều đích hợp lý, hỏi đúng điểm còn mơ hồ. Ngày chạy gần nhất không quyết định cấu hình.
2. Xác nhận từng bộ bằng log hoặc hồ sơ chạy, nêu mã job và cảnh báo. Chọn nền gần nhất về hình học, bản đồ nạp, điều kiện vận hành, dữ liệu tiết diện và chế độ tĩnh hoặc cháy. Dùng bộ còn lại để đối chiếu. Ghi lý do chọn trong một câu.
3. Sao chép bộ nền vào thư mục mới. Sửa trực tiếp đúng trường cần đổi, giữ cột, khoảng trắng và thứ tự thẻ. Nếu đã khớp, giữ nguyên byte của input. Với shell, đọc khối input dưới dạng văn bản, không thực thi để trích thẻ. Kiểm tra đường dẫn trong script, tệp phụ thuộc và cập nhật SHA-256 nếu có.
4. Ghép ID bó trong HIST với tọa độ COREBN, so từng ô với bản đồ đích, kiểm tra trùng, thiếu, lớp trục, nhiệt độ, đơn vị công suất và tổng thời gian. Kiểm tra tên vật liệu và PDS qua PIJ → PDStoPS → HIST → COREBN. Ghi rõ tiết diện nào cần tạo lại khi điều kiện thay đổi. Nếu thiếu dữ liệu, đánh dấu phần chưa hoàn tất, không mượn giá trị từ ca khác.
5. So từng tệp với bản nền. Gộp bảng vào README nếu thuận tiện. Mỗi dòng ghi **tệp và dòng/thẻ | giá trị nền | giá trị mới kèm đơn vị | nguồn và lý do**. Tách riêng khác biệt với bộ đối chiếu. Nếu không đổi thông số, ghi rõ điều đó. Liệt kê giả định, trạng thái kiểm tra và cách chạy ngắn khi có script.

## Công cụ tùy nhu cầu

Dùng Python 3.10+ và PyYAML 6 cho các script. S là thư mục skill. Kiểm tra input thuần bằng `python3 "$S/scripts/deck.py" input.inp --check hist`, thay hist bằng corebn hoặc srac với profile tương ứng. Xem [phạm vi kiểm tra](references/checks.md) khi có cảnh báo hoặc đánh giá log. Phân biệt kiểm tra tĩnh, chạy thành công và xác minh vật lý.

Chỉ dùng bộ sinh YAML khi người dùng cung cấp YAML, yêu cầu sinh tự động hoặc cần nhiều biến thể. Khi đó giữ YAML nguồn, kiểm tra các giá trị mặc định và dùng `--hist` để kiểm tra cặp HIST/COREBN. Xem [ví dụ lệnh và BEAVRS](references/beavrs.md) khi cần. Không bắt buộc chuyển input có sẵn sang YAML.

