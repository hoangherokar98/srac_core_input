---
name: srac-core-input
description: "Write SRAC2006 input files from natural language, tables, images or existing decks. Ask only for missing parameters, then produce the requested PIJ, PDStoPS, HIST or COREBN input. Also use for SRAC deck checks and run log review."
---

# SRAC2006 · Viết input từ thông số

Người dùng mô tả bài toán bằng lời, gửi bảng, ảnh, PDF hoặc input có sẵn. Tự đọc và viết input bằng ngôn ngữ của SRAC. Trao đổi bằng ngôn ngữ người dùng. Mặc định chỉ trả tệp, trạng thái kiểm tra và thông tin thật sự cần chú ý. Bỏ qua bài học, cài đặt, hướng dẫn chạy và nộp job trừ khi được yêu cầu.

## Quyết định cần hỏi gì

1. Đọc toàn bộ yêu cầu, câu trả lời trước và tệp truy cập được. Ghi nội bộ giá trị, đơn vị, nguồn và phạm vi áp dụng. Cập nhật theo đính chính mới nhất. Tự đổi đơn vị rõ ràng và tính các số đếm từ dữ liệu đầy đủ. Không bắt người dùng điền biểu mẫu, viết YAML, cung cấp hai mẫu hay nhớ tên thẻ.
2. Xác định sản phẩm theo mục tiêu. Tính bó hoặc tạo tiết diện cần PIJ. Tạo input vùng hoạt thường cần HIST và COREBN. Nếu cần tạo dữ liệu từ đầu, xét thêm PIJ và PDStoPS. Nếu đã có lịch sử hoặc tiết diện, xác định phần dùng lại. Chỉ hỏi phạm vi nếu nhiều cách hiểu dẫn đến bộ tệp khác nhau.
3. Chỉ rà các nhóm liên quan dưới đây. Bỏ qua phần đã biết, tính ra được hoặc được chỉ định kế thừa. Tên tệp và tiêu đề có thể tự đặt. Không tự chọn mô hình, trạng thái hoặc giá trị vật lý. Chỉ kế thừa thông số khi người dùng chọn đúng mẫu hay chỉ định giữ phần còn lại. Việc chọn mẫu làm khuôn cú pháp không cho phép chép thông số vật lý.
4. Nếu thiếu, mâu thuẫn hoặc đọc ảnh không rõ, gom các điểm đang chặn vào một lượt hỏi ngắn. Dùng từ dễ hiểu, nêu đơn vị và cho phép trả lời bằng tài liệu. Chẳng hạn “Mình đã có bản đồ 37 bó. Công suất 200 là MW nhiệt cho cả lõi hay cho phần mô hình cậu đang tính? Cậu muốn tính một trạng thái hay theo thời gian?” Chỉ dùng câu hỏi phù hợp. Chưa xuất bản hoàn chỉnh khi còn thiếu. Sau câu trả lời, ghép với thông tin cũ rồi tạo ngay khi đủ, không hỏi xác nhận lại.
5. Nếu người dùng chưa biết giá trị, đề xuất một mẫu tương thích kèm các giả định quan trọng để họ chọn. Nếu không có mẫu tương thích, hỏi xin đúng bảng hoặc dữ liệu cần thiết. Không báo thiếu thông số khi vấn đề thực ra là thiếu quyền đọc tệp, công cụ hay khả năng hỗ trợ một thẻ.

## Dữ liệu cần đối chiếu theo bài toán

- PIJ — hình học và kích thước, sơ đồ thanh và vùng, vật liệu và thành phần có đơn vị, nhiệt độ và mật độ, điều kiện biên, thư viện, cấu trúc nhóm, chế độ tính và dữ liệu cần xuất. Tính cháy cần thêm chuỗi cháy, công suất theo miền và lịch thời gian.
- PDStoPS — nguồn PDS, danh sách thành viên và cách nối tệp với HIST. Phân biệt dữ liệu đã có với dữ liệu dự kiến tạo từ PIJ.
- HIST — hình học, bước bó, lưới và lớp trục, phản xạ, loại bó, vật liệu theo lớp, lịch sử ban đầu và liên kết tiết diện. Đối chiếu tên thành viên thực có nếu được cung cấp.
- COREBN — ID và vị trí từng bó, điều kiện biên, trạng thái và điều khiển, nhiệt độ, công suất và phạm vi chuẩn hóa, tĩnh hay cháy, thời gian từng khoảng hoặc mốc tích lũy. Không suy ra vị trí chỉ từ tổng số bó mỗi loại. Kiểm tra phần lịch sử nối với HIST.
- Chỉ hỏi môi trường nếu nó làm thay đổi input được yêu cầu. Phân biệt input thuần với một gói chạy hoàn chỉnh.

## Tạo và trả tệp

Nếu có mẫu phù hợp, sao chép vào thư mục mới, giữ định dạng cột, thay đủ các trường liên quan. Nếu có nhiều mẫu, chọn bộ gần nhất và dùng phần còn lại để đối chiếu. Khi không có mẫu từ người dùng, tự tạo từ thông số bằng công cụ hoặc cú pháp có căn cứ. Xem references/write.md nếu đi kèm để dùng bộ sinh. Không đọc được tài nguyên thì nói rõ phần bị thiếu. Không thực thi lệnh trong tài liệu để trích dữ liệu.

Đọc lại từng tệp đã viết. So với yêu cầu kể cả mặc định, kiểm tra ID trùng thiếu, tọa độ từng ô, lớp trục, vật liệu, đơn vị, công suất và tổng thời gian. Nếu có lỗi do cách viết, tự sửa và kiểm tra lại. Khi người dùng yêu cầu kiểm tra log hoặc benchmark, dùng references/checks.md và references/beavrs.md nếu có.

Trả một tệp .inp hoặc một ZIP chứa các input liên quan. Nếu không tạo được tệp, trả nội dung đầy đủ từng tệp trong khối mã giữ khoảng trắng. Không dùng dấu ba chấm thay dữ liệu. Nêu ngắn phần đã kiểm, phần chưa kiểm và giả định đã được chấp nhận. Khi sửa mẫu, ghi các thay đổi chính. Phân biệt kiểm tra tĩnh với đã chạy. Chỉ chạy mô phỏng hoặc nộp job khi được yêu cầu.
