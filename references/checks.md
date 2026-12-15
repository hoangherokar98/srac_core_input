# Phạm vi nghiệm thu

Với input đã chạy, nếu deck.py báo dữ liệu quá cột 72, xem phần đuôi của từng dòng và so với đúng tệp nền. Một số mẫu cũ đặt dấu / hoặc & cùng chú thích sau cột 72. Không tự cắt dòng, dời dấu kết thúc hay nới validator để lấy PASS. Báo riêng trạng thái BLOCKED, dòng đầu bị chặn, kết quả so byte và bằng chứng chạy trước. Nếu có thay đổi dữ liệu, kiểm tra riêng thẻ đã sửa theo định dạng bộ đọc tương ứng.

- FORMAT_PASS kiểm tra các dòng ASCII, tab, cột dữ liệu 72 và lỗi thụt dòng thẻ đồng vị thường gặp. Bỏ qua phần chú thích sau dấu kết thúc thẻ. Soát thêm các trường định dạng cố định theo mã nguồn của phiên bản đang dùng.
- SYNTAX_PASS áp dụng cho phần ngữ pháp đã triển khai. COREBN chỉ kiểm khung CITATION 001/003/999. Khi có thẻ mở rộng, cần kiểm riêng theo tài liệu. Các khóa YAML lạ hoặc giá trị mặc định có thể bị bộ sinh bỏ qua. So sánh deck đã sinh với yêu cầu. Đọc scripts/01_input_grammar.yaml hoặc scripts/07_corebn_hist_grammar.yaml nếu cần truy nguồn.
- CONSISTENCY_PASS áp dụng khi ghép hai YAML khởi tạo HIST 1,2,3,4 và COREBN. Kiểm các đơn vị history nối tiếp, đăng ký tên vật liệu, loại bó, ID bó, lớp phủ và vật liệu nền. Kiểm riêng ánh xạ không gian, độ phủ và nội dung PDS. Cờ IRCCN4 khác 0 làm số phần tử thời gian và công suất tăng một. PERIOD tính bằng giờ.
- Bản kiểm tra nghiêm ngặt chặn cả cảnh báo và các trường hợp trùng tiền tố BMIC cần xem xét. Khi kiểm file thuần, các phép kiểm cấu trúc YAML và ghép cặp không áp dụng.
- EXECUTION_PASS dùng log 06, 99, stderr cùng một lượt, mã thoát thật và sản phẩm đầu ra. Chỉ áp dụng cho dạng log của ca PIJ B16 đơn hoặc COREBN có dòng CONVERGENCE INDICATION. Không lấy END CASE làm bằng chứng hoàn tất. Kiểm các cảnh báo còn lại trong log trước khi kết luận.
- Chỉ ghi BENCHMARK_VERIFIED sau khi đối chiếu độc lập cấu hình, số liệu, sai số và tiêu chí chấp nhận có nguồn của từng đại lượng. Không tự gán nhãn này từ kiểm tra tĩnh hay mã thoát.

Ví dụ khi đã có biến RC chứa mã thoát thật và N chứa số trạng thái dự kiến, chạy trong thư mục log tương ứng.

```bash
python3 "$S/scripts/check_output.py" srac B16N.SFT06 B16N.SFT99 B16N.stderr --output pds/MACRO --case B16N --exit-code "$RC"
python3 "$S/scripts/check_output.py" corebn COREBN.CFT06 COREBN.CFT99 COREBN.stderr --output HHFPS.EO1C --states "$N" --exit-code "$RC"
```

