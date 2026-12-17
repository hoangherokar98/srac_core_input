# SRAC2006 Input

Skill **srac-core-input** viết input PIJ, PDStoPS, HIST và COREBN từ thông số người dùng cung cấp. Với PIJ cho thanh và bó nhiên liệu, skill ưu tiên mẫu cổ điển tương thích. Nếu còn thiếu dữ liệu, AI sẽ hỏi thêm trước khi tạo tệp.

## Dùng với ChatGPT hoặc Gemini web

Đính kèm [SRAC.txt](SRAC.txt), mẫu input và thông số bài toán. Nếu phiên web hỗ trợ thực thi Python với các tệp đính kèm, dùng bộ sinh trong [gói Portable](SRAC-Portable.zip). Nếu phiên chỉ hỗ trợ đọc tệp, yêu cầu AI trả ánh xạ trường theo [hướng dẫn PIJ](references/pij.md), rồi chạy công cụ trên máy cục bộ để xuất và kiểm tra input.

**Tiêu chuẩn**

> Dùng SRAC.txt viết input SRAC2006 theo thông số mình gửi. Thiếu gì thì hỏi gộp, đủ thì xuất thẳng .inp.

**Cổ điển**

> Xuất kiểu cổ điển theo mẫu mình đính kèm. Giữ thước cột, chú thích, khoảng trắng và cú pháp. Chỉ sửa các trường cần đổi. Trả các tệp .inp để mình so sánh với bản gốc.

Mẫu có thể là .inp hoặc script .sh, .srac chứa một khối `cat - << END_DATA`. Kiểu cổ điển trích phần input và yêu cầu giá trị mới vừa trường gốc. Nếu đường dẫn còn biến chưa xác định, AI sẽ hỏi thêm. Chọn kiểu trình bày không mặc nhiên chọn thông số của mẫu.

Ví dụ PIJ dùng mẫu pin-cell `Test` và đổi nhiệt độ nhiên liệu thành 950 K. Lưu yêu cầu dưới đây vào `change.yaml`.

```yaml
set:
  TEST.FUELX01X.temperature_K: "950.0"
```

```bash
python3 -B scripts/pij_template.py Test --request change.yaml -o Test-950K.inp
```

Với bó UO₂–ZIRL 4,45%, dùng deck AUOX445 nếu cậu có bản tham chiếu. Công cụ kiểm tra deck và xác nhận thao tác đổi nhiệt độ tác động đúng hai vùng nhiên liệu. Xem [hướng dẫn PIJ](references/pij.md).

```bash
python3 -B scripts/check_auox445.py /duong-dan/AUOX445.sh
```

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
