# F30. Analyze mode và bản bàn giao chạy trên repo thật

Trạng thái: kiểm (L0, L1, L2 đạt; chưa chạy trên hệ thống đích thật) · Mốc: W6 (bản rút gọn, làm trước W2 đến W5 vì cần bàn giao ngày 30/11) · Kiến trúc liên quan: `docs/tech/05-cli-config.md`, `docs/tech/07-build-strategy.md` mục 3 (W6), `docs/arch/08-environment.md`

## 1. Mục tiêu
Ngày 30/11 anh giao project cho một thành viên trong team. Người đó có quyền đọc repo GitLab, Jira, Confluence của một hệ thống thật (hệ thống đích), cộng wiki hệ thống đích đã có. Chưa chắc người đó dựng được service, tạo được tài khoản test hay có staging.

Hiện trạng:
- Đường chạy duy nhất là `eval/harness/qadept_run.py`, gắn với case eval: dựng stack bằng compose, chụp spec qua proxy, reset bằng `reset_case.py`.
- `qadept run` luôn dựng tool container và Verifier, cần `sandbox.network` và `sandbox.base_url` của một service đang chạy.
- Chỉ nhận một `repo_dir` và một `docs_dir`; hệ thống đích có nhiều repo và nhiều nguồn tài liệu (Confluence, Jira, wiki HTML).
- Không có lệnh nào cho biết môi trường của người nhận đủ để chạy tới đâu.

Mục tiêu: người nhận chạy được **analyze mode** (chỉ Analyst, không gọi service) trên repo thật bằng một file cấu hình, có preflight báo mức chạy được, và nhận một analysis report đọc được.

## 2. Thiết kế

### 2.1. Ba mức chạy
| Mức | Cần | Chạy |
| --- | --- | --- |
| A. Analyze | Docker, image agent, xác thực model, spec OpenAPI, repo hoặc docs | Analyst cho mọi area; analysis report |
| B. Full, có sandbox | Như A, cộng service chạy được trong Docker, tài khoản test, cách reset | Trọn luồng như case eval |
| C. Full, no-reset mode | Như A, cộng staging và tài khoản test | Chưa hỗ trợ (cần rào an toàn ở W3) |

Bản này làm mức A. Mức B vẫn đi qua harness như hiện nay; preflight chỉ báo những gì còn thiếu cho B.

### 2.2. Cấu hình (`qadept.json`, tập con của `qadept.yaml` ở `tech/05`)
```json
{
  "department": "<tên service>",
  "mode": "analyze",
  "workspace": "ws",
  "spec": "input/openapi.yaml",
  "areas": null,
  "area_sizing": true,
  "sources": {"repos": {"<tên>": "<thư mục>"}, "docs": {"<tên>": "<thư mục>"}},
  "sandbox": {"image": "bench-agent:3", "input_dir": "input", "kit_dir": "<repo này>/src/agent_kit",
              "model": "claude-sonnet-5-5"},
  "auth": {"mode": "env", "vars": ["ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY",
                                   "CLAUDE_CODE_OAUTH_TOKEN"]},
  "budget": {"hard_usd": 10, "analyst": {"usd": 1.0, "minutes": 15}}
}
```
- `mode`: `full` (mặc định, như cũ) hoặc `analyze`. Ở `analyze`, `sandbox.network` mặc định `bridge` (chỉ cần ra mạng tới API model), `sandbox.base_url` không bắt buộc.
- `sources.repos`, `sources.docs`: nhiều thư mục, mỗi thư mục mount chỉ đọc ở `/work/repo/<tên>` và `/work/docs/<tên>`. Giữ `sandbox.repo_dir`, `sandbox.docs_dir` cho case cũ.
- `input_dir` chứa spec và `service.md` (mô tả service, vai trò, tài khoản nếu có). Không có `service.md` thì preflight cảnh báo.

### 2.3. Analyze mode trong Dispatcher
- `DispatchConfig.analyze_only`: không tạo task Tester và Reviewer; chỉ tạo task Analyst cho area có unit `ready`.
- Campaign kết thúc (`done`) khi không còn session chạy và không còn task Analyst mở. Skeleton unit và rule unit giữ `ready`, để campaign `full` sau đó (mức B) dùng lại cùng ledger.
- Không dựng tool container, không có Verifier.

### 2.4. Nhiều gốc nguồn cho kiểm nguyên văn
`analyst_roots` nhận giá trị là thư mục hoặc dict `{tên: thư mục}`. Với dict, đoạn đầu của path là tên: `repo/<tên>/src/x.py:10`. Kiểm nguyên văn như F13.

### 2.5. `qadept prepare-docs SRC DEST`
Tài liệu xuất từ Confluence và wiki thường là HTML: tốn token khi Analyst đọc, và câu trích lẫn thẻ HTML không qua được kiểm nguyên văn. Lệnh chuyển `.html`, `.htm` sang văn bản (`.md` cùng tên, giữ cấu trúc thư mục, bỏ `script`, `style`, `nav`), chép nguyên `.md`, `.txt`, `.json`, `.yaml`, `.yml`, `.csv`, bỏ file nhị phân. In số file theo loại. 0 token, chỉ dùng thư viện chuẩn.

### 2.6. `qadept preflight --config`
In từng mục, `ok`, `warn` hoặc `fail`, rồi mức chạy được:
- Docker chạy được; image agent có sẵn.
- Xác thực: có ít nhất một bộ biến (relay: `ANTHROPIC_BASE_URL` và `ANTHROPIC_AUTH_TOKEN`; hoặc `ANTHROPIC_API_KEY`; hoặc `CLAUDE_CODE_OAUTH_TOKEN`). Không gọi model (0 token).
- Spec đọc được, số operation, số area (theo `area_sizing`), ước chi phí Analyst (số area nhân 0,3 USD, theo F13).
- Mỗi nguồn trong `sources` tồn tại, số file, dung lượng; tài liệu còn HTML thì gợi ý `prepare-docs`.
- Mức B: có `sandbox.base_url` và gọi được không; có tài khoản trong `input/accounts.json` không; có `environment.reset_cmd` không.
Mã thoát 0 khi mức A chạy được.

### 2.7. Analysis report
`reports/<campaign>-analysis.md`, dựng từ ledger: tóm tắt (area, area đã map, rule unit, expectation, chi phí); mỗi area một mục gồm đường dẫn area map, bảng rule unit (aspect, subject, risk, giả thuyết, expectation kèm nguồn), số expectation và unit bị bỏ khi ingest. Rule unit xếp theo risk.

### 2.8. Tài liệu bàn giao
`docs/RUNBOOK.md`: cài đặt (Python, Docker, build image), xác thực, chuẩn bị nguồn (clone repo, xuất Confluence và Jira, `prepare-docs`), cấu hình, preflight, chạy, đọc report, chi phí, cảnh báo dữ liệu đi qua relay, cách lên mức B. Kèm mẫu `examples/analyze.qadept.json`.

### 2.9. Lệch kiến trúc
- `tech/05` dự kiến `qadept.yaml` và `qadept init`; bản này vẫn dùng JSON, không có `init`. Đủ cho bàn giao; làm đủ ở F26.
- Chưa giải vấn đề chia area theo quan hệ trên spec lớn (F29): analysis report có thể tách resource liên quan sang hai area.

## 3. Tiêu chí xong
1. L0: `mode: analyze` chỉ sinh task Analyst; campaign `done` khi mọi area đã map; không dựng tool container.
2. L0: kiểm nguyên văn với nhiều gốc (`repo/<tên>/...`); path thoát khỏi gốc bị bỏ.
3. L0: `prepare-docs` chuyển HTML sang văn bản, bỏ script, giữ thư mục.
4. L0: preflight báo `fail` khi thiếu xác thực, `ok` khi đủ; ra số area và ước chi phí.
5. L1: analyze mode với analyst giả trong container thật, nhiều nguồn mount, ra analysis report.
6. L2 (khoảng 1 USD, anh đã cho phép 29/11): analyze mode trên Superset với cấu hình kiểu target ngoài (không dùng harness eval), 3 area; report đọc được, expectation qua kiểm nguyên văn.
7. Test cũ vẫn đạt; không có tên riêng của case trong code và prompt.

## 4. Thay đổi code
- `src/qadept/cli.py`: `mode` (`full`, `analyze`), `sources.repos` và `sources.docs` (`source_mounts`, `analyst_roots`); analyze mode không dựng tool container và Verifier, ghi analysis report; lệnh `preflight` và `prepare-docs`.
- `src/qadept/dispatch/dispatcher.py`: `DispatchConfig.analyze_only`; không tạo task Tester và Reviewer; campaign `done` khi hết task Analyst.
- `src/qadept/roles/analyst.py`: `_verbatim` nhận gốc dạng `{tên: thư mục}` (`repo/<tên>/...`).
- `src/qadept/sessions/runner.py`: `SandboxConfig.extra_mounts` (mount chỉ đọc).
- `src/qadept/sessions/fake_analyst.py`: thêm một expectation từ `/work/docs/<tên>` để L1 kiểm được nhiều gốc.
- `src/qadept/report/analysis.py` (mới): analysis report, `rank_areas`.
- `src/qadept/sources.py` (mới): `prepare_docs` (HTML thành văn bản; trang có sẵn bản `.md` cùng tên thì dùng bản `.md`), `stats`.
- `src/qadept/preflight.py` (mới): `check`.
- `targets/example/` (mới): spec ba service hệ thống đích lấy từ wiki (11/11/2026), wiki đã qua `prepare-docs`, `service.md` và `qadept.analyze.json` mẫu cho từng service.
- `src/qadept/dispatch/queue.py`, `src/qadept/roles/analyst.py`, `src/qadept/dispatch/dispatcher.py`: `DispatchConfig.areas`; task Tester, task Analyst và điều kiện kết thúc chỉ tính các area của campaign (`areas` trong cấu hình).
- `eval/harness/run_target.py` (mới): gọi `qadept` với xác thực qua relay của anh, cho cấu hình target bất kỳ (người nhận không cần).
- `docs/RUNBOOK.md` (mới), `targets/example/README.md`, `targets/example/`.
- `tests/test_f30_analyze.py` (mới): 8 test.

## 5. Kiểm thử
- **29/11, L0** (`pytest`, 0 token): 84/84 đạt, 7 test mới.
  - `test_analyze_mode_chi_analyst_va_ket_thuc`: chỉ một session `analyst`, không có task khác, campaign `done`, unit giữ `ready`, report có xếp hạng area và nguồn `docs/wiki/...`. `test_analyze_mode_analyst_loi_het_luot`: Analyst không ghi output, hết 2 lượt thì campaign vẫn `done`, report ghi area chưa map. **Tiêu chí 1 đạt.**
  - `test_kiem_nguyen_van_nhieu_goc`: giữ 3 (wiki, repo, path đi vòng vẫn trong gốc), bỏ 3 (tên nguồn lạ, thoát khỏi gốc, thiếu tên nguồn). **Tiêu chí 2 đạt.**
  - `test_prepare_docs`: bỏ `script`, `style`, `nav`, giữ heading và bảng; trang có bản `.md` gốc thì giữ bản đó; bỏ `.git`; từ chối đích nằm trong nguồn. **Tiêu chí 3 đạt.**
  - `test_preflight_xac_thuc_va_spec`: thiếu biến thì `fail auth`, có relay thì `ok`; số operation, area, ước chi phí; cảnh báo HTML và thiếu `service.md`. **Tiêu chí 4 đạt.**
- **29/11, lỗi tìm thấy khi chạy `prepare-docs` trên wiki hệ thống đích:** wiki có cả `x.html` và `x.md` cho 29 trang, hai file ghi cùng một đích. Đã sửa (ưu tiên bản `.md`), thêm vào test.
- **29/11, preflight trên ba service hệ thống đích** (0 token): core 261 operation, 23 area, ước 6,9 USD; admin 245 operation, 23 area, ước 6,9 USD; access 41 operation, 8 area, ước 2,4 USD. Mức B báo đủ ba mục còn thiếu. `auth` báo `fail` vì shell chạy kiểm không đặt biến relay (đúng).
- **29/11, lỗi tìm thấy khi viết RUNBOOK:** campaign full chạy sau analyze trên cùng ledger sẽ giao task cho unit `ready` của mọi area (cả area không chọn), vì `queue.make_tasks` lấy mọi unit `ready`. Đã thêm `DispatchConfig.areas`; `test_campaign_full_sau_analyze_chi_lam_area_da_chon`: campaign c2 chỉ chọn `tags`, unit của `items` giữ `ready`, campaign `done`. 95/95 đạt.
- **29/11, L2** (`python3 eval/harness/run_target.py run --config eval/results/f30-l2-superset/qadept.json --new ...`, relay, Analyst Sonnet 5.5, 0,69 USD, khoảng 9 phút; `eval/results/f30-l2-superset/`): analyze mode trên Superset với cấu hình kiểu target ngoài (không qua harness eval, không dựng stack), repo mount bằng `sources.repos` ở `/work/repo/superset`, 3 area (`row-level-security`, `css-templates`, `annotation-layers`).
  - 3/3 area đã map; 35 rule unit (high 16, medium 18, low 1); 33 expectation qua kiểm nguyên văn, **0 bị bỏ**; 1 unit bỏ vì trùng. Nguồn expectation: spec 19, `input/docs/security/security.md` 7, code của repo qua gốc nhiều nguồn (`repo/superset/...`) 3, `service.md` 2, docs khác 2.
  - Report đọc được: xếp hạng area, giả thuyết cụ thể có `path:dòng` (ví dụ handler xóa annotation bỏ qua `{pk}` của layer, kiểm ngày chỉ chạy khi cả hai trường có trong payload). Chưa có test nào xác nhận các giả thuyết này; Superset là case giữ lại, lượt này chỉ kiểm cơ chế chạy trên target lạ, không dùng để chỉnh prompt.
  - **Tiêu chí 6 đạt.**
- **29/11, L1** (`eval/results/f30-l1/`, 0 token, 41 giây): analyze mode trên `service-a` (8 area), analyst giả trong container thật, mount `/work/docs/wiki` và `/work/repo/kit`. 8 session, 8 area đã map, 16 rule unit, 2 expectation (một từ `input/service.md`, một từ `docs/wiki/...`) qua kiểm nguyên văn trên host; campaign `done`; không còn container `qa-` nào. **Tiêu chí 5 đạt.**

## 6. Đánh giá theo phần
- **Analyze mode:** chạy trọn trên target lạ (Superset) với cấu hình kiểu bàn giao, chi phí 0,23 USD mỗi area, khớp ước tính của preflight (0,3). Chưa chạy trên hệ thống đích vì chưa có repo thật (mới có spec và wiki).
- **Nhiều nguồn:** kiểm nguyên văn với gốc `repo/<tên>` và `docs/<tên>` đạt ở L0, L1, L2.
- **`prepare-docs`:** đạt trên wiki hệ thống đích sau khi sửa lỗi trùng tên `.html` và `.md`. Chưa thử trên bản xuất Confluence thật (cấu trúc HTML của Confluence có thể khác).
- **Preflight:** mức A và C kiểm được; mức B chỉ liệt kê cấu hình còn thiếu, chưa gọi thử service.
- **Phạm vi area của campaign:** sửa sau khi phát hiện lúc viết RUNBOOK; có test L0, chưa có lượt L1 trọn hai campaign trên cùng ledger.

## 7. Còn mở
- Mức C (staging, no-reset mode) cần rào an toàn: chặn system operation, chỉ xóa object do mình tạo, rate limit (W3).
- Script xuất Jira và Confluence qua API: chưa làm vì không có quyền để kiểm.
