# Tạo ca kiểm thử mới

Đặt S trỏ đến thư mục skill đã giải nén. Trong thư mục trống, chạy thử ca bó BEAVRS B16N bằng các lệnh sau.

```bash
cp "$S/assets/B16N.yaml" B16N.yaml
python3 "$S/scripts/deck.py" B16N.yaml -o B16N.inp > B16N.validation.json
python3 "$S/scripts/deck.py" B16N.inp --check srac --profile sracMax
```

Ca B16N là lát nhiên liệu mới 1,6%, 2D, không BPRA, không thimble đo, NXR=1, IC20=0. Mẫu lấy từ BMIC_fix trong bộ kiểm chứng B16_NXR1. Giữ nguyên bốn tiền tố vật liệu khác nhau. Các đường dẫn lib/ và pds/ trong deck là tương đối với thư mục thực thi SRAC. Bộ thư viện và chương trình cần do người dùng cung cấp khi chạy thật.

Job lịch sử 89002 cho k_inf = 1,00152 với cả input tham chiếu đã sửa và input sinh. Ba thành viên MACRO có sai khác số nhỏ. Đây là mốc tái lập cùng môi trường. Khi thay vật liệu hoặc hình học cần mốc đối chiếu riêng.

## Kiểm tra dữ liệu lõi

Nếu có thư mục BEAVRS-SRAC theo cấu trúc dự án, chạy `python3 "$S/scripts/beavrs.py" BEAVRS-SRAC`. Công cụ đọc assembly_map.csv và assemblies/axial_intervals.csv. INCOMPLETE trả mã 1 và liệt kê khoảng thiếu tính từ 1. MAP_ONLY chỉ xác nhận số vị trí, tọa độ, tính liên tục và có mã ca.

Đối chiếu [đặc tả BEAVRS 2.0.2 của MIT, Bảng 21](https://bpb-us-e1.wpmucdn.com/sites.mit.edu/dist/9/643/files/2017/01/BEAVRS_2.0.2_spec.pdf#page=77) cho Cycle 1 HZP theo trạng thái đo. Kiểm nguồn trong PROVENANCE.md, bao gồm chênh lệch số BPRA 1266 và 1268. Để tạo ca toàn lõi, cần ánh xạ 193 bó và từng lớp trục tới vật liệu, cấu hình BPRA, RCCA, thimble, lưới giằng, phản xạ và thành viên PDS thực có. Báo thiếu dữ liệu khi chưa xác nhận được các mục này. Tách k_inf của lát bó và k_eff toàn lõi khi báo cáo.

## Ví dụ cú pháp HIST và COREBN

Các mẫu XYZ3D là ví dụ hồi quy 37 bó, dùng riêng để kiểm tra cách ghép hai YAML. Không dùng làm số liệu BEAVRS.

```bash
python3 "$S/scripts/deck.py" "$S/assets/HIST_PDStoPS.yaml" -o pdstops.inp
python3 "$S/scripts/deck.py" "$S/assets/HIST_XYZ3D_init.yaml" -o hist.inp
python3 "$S/scripts/deck.py" "$S/assets/COREBN_XYZ3D_go.yaml" --hist "$S/assets/HIST_XYZ3D_init.yaml" -o corebn.inp
```

