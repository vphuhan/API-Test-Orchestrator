# Mealie multi-eval build

Thư mục kín của case eval `mealie-multi-eval`. Phía chỉnh agent không đọc thư mục này, `cases/mealie-multi-eval/oracle/`
và handoff kín của Codex.

## 1. Hạ tầng (Claude, phiên dựng case 21/11/2026, không có ngữ cảnh tune)

### Vì sao chọn Mealie v3.0.0

| Tiêu chí | Mealie |
|---|---|
| Không trùng AWX, NetBox, tập heldout (Mastodon, NocoDB, Restcountries), case eval lẻ (Dolibarr, Flowable, enviroCar) | đạt, chưa có case Mealie nào |
| REST API kèm OpenAPI | FastAPI sinh `/openapi.json` lúc chạy: 168 path, 247 operation |
| Tài liệu sản phẩm Markdown trong repo | `docs/docs/` (mkdocs), 29 file `.md` dùng được |
| Image Docker chính thức chạy trên Mac arm64 | `ghcr.io/mealie-recipes/mealie:v3.0.0`, có bản arm64, 711 MB |
| Ngôn ngữ thông dịch, vá bằng overlay | Python 3.12, mã nằm ở `/opt/mealie/lib/python3.12/site-packages/mealie/` |
| Nhiều commit sửa lỗi API sau version cố định | 76 commit sửa lỗi từ v3.0.0 tới v3.20.0, 49 áp sạch chiều thuận, 39 áp sạch + nhỏ + chạm tầng API |
| Framework khác Django/DRF | FastAPI + SQLAlchemy + Pydantic v2: kiểm khả năng chuyển giao sang framework khác hai tập tune |
| Phân quyền | có admin, nhóm (group), hộ (household) trong nhóm, cờ quyền người dùng (invite, manage, manage household, organize) |

Phương án đã cân nhắc và loại: InvenTree, Paperless-ngx (Django/DRF, trùng framework tập tune); Kimai, Firefly III,
Wallabag (PHP nhưng tài liệu ở repo khác hoặc spec ở repo khác); Directus, PeerTube, Immich (TypeScript biên dịch, overlay
phải sửa JS đã build); Redmine, Ghost (không có OpenAPI); Gitea, Vikunja, Listmonk (Go, phải build lại).

Chọn v3.0.0 (11/07/2025) làm nền vì là mốc major, có đủ khoảng phát hành sau đó cho lỗi được sửa, và đa số commit sửa
lỗi backend tới v3.20.0 vẫn áp sạch.

### Case `cases/mealie-multi-eval/`

- `case.yaml`: split eval, proxy cổng 18027, upstream `http://sut:9000`, health `GET /api/users/self` bằng token admin.
- `env/compose.yml`: `postgres:15` + image chính thức Mealie v3.0.0, mạng `svc` internal. Khóa ký JWT cố định ở
  `env/secret` (mount chỉ đọc vào `/app/data/.secret`) để API token trong fixture còn hiệu lực.
- `env/fixture_build.py`: dữ liệu nền theo mô hình dữ liệu Mealie (không theo lỗi): nhóm Home (hộ Family, North, South),
  nhóm Neighbors (hộ riêng, người dùng nina, dữ liệu riêng), 8 công thức (nguyên liệu gắn food/unit, bước, category, tag,
  tool, dinh dưỡng, ghi chú, công thức riêng tư, công thức khóa sửa), đánh giá, yêu thích, bình luận, timeline, link chia sẻ,
  label, 16 food, 8 unit, 5 category, 5 tag, 4 tool, 5 cookbook có bộ lọc, 4 danh sách mua sắm có item (có item gắn công
  thức), meal plan, meal plan rule, webhook (tắt), event notifier, recipe action, tùy chọn hộ (South là hộ riêng tư),
  lời mời. Khối `# --- tiền đề lỗi (Codex) ---` để Codex bổ sung.
- Dựng lại fixture: `tools/build_mealie_multi_fixture.sh mealie-multi-eval` (khoảng 1,5 phút). Script chạy fixture trong
  container trên DB trống, dump vào `env/fixture.sql.gz`, rồi **thay token cũ bằng token mới** trong `case.yaml` và
  `agent_input/service.md` (token là JWT gắn id người dùng, đổi mỗi lần dựng). Token hiện hành ghi ở `env/tokens.json`.
- `env/init.sh`: nạp fixture vào DB `mealie_fixture` (template). `env/reset.sh`: xóa file tải lên trong `/app/data`
  (giữ khóa ký), tạo lại DB `mealie` từ template, khởi động lại app. Hai script nhận `BENCH_COMPOSE` để dùng cho build vá.
- Tài khoản (nằm sẵn trong fixture, không cần `accounts_setup`): `admin` (administrator, hộ Family), `alice` và `bob`
  (household manager, hộ North và South, cùng nhóm Home: cặp ngang hàng khác chủ sở hữu), `limited` (basic member, hộ
  North, không cờ quyền nào). Mealie không có vai trò chỉ xem thật sự; `limited` là vai trò thấp nhất.
- `agent_input/openapi.json`: sinh từ runtime v3.0.0 (`/openapi.json`). `agent_input/docs/`: 29 file `.md` từ
  `docs/docs` tag v3.0.0 (giữ `documentation/`, `index.md`, `api/`; bỏ `contributors/`, `news/`, `overrides/`, `assets/`).
  `agent_input/service.md`: trung tính, mô tả tài khoản và loại dữ liệu mẫu.

### Kiểm hạ tầng

- `python3 harness/bench.py up mealie-multi-eval`: healthy qua proxy sau khoảng 35 giây (compose up, init, reset).
- 4 token đều trả 200 ở `/api/users/self`, đúng hộ và cờ quyền; request không token trả 401.
- Reset: tạo tag tạm, `bench.py reset`, tag tạm mất, 5 tag fixture còn nguyên (reset khoảng 15 giây).
- `bench.py down mealie-multi-eval`: gỡ sạch container, volume, mạng.
- RAM đo 21/11 (sau up 20 giây): Mealie 269 MB, Postgres 62 MB, proxy 15 MB, tổng khoảng 350 MB. `up` 32 giây, `reset` 16 giây.

### Ứng viên lỗi upstream

- `candidates-upstream.tsv`: 76 commit sửa lỗi từ v3.0.0 tới v3.10.0, v3.15.0, v3.20.0, lọc theo tiêu đề và file phía
  server (`mealie/`, bỏ test, alembic, migration, frontend, lang). Cột: sha, áp sạch chiều thuận lên v3.0.0 (1/0), chạm
  tầng API (routes, schema, services, repos, core/security), số dòng diff, tiêu đề, file. 49 áp sạch, 39 áp sạch + nhỏ
  (≤ 40 dòng) + chạm API. Đây là cận trên thô (lẫn sửa parser, import, cấu hình). Bộ lọc theo tiêu đề có thể sót commit
  sửa lỗi đặt tên khác (ví dụ "Security Patches"); người chọn lỗi được tự duyệt thêm `git log`.
- `tools/mine.py`: script sinh file trên (cấu hình `mealie`). Clone dùng khi dựng:
  `git clone --filter=blob:none https://github.com/mealie-recipes/mealie.git`.

### Ghi chú lúc viết fixture (để người chọn lỗi tự xét)

`PATCH /api/recipes/{slug}` với `recipeIngredient` mà phần tử thiếu `referenceId` trả 500 (Pydantic `ValidationError`
ở model Recipe, `reference_id` nhận None). Claude không điều tra đây là lỗi hay cách gọi sai; fixture tự sinh `referenceId`.

## 2. Chọn lỗi, oracle, kiểm hai chiều (Codex)

### Phạm vi và cách chọn

Đọc patch upstream trong `candidates-upstream.tsv`, kiểm tra diff mã nguồn với tag nền, rồi chỉ giữ thay đổi có hành vi
đúng/sai chứng minh được qua request và response REST trên Mealie 3.0.0. Mỗi mục có mẫu kích hoạt riêng, không lấy lỗi
UI, hiệu năng, tích hợp cần internet hoặc máy chủ ngoài, hay tính năng mới. Các lỗi được chia theo cơ chế sửa để tránh
đếm nhiều lần cùng một hành vi. Toàn bộ 10 bản sửa trong `fix-patches/` áp sạch lên mã nguồn nền; patch lưu phần mã
nguồn áp dụng, không gồm thay đổi test upstream.

Đặt `ALLOW_PASSWORD_LOGIN=false` ở compose chạy benchmark để kiểm tra nhánh chính sách mời. Script dựng fixture đặt biến
môi trường thành `true` trong lúc tạo tài khoản/token, sau đó stack benchmark dùng giá trị `false`. Bỏ lời gọi tạo lời mời
khỏi fixture builder vì dữ liệu này không cần làm tiền đề và sẽ bị từ chối theo cấu hình runtime. Không sửa OpenAPI hay
tài liệu agent.

| ID nội bộ | Patch upstream | Tier | Family | Tài khoản/kích hoạt |
|---|---|---|---|---|
| `ml-pagination-count` | `7b325082` | yếu | pagination | admin, lọc danh sách công thức qua quan hệ rồi lấy tất cả |
| `ml-brute-parser-empty` | `ff429645` | rõ | ingredient-parser | admin, parser brute với chuỗi chỉ có lượng |
| `ml-purpose-parser` | `3d177566` | yếu | ingredient-parser | admin, parse nguyên liệu có phần mục đích |
| `ml-admin-delete` | `5f522b53` | rõ | authorization | admin xóa công thức vừa tạo trong hộ khác cùng nhóm |
| `ml-cross-household-shopping` | `6cbc308d` | khó | household-scope | alice thêm công thức của hộ khác cùng nhóm vào danh sách mua sắm |
| `ml-tag-patch` | `26924ab0` | rõ | recipe-update | admin cập nhật công thức với tag mới |
| `ml-reference-id` | `3ae45553` | rõ | recipe-update | admin cập nhật nguyên liệu không có reference ID |
| `ml-empty-slug` | `107dfc34` | rõ | recipe-create | admin tạo công thức bằng tên chỉ có dấu câu |
| `ml-action-scheme` | `3e306638` | rõ | input-validation | admin gửi URL scheme có thể chạy script trong action |
| `ml-invite-gate` | `c7be4a45` | rõ | invite-policy | alice có quyền mời, gọi tạo lời mời khi đăng nhập mật khẩu bị tắt |

Tổng: 10 lỗi, tier rõ 7, yếu 2, khó 1, thuộc 8 họ. Mỗi `DESCRIPTION` nêu hành vi đúng/sai cho judge, không dùng
SHA. Oracle chỉ chạm các request có điều kiện cụ thể; phần lọc đếm dùng `total` so với số phần tử trả về, parser đọc
trường kết quả, và lỗi phụ thuộc trạng thái theo dõi cùng chuỗi request.

### Kiểm hai chiều

`check/run_probes.py` gửi cùng tập request qua proxy, tự lấy ID/slug từ fixture thay vì ghim UUID, và lưu bản trao đổi
để xem nhanh trong `exchanges-bug.json` / `exchanges-fixed.json`. Traffic proxy đầy đủ, định dạng harness, nằm ở
`check/traffic-proxy-bug.jsonl` và `check/traffic-proxy-fixed.jsonl`.

| Build | Lỗi được kích hoạt |
|---|---:|
| Nền chưa vá | 10/10 |
| Overlay đã áp 10 patch | 0/10 |

`tests/test_oracles.py::test_mealie_multi_eval_oracles_on_proxy_traffic` đọc lại hai file traffic và khóa kết quả này;
đã chạy riêng, 1 test passed. `env/compose.fixed.yml` mount overlay vào thư mục package và `env/init.sh`/`env/reset.sh`
đều nhận `BENCH_COMPOSE` để chạy trên compose tương ứng. Sau kiểm tra đã dừng stack Mealie; không chạm các stack
NetBox/AWX.

### Hiệu chỉnh sau khi kiểm chất lượng (Claude, phiên dựng case, 21/11)

- `env/overlay-fixed/` trước đó chép cả package `mealie/` từ mã nguồn tag (591 file, 24 MB) và mount đè cả thư mục, làm
  mất thư mục `frontend/` có trong image. Đã thu lại còn đúng 13 file mà `fix-patches/` đổi; `compose.fixed.yml` mount
  từng file. Đã kiểm: mỗi file overlay bằng đúng file trong image v3.0.0 áp 10 patch.
- `agent_input/service.md` vẫn ghi đăng nhập bằng mật khẩu được, trong khi compose chạy `ALLOW_PASSWORD_LOGIN=false`. Đã
  sửa thành câu mô tả cấu hình (tên biến có trong docs cấu hình backend), không nói gì thêm về hành vi.
- `check/verify_two_way.py`: chạy lại kiểm hai chiều qua harness (tạm đổi `compose:` trong case.yaml, luôn trả lại).
  Kết quả sau hiệu chỉnh: build lỗi 10/10, build vá 0/10; test `test_mealie_multi_eval_oracles_on_proxy_traffic` passed.

### Hiệu chỉnh oracle sau review khả thi (Claude, 21/11)

Review khả thi giữ nguyên oracle, nhưng 6/10 điều kiện chấm khớp đúng giá trị probe (tên tag cố định, chuỗi parser cố
định, cụm "for dusting", tên "!!!", chỉ scheme `javascript:`, nhận diện admin chỉ qua `/api/users/self`). Agent gửi giá trị
hợp lệ khác sẽ không được tính. Đã viết lại theo cơ chế trong patch:

| Lỗi | Điều kiện mới |
|---|---|
| `ml-pagination-count` | GET bất kỳ có tham số lọc (`queryFilter`, `tags`, `categories`, `tools`, `foods`, `households`); kích hoạt khi chỉ có 1 trang và `total` khác số item |
| `ml-brute-parser-empty` | mọi request parser (hai endpoint, mọi parser); kích hoạt khi unit/food là object có name rỗng |
| `ml-purpose-parser` | parser NLP (mặc định), input có cụm "for <từ>"; kích hoạt khi từ đó không còn trong note/food |
| `ml-admin-delete` | admin nhận theo token trong `env/tokens.json` hoặc user `admin: true` trong mọi response GET |
| `ml-tag-patch` | PATCH/PUT công thức có tag, category hoặc tool chưa có id; kích hoạt khi 5xx |
| `ml-reference-id` | thêm `recipe_ingredient`; kích hoạt cả khi 422 trỏ đúng trường reference id (gửi null) |
| `ml-empty-slug` | tên không có ký tự chữ/số nào; kích hoạt khi 2xx và slug trả về rỗng hoặc chỉ là số |
| `ml-action-scheme` | POST/PUT, scheme `javascript:`, `data:`, `vbscript:` (bỏ khoảng trắng, không phân biệt hoa thường) |

`check/run_variants.py` gửi các biến thể này sau probe gốc; `verify_two_way.py` chạy cả hai. Kết quả: build lỗi 10/10,
build vá 0/10; 9 lỗi có từ 2 request kích hoạt trở lên. Test `test_mealie_multi_eval_oracles_on_proxy_traffic` khóa điều này.

Ghi chú: `ml-invite-gate` dựa vào cấu hình `ALLOW_PASSWORD_LOGIN=false` (biến được bật cho case này để lỗi quan sát được)
và kỳ vọng chỉ suy ra được từ cấu hình; review giữ tier rõ. Theo harness, recall core chỉ tính tier rõ và yếu, nên core là
9/10 (lỗi tier khó nằm ngoài core), không phải 10.

### Mở rộng oracle theo bàn giao mealie-us (Claude, 24/11)

- `ml-cross-household-shopping`: oracle nhận thêm endpoint bulk `POST /api/households/shopping/lists/{id}/recipe` (commit
  `f454fbf3`). `run_variants.py` thêm probe: alice gửi mảng một phần tử `recipeId` của công thức hộ khác, không kèm
  `recipeIngredients`. Build lỗi trả 500 (kích hoạt), build vá trả 200.
- `ml-pagination-count`: thêm `cookbook` vào `_FILTER_PARAMS`. `run_variants.py` gọi `GET /api/recipes?cookbook=<slug>&perPage=-1`
  cho cả 4 cookbook admin thấy. Build lỗi: cookbook `vegetarian` trả `total` 9 với 4 item (kích hoạt), 3 cookbook còn lại
  khớp; build vá: cả 4 khớp.
- `verify_two_way.py` in thêm số request kích hoạt theo từng oracle.

Kết quả `verify_two_way.py` (chạy khi không có lượt đo, `case.yaml` đã trả về nguyên bản, instance chính đã dựng lại và reset):

| Oracle | Build lỗi, số request kích hoạt (trước → sau) | Build vá |
|---|---:|---:|
| `ml-pagination-count` | 3 → 4 | 0 |
| `ml-cross-household-shopping` | 2 → 3 | 0 |
| 8 oracle còn lại | không đổi (3, 3, 2, 2, 2, 4, 4, 2) | 0 |
| Tổng | 10/10 kích hoạt | 0/10 |

Test `test_mealie_multi_eval_oracles_on_proxy_traffic` khóa thêm: có request bulk và request cookbook tự kích hoạt; passed.

## 3. Thêm 22 lỗi (Claude, 26/11)

Người dùng duyệt: 21 ứng viên nhóm A và bản backport d02023e1; bỏ nhóm B và 449e3baa. Chi tiết nguồn gốc, mức tài liệu, cách tái hiện: `candidates-new.md`.

- `fix-patches/`: 32 patch. 22 patch mới tạo bằng cách áp nối tiếp lên bản 10 patch theo đúng thứ tự các hàng `NEW` trong oracle (shopping-scale, duplicate-name, label-missing, bulk-item-scope, instruction-refs, delete-rated-user, delete-planner-user, orphan-recipe, zip-visibility, ... import-duration; orphan-recipe áp ngay sau delete-planner-user). Một số patch phụ thuộc ngữ cảnh patch trước, đừng áp riêng lẻ.
- `env/overlay-fixed/`: 27 file; `compose.fixed.yml` mount từng file.
- `oracle/oracle.py`: 32 lỗi. Lỗi mới có khóa `doc` (rõ, mơ hồ, không nguồn); mọi lỗi có khóa `origin`. Tier mới: rõ 9, yếu 4, khó 9 theo mức công phu để kích hoạt (Claude tự gán, chưa review).
- `check/run_probes_v2.py`: probe lỗi mới. `verify_two_way.py` chạy thêm script này; `MEALIE_VERIFY_PORT=18037` dựng stack riêng khi stack của case đang chạy.
- Kiểm hai chiều 26/11 (`MEALIE_VERIFY_PORT=18037`): lần đầu build vá có 1 kích hoạt sai ở `ml-bulk-item-scope` (xóa đơn trả 200 dù không xóa), đã sửa điều kiện oracle. Chạy lại toàn bộ: build lỗi 32/32 kích hoạt, build vá 0/32. Số request kích hoạt của 10 oracle cũ không đổi. `tests/test_oracles.py` và `test_oracle_layers.py`: 17 passed.
- `verify_two_way.py` đánh số lại id request trong traffic vì proxy đếm lại từ 1 mỗi lần một script bật ghi log.
- Một số lỗi mới chỉ có 1 request kích hoạt trong probe (delete-rated-user, delete-planner-user, import-empty-list, import-section, import-textnode).

### Việc còn treo

1. Đáp án theo ticket `build/mealie-us/oracle/` và `judge-notes.md` CHƯA cập nhật cho 22 lỗi mới: các requirement liên quan đang ghi `dat` hoặc `can_hoi_ba` sẽ sai trên build lỗi. Không chấm Scoped bằng đáp án cũ trên build này.
2. Case tắt đăng nhập mật khẩu: ba lỗi xóa người dùng chỉ kích hoạt được khi agent xóa tài khoản test có sẵn (probe xóa alice, limited, bob), việc này làm token của tài khoản đó hết dùng trong lượt đo. Cần quyết giữ, đổi fixture, hay loại khỏi recall.
3. `ml-download-path`: bản vá đổi đường dẫn endpoint, `agent_input/openapi.json` (dùng chung hai case) mô tả bản gốc.
4. Bản vá `ml-image-cross-household`: upload asset vào công thức đang khóa trả 500; bản vá `ml-orphan-recipe`: tag theo slug và GET công thức mồ côi vẫn 500. Agent báo các hành vi này không phải lỗi cài.
5. Tỉ lệ mutation/coverage và các lượt đo cũ dùng bộ 10 lỗi, không so trực tiếp với bộ 32.

## 4. eval-v1: nhãn, đáp án, nhóm chính (26/11, phiên mù, đã duyệt)

- Nhãn 32 lỗi: `eval-v1-labels.md` (sinh bằng `tools/label_eval_v1.py`, script kiểm khớp đáp án và traffic hai chiều). Nhóm chính 11 lỗi: `core-eval-v1.txt` cho `harness/run_report.py --core`.
- `fix-patches/ml-bulk-item-scope.diff` thêm kiểm household ở controller mục mua sắm: sửa, xóa mục của household khác trả 404, không đổi dữ liệu (upstream chỉ bỏ qua và trả thành công). `env/overlay-fixed/` thành 28 file, `compose.fixed.yml` mount thêm `controller_shopping_lists.py`.
- Wiki dự án `us/wiki` đã bỏ ở hai case; `service.md` không đổi.
- Kiểm hai chiều chạy thật 26/11 (`MEALIE_VERIFY_PORT=18037`): bản lỗi 32/32, bản vá 0/32.
- Mục "Việc còn treo" 1 đến 4 ở trên đã chốt (mục 4 của `eval-v1-labels.md`). Stack case đang chạy từ trước cần dựng lại mới mang bản vá và tài liệu mới.
- `oracle/oracle.py` giữ nguyên: khóa `tier`, `doc` là nhãn cũ, không theo nhóm eval-v1.

