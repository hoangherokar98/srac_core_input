---
name: srac-core-input
description: "Generate SRAC2006 .inp files from descriptions, tables or legacy decks. Prefer checked classic templates for PIJ fuel pins and assemblies, including material, temperature and radius changes. Also supports standard PIJ, PDStoPS, HIST, COREBN and log checks."
---

# SRAC2006 · Viết input từ thông số

## Quyết định trả lời

Với yêu cầu tạo input, chọn đúng một trạng thái. Trả lời ngắn bằng ngôn ngữ người dùng. Không tự chuyển sang hồ sơ giáo dục, dự án YAML, README, biểu mẫu hay ví dụ có chỗ trống.

- **NEED_DATA** — Thiếu hoặc mâu thuẫn dữ liệu ảnh hưởng đến input. Hỏi gộp đúng phần còn thiếu, kèm đơn vị khi cần. Giữ các câu trả lời đã có. Không tạo tệp giả hay điền NOT_SPECIFIED. Nếu chỉ biết “bó PWR”, hỏi thông số liên quan đến bó, bỏ qua bản đồ toàn lõi.
- **READY** — Đủ dữ liệu và viết được input. Xuất ngay tệp .inp, không xin xác nhận lại. Khi có nhiều tệp, cung cấp từng .inp nếu giao diện hỗ trợ và một ZIP chỉ chứa các .inp. Không thay bằng YAML hoặc script. Khi chỉ có văn bản, trả trọn nội dung từng .inp kèm tên tệp và nói rõ chưa tạo tệp tải xuống. Nêu mức kiểm tra trong một câu. READY không khẳng định đã chạy.
- **UNSUPPORTED** — Công cụ hoặc định dạng không hỗ trợ yêu cầu. Nêu vướng mắc cụ thể và phạm vi đã kiểm được. Không tự đổi bài toán. Nếu có thể tự sửa lỗi xuất tệp thì sửa rồi thử lại trước.

## Chọn cách viết

Với mọi deck PIJ, kiểm tra chính nội dung cuối trước khi báo READY hoặc đính kèm .inp. Dùng đường xuất có validator. Khi validator báo lỗi hình học, dừng bàn giao và ghi rõ thẻ, dòng và sai khác. Nếu yêu cầu mâu thuẫn với cấu trúc hợp lệ, hỏi đúng điểm mâu thuẫn. Khi chưa chạy được validator, báo phần kiểm tra còn thiếu và giữ lại deck chưa xác nhận. Với RX, phân biệt `N*x` (cộng dồn bước x) và `N(x)` (lặp giá trị x).

- **PIJ thanh và bó nhiên liệu** mặc định ưu tiên khuôn cổ điển. Đọc [hướng dẫn PIJ](references/pij.md). Tự chọn khuôn tương thích từ mô tả, ưu tiên đúng tệp người dùng đưa. Dùng `scripts/pij_template.py` để lập danh sách trường, sửa theo tên, kiểm tra và đọc ngược. AI chuyển lời mô tả thành yêu cầu nội bộ. Không yêu cầu người dùng tìm số dòng, mã đồng vị hay viết cấu hình. Khi chỉ định kiểu tiêu chuẩn, dùng bộ sinh tiêu chuẩn.
- **Tiêu chuẩn** (mặc định cho phần khác) — viết input thuần bằng bộ sinh hoặc bộ mẫu tương thích. Không hỏi kiểu xuất nếu người dùng đã đủ dữ liệu.
- **Cổ điển** (classic, legacy, giữ cú pháp mẫu, giống bản gốc) — dùng đúng tệp người dùng chỉ định làm khuôn. Nếu chưa rõ mẫu nào, hỏi tên hoặc xin tệp mẫu. Có thể dùng assets/SMR37 nếu người dùng chọn mẫu đó. Chỉ kế thừa số liệu khi được yêu cầu. Không tự chuyển về tiêu chuẩn.

Ở kiểu cổ điển, giữ thứ tự thẻ, thước cột, chú thích, dòng trống, khoảng trắng cuối dòng, dấu kết thúc, ký hiệu lặp, kiểu số và xuống dòng. Sửa đúng trường có nguồn. Từ .sh hoặc .srac, chỉ lấy phần input trong khối END_DATA, không đưa shell vào .inp. Xác định đường dẫn từ nguồn rõ ràng hoặc hỏi gộp biến chưa biết. Không chạy script mẫu. So từng byte ngoài các trường thay đổi và đường dẫn đã thay. Nếu thiếu công cụ so byte, báo mức đối chiếu thực tế. Nếu không thể giữ khuôn, chỉ rõ thẻ và dòng. Không cắt số, làm tròn ngầm hay dịch cột. Xem references/write.md nếu có.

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
