# Những điều cần anh kiểm (27/11/2026)

## A. Quyết định thiết kế cần anh chốt
1. (Đã chốt 27/11: không chạy code, chỉ HTTP. Xem DECISIONS.)
2. (Đã chốt 27/11: giữ nguyên mọi thứ repo có.)
3. (Đã chốt 27/11: không đưa spec sẵn, agent tự gọi `/openapi.json`. Xem DECISIONS.)
4. Ba điều kiện A/B/C ở `DESIGN.md` mục 3 đủ chưa? Có cần thêm D: có source và docs, không kit?
5. Thước đo chính: số lỗi bắt được (tự động) hay thêm cả báo nhầm và lỗi thật ngoài nhãn?

## B. Em đã xóa, cần anh xác nhận không tiếc
- Mode 1: `ticket_score`, `req_judge`, `scoped_summary`, `tier3`, `us/` (ticket, BRD), playbook `scoped`, nguyên tắc `stay-in-scope`, `ask-dont-guess`, cổng `done`, `verdict`.
- Docs discovery: `reqs`, `docunits`, `docs`, `docs_progress`, `agent_input/docs`.
- Tầng 2: `mutation.py`, `mutation/`, khối coverage trong `case.yaml`.
- Toàn bộ variant, prompt, test cũ.
- Bản source lạ (version 2.8.0) đã chuyển sang thư mục tạm của phiên, không xóa hẳn: `/private/tmp/claude-501/-path-to-API-Test-Orchestrator/72df5b99-5661-4dab-9c72-776293104390/scratchpad/removed/source-2.8.0`.
- Mọi thứ còn nguyên ở repo cũ.

## C. Còn thiếu (chưa có, cần dựng)
1. **Source đúng bản:** `tools/fetch_source.sh` chưa chạy, cần anh cho phép tải. Sau đó kiểm source khớp image.
2. **Runner mới** thay `legacy/bench_legacy.py` (1500 dòng, gắn codex và pipeline nhiều stage): chỉ cần mount repo, chạy Claude Code một phiên, ghi traffic và log.
3. **Sổ phát hiện và báo cáo (đã dựng bản tối thiểu 27/11: `kit finding`, `kit done`; chưa có `kit report`):** `findings`, `report`, cổng `done` đã bỏ vì buộc nguồn là trích docs. Mode 2 cần nguồn kiểu `file:dòng` kèm request tái hiện. `invariants --post`, `verify5xx`, `spec-correct` đang chờ sổ này (`reference/deferred/`).
4. **Phiên chấm LLM mù** cho phát hiện (DESIGN mục 4.2). Chưa có cho Mode 2.
5. **Nhãn "thấy được qua code"** cho 32 lỗi (DESIGN mục 4.3).
6. **Variant mới** cho A/B/C, sau khi có runner.
7. **Test:** chưa có test nào. Mới kiểm cú pháp và import.

## D. Rủi ro đáng nghĩ
- **Lộ đáp án:** `eval/cases/*/env/overlay-fixed` chứa code đã vá, và `env/fixture_build.py` có ghi chú tiền đề lỗi. Phải đảm bảo runner không mount thư mục `env` cho agent.
- **Lỗi upstream quen thuộc:** 32 lỗi là commit sửa lỗi thật của Mealie, model có thể đã thấy trong dữ liệu huấn luyện. Cần nghĩ cách đối chứng (ví dụ so điều kiện A và B cùng model).
- **Một case, một lượt:** mốc cũ chỉ 1 lượt, chưa đóng băng, dao động lớn. Kết luận B hơn A cần lặp.
- **Lỗi xuyên area (thêm 29/11):** mỗi session chỉ thấy area của mình, nên lỗi ở quan hệ giữa hai area không có unit. Cách tách hiện tại cắt theo thứ tự path nên làm vấn đề nặng hơn trên hệ thống đích. Phương án ở `docs/features/F29-cross-area.md`.
- **Token:** theo quy tắc cũ, em chỉ chạy lượt nhỏ và hỏi anh trước lượt đo lớn.
