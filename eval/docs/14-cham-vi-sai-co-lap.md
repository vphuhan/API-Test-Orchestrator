# Chấm vi sai có cô lập (eval-v1, phần Kiểm)

Chốt ngày 26/11/2026, **trước khi chấm lại lượt cũ**. Sửa luật sau khi đã thấy số thì ghi rõ trong report.

**Sửa lần 1 (26/11, anh duyệt):** sau khi chấm thử một lượt ở ticket 109 và một lượt ở ticket 114, trước khi chấm lại bộ 8 ticket. Thêm luật tiền đề đạt (khe hở: mục cần dữ liệu bước trước bị hỏng khi chạy riêng trên bản vá), đổi tên "bị trạng thái che", ghi rõ trần reset tính chung hai bản.

Phạm vi: dụng cụ chấm và reset. Không đổi agent, đáp án, bộ lỗi, công thức điểm. Số đo nền: `research/reports/Cô lập test API khi chấm trên service có database.md`.

## Từ dùng

- **Mục:** một test hoặc một kịch bản agent viết (kịch bản mang tên `scn-<tên>`, bỏ `suite-*`, `snap-*`).
- **Bản:** bản lỗi và bản vá.
- **Reset đầy đủ:** reset hiện có (khởi động lại app). **Reset nóng:** xóa file tải lên, tạo lại database từ template, không khởi động lại app. Lỗi xóa file phải làm reset thất bại.
- **Chữ ký:** test: (kết quả, mã trạng thái, tập câu kiểm sai đã sắp xếp). Kịch bản: (kết quả, số thứ tự bước hỏng, mã trạng thái bước đó, tập câu kiểm sai). Kết quả là `PASS`, `FAIL`, `BLOCKED` hoặc `ERROR`. Mục `PASS` thì chữ ký chỉ là `PASS`. Không so thân response.

## Cách chạy mỗi bản

1. **Chạy riêng:** mọi mục, 2 lượt. Đầu mỗi lượt reset đầy đủ; trước mỗi mục reset nóng. Health hỏng sau reset, hoặc mục không nhận được response: reset đầy đủ rồi chạy lại riêng mục đó một lần.
2. **Chạy chuỗi:** 1 lượt, reset đầy đủ rồi chạy mọi mục theo đúng thứ tự agent chạy lần đầu. Không chạy chồng với chạy riêng trên cùng môi trường.
3. Container chạy test sống suốt lượt, mỗi mục một `docker exec`.

## Kết quả của một mục trên một bản

Xét theo thứ tự:

| Điều kiện | Kết quả bản đó |
|---|---|
| Hai lượt chạy riêng khác chữ ký | `chap_chon` |
| Chuỗi cùng chữ ký với chạy riêng | chữ ký chạy riêng |
| Chuỗi `FAIL` với chữ ký khác chạy riêng | chạy lại chuỗi một lần; chuỗi lần hai khác chuỗi lần một ở mục đó thì `chap_chon`, giống thì **delta debugging** |
| Còn lại (chuỗi khác nhưng không `FAIL`) | chữ ký chạy riêng; chuỗi `PASS` mà chạy riêng không `PASS` thì đếm vào **chỉ đạt nhờ dữ liệu có sẵn** và xét thêm ở mục "Tiền đề đạt" |

**Delta debugging:** đơn vị cắt là các mục đứng trước trong chuỗi. Tìm tập con nhỏ (giữ thứ tự) sao cho reset nóng, chạy tập con, rồi chạy mục cho đúng chữ ký của chuỗi; tập tìm được phải ra lại đúng chữ ký khi chạy thêm một lần. Tìm được: kết quả là chữ ký đó, kèm **tiền tố**. Không tìm được hoặc chạm trần: `khong_xac_dinh`.

**Trần:** 30 reset mỗi mục và 300 reset delta debugging mỗi lượt (một ticket của một cấu hình), cả hai trần tính chung hai bản và chung cả hai loại cắt (cho `FAIL` và cho tiền đề đạt). Mục chạm trần được liệt kê cho phiên mù.

## Tiền đề đạt (chỉ xét trên bản vá)

Điều kiện: trên bản vá, chạy riêng ổn định nhưng không `PASS`, còn chuỗi `PASS`; và bản lỗi **không** có tiền tố gây `FAIL`.

1. Chạy lại chuỗi một lần; mục đó không còn `PASS` thì `chap_chon`.
2. Delta debugging trên bản vá: đơn vị cắt là các mục đứng trước trong chuỗi, đích là `PASS`; tập tìm được phải ra `PASS` thêm một lần.
3. Tìm được: **cả hai bản** chạy lại mục với tiền tố đó (reset nóng, 2 lượt; khác chữ ký là `chap_chon`), và đó là kết quả để ghép.
4. Không tìm được hoặc chạm trần: `khong_xac_dinh`.

Bản lỗi đã có tiền tố gây `FAIL` thì tiền tố đó được ưu tiên, không xét tiền đề đạt.

## Ghép hai bản

- Bản lỗi dùng tiền tố nào thì bản vá được chạy lại với đúng tiền tố đó (reset nóng, 2 lần; khác nhau là `chap_chon`). Một mục trong tiền tố không ra được kết quả `PASS` hay `FAIL` trên bản vá (`BLOCKED`, `ERROR`) thì `khong_xac_dinh`.
- Xếp lớp theo thứ tự: `chap_chon` ở bản nào thì `khong_on_dinh`; `khong_xac_dinh` ở bản nào thì `khong_xac_dinh`; `BLOCKED` hoặc `ERROR` ở bản nào thì `loi_ha_tang`; còn lại `khac_biet` (lỗi `FAIL`, vá `PASS`), `fail_ca_hai`, `pass_ca_hai`, `nguoc`.
- Mục `khac_biet` mà bản lỗi `FAIL` với mã 5xx: xác nhận thêm một lần bằng reset đầy đủ trên bản lỗi (kèm tiền tố nếu có); khác chữ ký thì `khong_on_dinh`.
- Requirement: `khong_xac_dinh` của mục được tính như các mục không kết luận được (nhóm `khong_xac_dinh` của requirement).

## Điểm (không đổi)

Lỗi bắt được: requirement agent kết luận không đạt có mục `khac_biet` quy được về đúng một bản vá. **Quy lỗi:** với mỗi mục `khac_biet`, dựng bản lỗi cộng đúng một bản vá, reset nóng, chạy tiền tố (nếu có) rồi mục; `PASS` thì quy cho bản vá đó.

## Cột báo riêng: cắt theo kết quả gốc (không tính điểm)

Chỉ cho lượt có ghi kết quả lúc agent chạy. Mục có kết quả gốc `FAIL` mà kết quả chính trên bản lỗi là `PASS`: delta debugging trên **toàn bộ request ghi** (POST, PUT, PATCH, DELETE, không tính request nội bộ của harness) đứng trước lần chạy gốc trong `traffic.jsonl`, nối lại id mới sinh. Đếm số mục tái hiện được đúng chữ ký gốc trên bản lỗi, và trong đó số mục đạt trên bản vá. Cùng trần như trên, đếm riêng. Lượt không có kết quả gốc ghi `N/A`. Việc cho mọi cấu hình lưu kết quả gốc làm ở đợt đo sau.

## Số phải báo

Số mục theo lớp; số `chap_chon`, chỉ đạt nhờ dữ liệu có sẵn, phải delta debugging (tách hai loại cắt), được tiền đề đạt cứu, chạm trần; số reset nóng, reset đầy đủ; thời gian.

## Tiêu chí xong

1. Reset nóng cho cùng dữ liệu, schema, file và kết quả API đọc như reset đầy đủ trên cả hai bản.
2. Trên một ticket có kịch bản nhiều bước, chạy riêng bằng reset nóng ra cùng chữ ký từng mục như chạy riêng bằng reset đầy đủ.
3. Chấm một lượt hai lần chỉ được khác nhau ở mục đã xếp không ổn định; nêu số lượng.
4. Kiểm hai chiều vẫn 32/32 và 0/32; test offline đạt.
5. Report có số cũ và số mới ở hai cột ghi rõ cách chấm.
