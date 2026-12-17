# PIJ từ mô tả

Đọc lời mô tả, bảng và tệp đính kèm trước. Xác định thanh hay bó, hình học, miền đối xứng, vùng vật liệu, thư viện, điều kiện biên, chế độ cháy và đầu ra. Khi sửa một mẫu cụ thể, kế thừa các trường ngoài yêu cầu. Khi tạo mô hình mới, lập danh sách tham số đã cho, suy ra chắc chắn và còn thiếu. Hỏi gộp phần thiếu hoặc mâu thuẫn, kể cả việc chọn giá trị vật lý từ mẫu nếu cần. Người dùng có thể trả lời bằng lời.

## Chọn khuôn

Ưu tiên tệp người dùng chỉ rõ, kể cả phiên bản thư mục. Nếu chưa có tệp, đối chiếu với các mẫu đi kèm. Chọn theo cấu trúc vùng, thứ tự vật liệu, số đồng vị, biên, nhóm năng lượng và lịch cháy. Không chọn chỉ vì tên nhiên liệu giống nhau.

| Tên cho công cụ | Nguồn và phạm vi |
|---|---|
| Test | Pin-cell UO₂, IGT 4, 7 vùng, 3 vật liệu, 107 → 16 nhóm, không cháy. Bản Test.inp gốc của ca kiểm tra JENDL-4.0, mốc job 88989 và 89745. Đường dẫn lib/pfast đòi hỏi lib trỏ tới thư mục pds của thư viện. |
| Đường dẫn tới AUOX445.sh | Ưu tiên khi cần mốc bó UO₂–ZIRL 4,45% và người dùng có deck tương ứng. PIJ IGT 16, 604 vùng, 81 vị trí mô hình, JENDL-4.0 và 60 khoảng cháy. Thẻ A002X02X mang chú thích FeCrAl/End cap từ mẫu cũ nhưng có thành phần nền Zr. Kiểm tra thành phần trong thẻ khi nhận diện vật liệu. |
| A0A8, B0A8, C0A8 | Ba deck PIJ của SMR37 SMP9 job 89230, IGT 16, 81 vị trí mô hình, 604 vùng, 9 vật liệu, 107 → 4 nhóm, 60 khoảng cháy. lib trỏ tới thư mục SRACLIB-JDL40. Kiểm tra từng deck, vị trí ống và bản đồ vật liệu. |
| Đường dẫn .inp, .sh, .csh hoặc .srac | Trích một khối END_DATA bằng classic.py. Đối chiếu cả các case nối tiếp. Chỉ dùng đường dẫn do môi trường chạy hoặc người dùng xác định. |

Nếu không khớp cấu trúc, tìm khuôn khác đã được cung cấp. Khi người dùng cho phép kiểu tiêu chuẩn hoặc chưa ràng buộc kiểu và dữ liệu đủ, dùng bộ sinh trong [write.md](write.md) nếu hỗ trợ đầy đủ mô hình. Báo rõ kiểu đã dùng. Khi bắt buộc giữ khuôn, báo đúng thẻ hoặc dữ liệu cần thêm. Không tự bỏ đồng vị, gộp vùng hoặc thay lịch cháy cho vừa mẫu.

Với deck AUOX445 do người dùng cung cấp, chạy `python3 -B scripts/check_auox445.py /duong-dan/AUOX445.sh`. Phép thử đọc đủ 14 case, đối chiếu các mật độ của hai vùng nhiên liệu và xác nhận biến thể 950 K chỉ đổi đúng hai thẻ nhiệt độ. Nếu có output tham chiếu của bó, so đường k∞ trên các mốc độ cháy chung sau khi chạy SRAC. Ca pin-cell cùng độ làm giàu dùng hình học IGT 4 và có đường k∞ riêng.

## Từ ngôn ngữ tự nhiên đến trường cụ thể

Dùng Python 3.10+ và PyYAML 6 ở thư mục skill. Ví dụ “Dùng thanh Test, tăng nhiệt độ nhiên liệu lên 950 K, giữ phần còn lại”.

1. Chạy `python3 -B scripts/pij_template.py Test` để đọc trường. Với script chứa biến, truyền `--request paths.yaml` gồm khóa paths như [write.md](write.md). Mỗi trường hiển thị dòng gốc và giá trị để đối chiếu. Tên đầy đủ gồm CASEID, ID vật liệu, thuộc tính và ID đồng vị khi cần.
2. Tạo tệp tạm nội bộ theo mẫu dưới đây. Dùng chuỗi số thập phân có dấu chấm để giữ chính xác. Luôn chuyển độ C sang K, mm sang cm khi đã rõ đơn vị. Mật độ đồng vị theo đơn vị nguyên tử/(barn·cm). Nếu chỉ có độ làm giàu, xác định cơ sở phần trăm, thành phần, mật độ, quy ước và dữ liệu chuyển đổi trước khi sửa. Không dùng phần trăm làm mật độ. “Chỉ đổi nhiệt độ” nghĩa là giữ nguyên mật độ. Chỉ hỏi về mật độ khi yêu cầu đổi trạng thái chưa xác định phạm vi.

    ```yaml
    set:
      TEST.FUELX01X.temperature_K: "950.0"
    ```

3. Chạy `python3 -B scripts/pij_template.py Test --request change.yaml -o out.inp`. Đọc danh sách edits và đối chiếu từng thay đổi với yêu cầu ban đầu. Nếu cần nhiều phương án, tạo từng bản từ cùng khuôn gốc. Mỗi lần chạy cần vùng PDS riêng.

## Phạm vi sửa

- Nhiệt độ và mật độ dùng đúng vật liệu, ví dụ `B0A8.B004X04X.density.XU050000`. Xác định vai trò vật liệu bằng sơ đồ vùng và thành phần. Có thể có nhiều vùng H₂O. Khi phạm vi chưa rõ, hỏi vùng nào cần đổi. Kiểm lại các đồng vị liên quan, nhiệt độ và đơn vị. Không thay toàn cục theo chuỗi số.
- Với Test, `TEST.rx_cm.3` là biên thứ tư của mảng RX đánh số từ 0. Đối chiếu ánh xạ R–S và M–R để nhận diện các biên. Kiểm tra các biên chia nhỏ, tham số vật liệu phụ thuộc và biên ngoài trước khi đổi.
- Với IGT 16, `rings` trong kết quả đọc liệt kê các nhóm theo thứ tự trên thẻ. Đối chiếu với MAR, IXP, IYP và hệ số lặp. Để đổi mọi nhóm có cùng dãy bán kính, dùng cấu trúc dưới đây khi đã xác nhận cùng loại thanh. Ví dụ dùng A0A8 đi kèm. Số 72 là số vị trí trong miền mô hình. Tham số count kiểm soát số vị trí sau khi khai triển. Khi chỉ đổi một nhóm, dùng đúng khóa từ keys trong set, áp dụng cho toàn bộ repeat. Nếu cần tách một phần của nhóm lặp, phải đổi cấu trúc.

    ```yaml
    rings:
      - case: A0A8
        from_cm: ["0", "0.40960", "0.41780", "0.47500"]
        to_cm: ["0", "0.40800", "0.41780", "0.47500"]
        count: 72
    ```

Công cụ kiểm tra bộ đọc SRAC theo profile sracMax và so lại các trường đã nhận diện. PIJ_FIELDS_CHECKED chỉ xác nhận các trường và cấu trúc đã đọc. Rà cảnh báo theo [checks.md](checks.md), kể cả cột 72 và phần chú thích cũ. Nếu có cảnh báo, không báo SYNTAX_PASS. Không gán kết quả lịch sử cho input mới. Khi chỉ cần sao chép nguyên khuôn dùng classic.py. Với sửa đổi ngoài phạm vi trường được hỗ trợ, kiểm tra riêng thẻ và quan hệ phụ thuộc theo tài liệu trước khi xuất.
