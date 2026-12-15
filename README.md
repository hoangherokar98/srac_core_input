# SRAC2006 Input

Skill **srac-core-input** viết input PIJ, PDStoPS, HIST và COREBN từ thông số người dùng cung cấp. Nếu còn thiếu dữ liệu, AI sẽ hỏi thêm trước khi tạo tệp.

## Cài từ GitHub

Gửi câu sau cho AI có hỗ trợ cài skill từ GitHub.

> Cài skill srac-core-input từ https://github.com/hoangherokar98/srac_core_input trên nhánh main. SKILL.md nằm ở thư mục gốc. Dùng đường dẫn . và tên cài đặt srac-core-input.

Với trình cài skill của Codex, dùng các tham số sau.

    --repo hoangherokar98/srac_core_input --path . --name srac-core-input

Bộ sinh Python cần Python 3.10 trở lên và [PyYAML](scripts/requirements.txt). Xem [SKILL.md](SKILL.md) để biết phạm vi hỗ trợ. Kiểm tra tệp và chạy mô phỏng là hai bước riêng.

## Dùng trong cửa sổ chat

Gửi [SRAC.txt](SRAC.txt) cùng thông số và tài liệu của bài toán. Công cụ cần đọc được các tệp đi kèm để dùng bộ mẫu hoặc chạy script.

- [Tải bản Portable](SRAC-Portable.zip)
- [Tải thư mục skill đã đóng gói](srac-core-input.zip)
