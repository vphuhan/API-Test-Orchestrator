# F42. Scanner dùng id thật: id lấy từ GET và pha stateful

Trạng thái: kiểm · Mốc: W2 · Kiến trúc liên quan: `docs/arch/03-organization.md` (Scanner), `docs/features/F17-scanner.md`

## 1. Mục tiêu
- Ở `f17-l2` và `f17-l2-rep`, Scanner gửi khoảng 1.100 request POST tới một operation có lỗi K2 trong area. Request nào cũng bị 422, vì một trường id khác trong body là id tự sinh, không trỏ tới object có thật. Scanner gửi đúng operation và đúng loại giá trị lạ, nhưng không qua được bước validate nên không chạm tới logic.
- Tham số path cũng vậy: `st-scan` có sẵn `inject_real_ids` (điền id thật vào tham số path lấy từ `values.json`), nhưng Scanner không chạy `kit surface` trước, nên không có `values.json` và không tham số nào được điền (`spec.filtered.json` của `f17-l2`: mọi tham số path đều không có example).
- Pha fuzzing chỉ dùng `example` ở pha examples. Ở pha fuzzing, giá trị vẫn tự sinh, nên điền `example` là chưa đủ.
- Pha `stateful` của Schemathesis (dùng response của bước trước làm input cho bước sau) chưa được bật.

## 2. Thiết kế
### 2.1. Id thật lấy từ GET
- Trước khi quét, Scanner chạy `kit surface` một lần (0 token, chỉ GET). Lệnh này chụp các collection của mọi tài khoản và ghi `values.json` (`ids_by_collection`).
- `inject_real_ids` mở rộng theo ba hướng:
  1. **Tham số path:** như cũ, tra theo collection chứa tham số. Khi không có collection đó, tra theo tên tham số (2.1.1).
  2. **Trường id trong body JSON** (thuộc tính ở hai cấp đầu, kể cả phần tử của mảng): tên kết thúc bằng `id` hoặc `ids` nhưng khác `id`, giống `ref_fields` của F12. Tra collection theo tên (2.1.1).
  3. **Chế độ `enum`** (Scanner dùng): ngoài `example`, schema của tham số hoặc trường được gán thêm `enum` bằng danh sách id thật. Như vậy pha fuzzing ở mode positive chỉ dùng id có thật. Mode negative vẫn sinh giá trị ngoài `enum`, nên các ca "id không có" vẫn được thử.
- `st-scan --real-ids enum|example|off` (mặc định `example`, giữ hành vi cũ cho agent; `--no-real-ids` giữ cho tương thích).

#### 2.1.1. Tra collection theo tên (tổng quát, không theo service)
- Chuẩn hóa tên: chữ thường, bỏ ký tự không phải chữ hoặc số, bỏ đuôi `ids` hoặc `id`. Ví dụ `recipe_id`, `recipeId` đều thành `recipe`, `shoppingListId` thành `shoppinglist`.
- Khóa của mỗi collection (path không có tham số): đoạn cuối, và hai đoạn cuối ghép lại, đều bỏ `s` cuối. Ví dụ `/api/households/shopping/lists` có khóa `list` và `shoppinglist`.
- Chọn collection có khóa bằng đúng tên đã chuẩn hóa. Nếu có nhiều, chọn path ngắn nhất. Nếu không có khóa nào bằng, không điền.

### 2.2. Pha stateful
- Sau lượt quét thường của mỗi area, Scanner chạy thêm một lượt `kit st-scan --phases stateful` riêng, có thời gian riêng (`stateful_minutes`, mặc định 2). Lý do tách riêng: `--max-time` tính chung cho mọi pha, và pha fuzzing đã dùng gần hết 2 phút (`f17-l2`: 113 giây trên 120).
- Schemathesis 4.33 tự suy luận link giữa các operation (`location-headers` và `dependency-analysis`), nên không cần spec có `links`. Bộ lọc của `st-scan` vẫn bỏ PUT, PATCH, DELETE và thao tác toàn hệ thống.
- Lượt stateful cũng dùng `--real-ids enum`.

### 2.3. Cấu hình
```json
"scanner": {"enabled": true, "minutes_per_area": 2, "real_ids": true, "stateful_minutes": 2}
```
- `real_ids` mặc định bật, `stateful_minutes` mặc định 2 (0 là tắt). Scanner vẫn mặc định tắt, nên hành vi mặc định của department không đổi.
- `qadept_run.py`: `--scan-stateful-minutes`, `--scan-no-real-ids`.

## 3. Tiêu chí xong
1. L0: `inject_real_ids` điền id thật cho tham số path (theo collection và theo tên), cho trường id trong body (kể cả trong mảng và `anyOf`), gán `enum` ở chế độ `enum`, không đụng trường `id` và trường không tra được collection.
2. L0: `run_scanner` chạy `kit surface` trước, truyền `--real-ids enum`, và chạy lượt stateful khi `stateful_minutes > 0`.
3. Chạy Scanner thật trên Mealie (0 token, `--mode fake`, 3 area như `f17-l2`): tỷ lệ request 4xx do validate (422) của Scanner giảm rõ so với `f17-l2`, ghi số cụ thể theo operation POST.
4. Số lỗi cài sẵn được kích hoạt (`triggered-summary.json`) không giảm so với `f17-l2`. Chỉ ghi số tổng, không ghi tên lỗi.
5. Test cũ đạt.

## 4. Thay đổi code
- `src/agent_kit/lib/stscan.py`: `ref_base`, `collection_by_name` (tra collection theo tên); `inject_real_ids` điền tham số path (theo collection, không có thì theo tên) và trường id trong body (đi qua `anyOf`/`oneOf`/`allOf`, mảng ở mọi cấp, thuộc tính tới cấp 2), chế độ `strict` gán `enum`; trả (số tham số path, số trường body).
- `src/agent_kit/bin/kit`: `st-scan --real-ids example|enum|off`.
- `src/qadept/scan/scanner.py`: chạy `kit surface` trước khi quét khi `real_ids`; `scan_steps` thêm lượt `--phases stateful` riêng mỗi area khi `stateful_minutes > 0`; truyền `--real-ids enum` hoặc `off`.
- `eval/harness/qadept_run.py`: `--scan-stateful-minutes`, `--scan-no-real-ids`.
- `tests/test_f42_scanner_ids.py` (mới, 4 test).

Lần build đầu bỏ sót body có dạng mảng ở cấp ngoài cùng và thuộc tính `anyOf` bọc mảng (thấy khi xem `spec.filtered.json` của `f42-l1`); đã sửa trước `f42-l1b`.

## 5. Kiểm thử
- **30/11, L0** (0 token): `tests/test_f42_scanner_ids.py` 4/4 đạt, cả bộ `tests` 150/150. **Tiêu chí 1, 2, 5 đạt.**
- **30/11, kiểm offline trên spec Mealie** (0 token, `values.json` của `f42-l1`, 3 area): điền 9 tham số path và 6 trường body, gồm `recipeId` của `POST /api/comments` và của bulk add recipe (cả hai bị 422 100% ở `f17-l2`).
- **30/11, L1 `f42-l1` và `f42-l1b`** (`qadept_run.py --mode fake --scanner`, 3 area như `f17-l2`, 0 token, khoảng 14 phút mỗi lượt). `f42-l1` chạy với bản build đầu (body mảng chưa được điền ở 2 area đầu); `f42-l1b` chạy với bản đã sửa.

  | Request của Scanner (User-Agent schemathesis) | `f17-l2` | `f42-l1` | `f42-l1b` |
  | --- | --- | --- | --- |
  | Tổng | 14.969 | 11.476 | 13.269 |
  | 2xx | 1% | 54% | 34% |
  | 422 | 46% | 8% | 13% |
  | 5xx | 22% | 5% | 20% |
  | Nhóm `st-triage` / finding thẳng | 16 / 3 | 21 / 5 (5 xác minh) | 25 / 10 (4 xác minh, 6 trả về) |
  | Lỗi cài sẵn kích hoạt, chỉ traffic Scanner | 1 | 2 | 1 |
  | Lỗi cài sẵn kích hoạt, cả lượt | 2 (Tester thật) | 3 (session giả) | 1 (session giả) |

  Theo operation: `GET .../{item_id}` từ 0 đến 2% 2xx lên 50 đến 95%; `POST /api/comments` từ 0 lên 153/202 2xx ở `f42-l1`.

  **Số đo bị nhiễm, chưa dùng để kết luận.** Cả hai lượt chạy chồng lên `f40-l2-rep` (lượt thật, bắt đầu 11:53) trên cùng service Mealie. Traffic của cả hai lượt có 851 và 673 request không phải của Scanner, chủ yếu của `f40-l2-rep` (scenario có DELETE recipe, request `Python-urllib`). Ở `f42-l1b`, toàn bộ 879 request `POST /api/comments` bị 400 vì recipe id không còn trong bảng `recipes` (GET `/api/recipes` trả `total` 0 ở giây 242). Nghĩa là dữ liệu nền đã bị đổi giữa lượt, và đó cũng là lý do có thể khiến 6 finding bị trả về và số lỗi kích hoạt giảm ở `f42-l1b`. **Tiêu chí 3:** chiều hướng đạt (422 giảm từ 46% xuống 8 đến 13%), cần đo lại khi service không dùng chung. **Tiêu chí 4:** chưa kết luận.

- **30/11, ảnh hưởng lên `f40-l2-rep`** (0 token): cả hai lượt L1 khởi động bằng `docker rm -f qa-tool-mealie-multi-eval`, cùng tên tool container của `f40-l2-rep`. Từ 12:28, 92/92 lần chạy lại của Verifier bên đó là `ERROR`, 46/46 finding `returned`. Tester bên đó không bị ảnh hưởng: tỷ lệ PASS và FAIL trước và trong khung giờ chồng tương đương (34/12, 58/30). Traffic bên đó từ 12:09 bị ghi vào file của F42; em tách 1.524 request (bỏ request Schemathesis và `kit surface`) ra `eval/results/f40-l2-rep/mealie-multi-eval/traffic-recovered.jsonl`, mỗi dòng có `recovered_from`. Trong đó có thể lẫn khoảng vài chục request `bench-kit/test` do Verifier của F42 chạy lại finding Scanner. Khoảng 12:37 đến 12:40 không có log. Bài học đã ghi vào memory: kiểm `ps` trước khi chạy `qadept_run`.

- **30/11, L1 `f42-l1c`, đo lại sạch** (0 token, cùng lệnh, có khóa theo case F44; traffic chỉ gồm Scanner 13.456, `kit surface` 411, Verifier 20, harness 12; không có lượt nào khác).

  | Request của Scanner | `f17-l2` | `f42-l1c` |
  | --- | --- | --- |
  | Tổng | 14.969 | 13.444 |
  | 2xx | 1% | 56% |
  | 422 | 46% | 17% |
  | 5xx | 22% | 3% |
  | Nhóm `st-triage` / finding thẳng | 16 / 3 (3 xác minh) | 25 / 6 (5 xác minh, 1 trả về) |
  | Lỗi cài sẵn kích hoạt, chỉ traffic Scanner | 1 (1 core) | 2 (1 core) |
  | Lỗi cài sẵn kích hoạt, cả lượt | 2 (Tester thật) | 2 (session giả) |

  Theo operation: `GET .../{item_id}` lên 41 đến 95% 2xx (cookbooks còn 1.234 lần 404 vì id thuộc household khác); `POST /api/comments` 312/376 2xx (trước 0/1.066); `POST .../lists/{id}/recipe` 26/134 2xx (trước 4/1.122). `POST /api/households/cookbooks` vẫn 75% 422 (body không có trường id; 422 do giá trị khác). 5xx giảm từ 22% xuống 3% vì phần lớn 5xx cũ là cùng một lỗi lặp lại với id tự sinh. **Tiêu chí 3 đạt** (422 từ 46% xuống 17%). **Tiêu chí 4 đạt** (Scanner một mình kích hoạt 2 lỗi cài sẵn so với 1; cả lượt với session giả bằng `f17-l2` có Tester thật). Kết quả `eval/results/f42-l1c/`, bản chỉ Scanner `eval/results/f42-l1c-scanonly/`.

- **01/12, L2 `f42-l2-scanner`** (relay, lượt full 6 area bench, Scanner bật, 3,78 USD; dùng code ở `final-freeze`): 50 finding accepted, **21 bug key** so với 21,7 của 3 lượt hiệu chỉnh không Scanner (-0,7). Scanner không thêm lỗi thật trên bench K3 đến K6. Giữ Scanner tắt mặc định.

## 6. Đánh giá theo phần
- **Id thật cho tham số path:** chắc. Tỷ lệ 2xx của GET chi tiết tăng rõ ở cả hai lượt; đây là phần không phụ thuộc dữ liệu bị đổi giữa lượt.
- **Id thật trong body:** điền đúng trên spec thật (kiểm offline) và có hiệu quả trên service (`f42-l1c`: `POST /api/comments` từ 0 lên 83% 2xx). Body không có trường tham chiếu thì không đổi (`POST /api/households/cookbooks`).
- **Một lượt sạch, chưa lặp:** số lỗi cài sẵn kích hoạt chỉ chênh 1; cần thêm lượt nếu muốn dùng làm bằng chứng mạnh. Chưa đo Tester thật xử lý triage unit mới (L2).
- **Pha stateful:** chạy được. Schemathesis tự suy ra link (cookbooks: 2 link, 445 kịch bản) và tìm được 5xx chỉ xuất hiện khi gọi theo chuỗi. Chưa tách được đóng góp riêng của pha này vào số lỗi.
- **Rủi ro mới:** Scanner có id thật nên ghi được dữ liệu thật (tạo comment, thêm recipe vào list, tạo food có label). Với `enum`, Scanner chạm vào object có sẵn của fixture nhiều hơn trước. Proxy giới hạn write scope trên target thật; trên case eval thì DB được reset giữa các lượt.

## 7. Còn mở
- Chỉ dùng id của tài khoản đầu tiên. Id thuộc scope khác (để Scanner thử K4) là việc sau.
