# Công cụ nội bộ để xuất input

## Cổ điển

AI chuẩn bị thay đổi nội bộ. Dùng Python 3.10+ với thư viện chuẩn. Mỗi lần gọi xử lý một tệp. Gom đủ dữ liệu và kiểm tra mọi đầu ra trong thư mục tạm trước khi bàn giao.

    python3 -B scripts/classic.py hist.inp --mode hist -o out/hist.inp
    python3 -B scripts/classic.py A0A8.sh --mode srac --changes changes.json -o out/A0A8.inp

Chọn `--mode srac` cho mọi deck PIJ. CLI chạy validator trên nội dung cuối và dừng trước khi ghi tệp nếu gặp lỗi. Các chế độ `hist` và `corebn` trả mức kiểm tra bố cục.

Với .inp hoặc .srac thuần, lấy toàn bộ tệp. Với script, hỗ trợ một khối cat - << END_DATA. JSON nội bộ có hai khóa tùy chọn. edits là danh sách [dòng, cột, chuỗi cũ, chuỗi mới] tính từ 1 trong phần input. Cột tính theo byte, gồm khoảng trắng đệm. paths ánh xạ tên biến shell sang đường dẫn đã biết. Không yêu cầu người dùng viết JSON. Không truyền đường dẫn giả định.

Ví dụ đổi tiêu đề của corebn.inp SMR37 để kiểm tra bố cục, không thay thông số.

    {"edits":[[2,1,"Comment line 1: 3D","SMR37 reference 3D"]]}

Chỉ dùng chỉnh sửa cùng độ rộng, đúng định dạng, đúng thẻ. Giữ nguyên phần chú thích. Đọc lại kết quả và so với yêu cầu, gồm các thay đổi phụ thuộc ở tệp khác. Kiểm tra layout_only chỉ xác nhận thao tác trên mẫu. Không coi nó là xác nhận cú pháp hay vật lý. Nếu cần thêm dòng hoặc thay cấu trúc, báo giới hạn của khuôn. Không đưa tệp JSON ra ngoài. Xem checks.md cho các mẫu có chú thích sau cột 72.

Chạy từ thư mục skill. Dùng Python 3.10+ và PyYAML 6 cho deck.py. AI tự lập YAML nội bộ từ dữ liệu người dùng. Chỉ đưa input cần thiết vào ZIP.

## Theo thông số riêng

Tham khảo cấu trúc assets/B16N.yaml cho PIJ, HIST_PDStoPS.yaml cho chuyển dữ liệu, HIST_XYZ3D_init.yaml và COREBN_XYZ3D_go.yaml cho lõi XYZ. Không ghép B16N với lõi XYZ. Các ví dụ độc lập về vật lý. Tra scripts/01_input_grammar.yaml hoặc scripts/07_corebn_hist_grammar.yaml khi cần. Kiểm tra nguồn của mọi thông số kể cả mặc định. D là thư mục làm việc mới. Chỉ dùng lệnh cần thiết và đặt tên riêng cho từng ca PIJ.

    python3 -B scripts/deck.py "$D/pij.yaml" -o "$D/pij.inp"
    python3 -B scripts/deck.py "$D/pdstops.yaml" -o "$D/pdstops.inp"
    python3 -B scripts/deck.py "$D/hist.yaml" -o "$D/hist.inp"
    python3 -B scripts/deck.py "$D/corebn.yaml" --hist "$D/hist.yaml" -o "$D/corebn.inp"

Với thẻ chưa hỗ trợ, ưu tiên mẫu cùng loại đã có bằng chứng, so từng trường. Nếu không đủ căn cứ, nêu giới hạn cụ thể. Xem checks.md về phạm vi validator.

## Khi người dùng chọn SMR37

Mẫu SMP9 dựa trên Hình 11 của Hoang và cộng sự (2024), DOI 10.1016/j.nucengdes.2023.112892. Mô hình dự án 3D 37 bó mới, 200 MWt, bước 21,4173 cm, chiều cao hoạt tính 220 cm, nhiệt độ nhiên liệu 1145 K và nước đồng nhất 583,85 K, 34 trạng thái đến 900 EFPD. Kế thừa lớp kết cấu và lịch cháy của dự án. Job 89230 đã chạy trên cụm của dự án. Mẫu có chú thích sau cột 72 nên deck.py chặn kiểm tra định dạng. Báo rõ giới hạn này. Không tự áp dụng khi chỉ biết công suất và số bó.

Nếu người dùng yêu cầu giữ toàn bộ mẫu, dùng lệnh đầu. Khi chỉ đổi bố trí loại bó, dùng lệnh thứ hai. AI tự chuyển sơ đồ thành 9 dòng từ trên xuống, mỗi dòng 9 ký tự. Dấu chấm là nước, 1/2/3 là F235/F340/F445. Hỏi lại nếu thiếu hướng hoặc chú giải. Giữ 37 ô nhiên liệu và cơ cấu 21/8/8. Công cụ phân lại ID cùng loại theo thứ tự đọc, chỉ dùng khi ID cùng loại tương đương và người dùng không chỉ định ID riêng. Với thay đổi khác, xử lý riêng các trường liên quan.

    python3 -B scripts/smr37.py "$D/input.zip" --fig11
    python3 -B scripts/smr37.py "$D/input.zip" --map "$D/map.txt"

ZIP có 9 PIJ, HIST và COREBN. Mẫu gốc truyền thẻ PDStoPS qua script lúc chạy. Nếu cần thẻ rời, dùng HIST_PDStoPS.yaml và xác minh các unit, danh sách thành viên và liên kết với môi trường đích. MAP_CHECKED chỉ xác nhận ánh xạ. Đọc danh sách moved để báo những ID đã đổi tọa độ.
