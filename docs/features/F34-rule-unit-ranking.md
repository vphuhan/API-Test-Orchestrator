# F34. Rule unit: bỏ trần 12, xếp hạng theo nguồn, chạy theo thứ hạng

Trạng thái: kiểm · Mốc: sau bàn giao 30/11 · Kiến trúc liên quan: `docs/arch/05-work-and-state.md` mục 2, `docs/arch/06-workflow.md` mục 1

## 1. Mục tiêu
- Analyst (F13) chặn cứng 12 rule unit mỗi area để giữ chi phí khi Analyst còn mới. Unit thứ 13 trở đi bị bỏ dù có nguồn tốt; thứ tự giữ là thứ tự agent viết ra.
- Ưu tiên hiện tại chỉ theo `risk` do Analyst tự đánh (2, 1, 0). Unit có kỳ vọng trích từ docs hay acceptance criteria không được chạy trước unit chỉ có giả thuyết.
- Dispatcher tạo task theo thứ tự area (chữ cái), nên khi chạm ngân sách, area đứng sau mất cả unit tốt nhất của nó trong khi area đứng trước đã chạy cả unit yếu.
- Hướng đã chốt (DECISIONS 30/11): Tester tìm lỗi mà tool quét bỏ sót; K1, K2 để cho Scanner.

## 2. Thiết kế
### 2.1. Analyst sinh nhiều hơn, cắt theo hạng
- `MAX_UNITS` từ 12 lên 40, chỉ để chặn sinh lan man. Trước khi cắt, xếp unit theo hạng (2.2), nên phần bị cắt là phần yếu nhất, không phải phần viết sau.
- Prompt: sinh **mọi** luật có nguồn, rồi các giả thuyết mạnh; ưu tiên luật nghiệp vụ, quyền, cô lập dữ liệu, chuyển trạng thái, nhất quán giữa operation (loại tool quét theo spec bỏ sót). Không sinh unit chỉ để thử đầu vào sai kiểu hay thiếu trường (Scanner làm).
- Aspect Analyst được dùng: các aspect trong cấu hình `aspects` cộng `K7`. Cấu hình không có `K2` thì unit K2 của Analyst bị bỏ (lý do "aspect ngoài cấu hình"). Task gửi Analyst có trường `aspects`.

### 2.2. Hạng của unit (`priority`)
`priority = 3 × điểm nguồn + điểm rủi ro`:

| Nguồn của expectation gắn với unit | Điểm |
| --- | --- |
| `docs` (docs, wiki, user story, acceptance criteria) | 3 |
| `spec` (mô tả trong spec), `tests` (test của repo) | 2 |
| Không có expectation (giả thuyết từ code, common-sense) | 1 |

Điểm rủi ro: `high` 2, `medium` 1, `low` 0. Rule unit của Analyst có hạng 3 đến 11; skeleton unit giữ 0. Một unit có nguồn docs và rủi ro thấp (9) đứng trên giả thuyết rủi ro cao không nguồn (5): giả thuyết không nguồn hay ra finding độ tin thấp.

### 2.3. Dispatcher chạy theo hạng trên toàn campaign
- Task vẫn gom unit cùng area (Tester dùng một area map), mỗi task tối đa `task_units`, cắt theo hạng trong area.
- Thứ tự tạo task (tức thứ tự chạy, vì `next_task` lấy theo id) xếp theo hạng cao nhất trong task, rồi area, rồi thứ tự trong area. Area nào cũng được chạy phần tốt nhất trước khi ngân sách hết.
- Unit chưa chạy khi hết ngân sách giữ `ready`, đã hiện trong report (cột `ready` của bảng độ phủ).

## 3. Tiêu chí xong
1. Ingest giữ được hơn 12 unit; khi quá 40, phần bị bỏ là phần hạng thấp nhất (L0).
2. `priority` đúng công thức cho bốn trường hợp nguồn (L0).
3. Cấu hình không có `K2`: unit K2 của Analyst bị bỏ, K7 vẫn giữ (L0).
4. Hai area, hạng xen kẽ: task đầu tiên là của area có unit hạng cao nhất, không theo chữ cái (L0).
5. Test cũ đạt. Không chạy lượt LLM trong F34; hiệu quả đo chung với F35.

## 4. Thay đổi code
- `src/qadept/roles/analyst.py`: `MAX_UNITS` 40; `rank`, `allowed_aspects`, `DEFAULT_ASPECTS`; task có `aspects`; ingest bỏ unit có aspect ngoài cấu hình, tính `priority` theo 2.2, xếp rồi mới cắt.
- Prompt Analyst (hướng giả thuyết vào lỗi tool quét bỏ sót, sinh mọi luật có nguồn, chỉ dùng aspect trong `aspects`): chuyển sang branch F35 vì đổi hành vi agent, cần đo trước khi nhận. Trên `develop`, ingest vẫn bỏ unit có aspect ngoài cấu hình.
- `src/qadept/dispatch/queue.py`: `make_tasks` sắp task theo hạng cao nhất trên toàn campaign.
- `src/qadept/dispatch/dispatcher.py`, `src/qadept/cli.py`: `analyst_aspects` từ cấu hình `aspects`.
- `tests/test_f34_ranking.py` (mới, 4 test); `tests/test_f13_analyst.py`: hạng mới, task có K2 để giữ ý của test cũ.

## 5. Kiểm thử
- **30/11, L0** (0 token): 108/108 đạt.
  - `test_hang_theo_nguon_va_rui_ro`: docs thấp rủi ro 9, spec cao 8, tests 6, không nguồn cao 5. **Tiêu chí 2 đạt.**
  - `test_aspect_theo_cau_hinh`, và trong `test_ingest_giu_hon_12_cat_theo_hang_bo_k2`: unit K2 bị bỏ với lý do "aspect ngoài cấu hình". **Tiêu chí 3 đạt.**
  - `test_ingest_giu_hon_12_cat_theo_hang_bo_k2`: 19 unit hợp lệ, trần 13: giữ 13 (hơn 12), luật docs viết cuối cùng vẫn được giữ, phần bị cắt là giả thuyết không nguồn. **Tiêu chí 1 đạt.**
  - `test_task_chay_theo_hang_tren_toan_campaign`: area `zz` có unit hạng 11 được chạy trước area `aa` hạng 0. **Tiêu chí 4 đạt.**
- Chưa chạy lượt LLM (tiêu chí 5: đo chung với F35).

## 6. Đánh giá theo phần
- **Hạng:** công thức đơn giản, trọng số đặt tay; chưa có số đo cho thấy unit nguồn docs ra finding đúng nhiều hơn. Lượt F35 sẽ cho số đầu tiên.
- **Cắt theo hạng:** chắc (L0). Analyst có thể vẫn tự dừng dưới 40 unit; prompt mới yêu cầu sinh mọi luật có nguồn.
- **Thứ tự chạy:** chắc (L0). Skeleton unit hạng 0 nên chạy sau mọi rule unit (xem mục 7).
- **Prompt Analyst:** phần đổi hướng nằm ở F35, chưa đo.

## 7. Còn mở
- Skeleton unit giữ hạng 0: K4 skeleton (cô lập dữ liệu) có thể đáng chạy sớm hơn rule unit yếu. Chờ số đo.
- Analyst không còn bị chặn 12 nên chi phí Tester mỗi area tăng; ngân sách vẫn chặn bằng `hard_usd`.
