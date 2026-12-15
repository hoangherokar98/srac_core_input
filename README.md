# SRAC2006 Input

Skill **srac-core-input** viết input PIJ, PDStoPS, HIST và COREBN từ thông số người dùng cung cấp. Nếu còn thiếu dữ liệu, AI sẽ hỏi thêm trước khi tạo tệp.

## Dùng với ChatGPT web

Đính kèm [SRAC.txt](SRAC.txt) và tài liệu bài toán. Nếu cần bộ sinh, gửi thêm [gói Portable](SRAC-Portable.zip) trong phiên có thể đọc ZIP và chạy Python. Chọn một trong hai câu sau.

**Tiêu chuẩn**

> Dùng SRAC.txt viết input SRAC2006 theo thông số mình gửi. Thiếu gì thì hỏi gộp, đủ thì xuất thẳng .inp.

**Cổ điển**

> Xuất kiểu cổ điển theo mẫu mình đính kèm. Giữ thước cột, chú thích, khoảng trắng và cú pháp. Chỉ sửa các trường cần đổi. Trả các tệp .inp để mình so sánh với bản gốc.

Mẫu có thể là .inp hoặc script .sh, .srac chứa một khối `cat - << END_DATA`. Kiểu cổ điển trích phần input và yêu cầu giá trị mới vừa trường gốc. Nếu đường dẫn còn biến chưa xác định, AI sẽ hỏi thêm. Chọn kiểu trình bày không mặc nhiên chọn thông số của mẫu.

| Trạng thái | Kết quả |
|---|---|
| NEED_DATA | Câu hỏi về thông số còn thiếu hoặc mâu thuẫn |
| READY | Input thuần .inp, thêm ZIP khi có nhiều tệp. Nếu phiên chỉ hỗ trợ văn bản, nhận đầy đủ nội dung để lưu. |
| UNSUPPORTED | Giới hạn cụ thể về công cụ hoặc định dạng |

Kiểm tra bố cục không xác nhận mô phỏng đã chạy. Hướng dẫn trong repo chỉ có tác dụng khi AI đọc và áp dụng được chúng.

## Cài từ GitHub

Gửi câu sau cho AI có hỗ trợ cài skill từ GitHub.

> Cài skill srac-core-input từ https://github.com/hoangherokar98/srac_core_input trên nhánh main. SKILL.md nằm ở thư mục gốc. Dùng đường dẫn . và tên cài đặt srac-core-input.

Với trình cài skill của Codex, dùng các tham số sau.

    --repo hoangherokar98/srac_core_input --path . --name srac-core-input

Bộ sinh Python cần Python 3.10 trở lên và [PyYAML](scripts/requirements.txt). Xem [SKILL.md](SKILL.md) để biết phạm vi hỗ trợ. Kiểm tra tệp và chạy mô phỏng là hai bước riêng.

## Tải xuống

- [Tải bản Portable](SRAC-Portable.zip)
- [Tải thư mục skill đã đóng gói](srac-core-input.zip)
