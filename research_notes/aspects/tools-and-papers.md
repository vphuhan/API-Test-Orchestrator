# Công cụ và bài báo về kiểm thử authorization và stateful API

Ngày truy cập: 2026-11-30. Mã nguồn [Tx], [Sx] tra ở `sources.md`. Mỗi mục trả lời ba câu: công cụ làm gì, oracle quyết định lỗi thế nào, không bắt được gì. Phần "không bắt được" ghi rõ chỗ nào là nguồn nói, chỗ nào là suy luận của ghi chú này (đánh dấu "Suy luận").

## 1. Bảng tóm tắt

| Công cụ hoặc bài | Loại | Aspect chính | Oracle | Điểm mù chính |
| --- | --- | --- | --- | --- |
| RESTler checkers [T1, T2] | Stateful fuzzer, black-box, cần OpenAPI | K4, K5, K6 | Mã status: sau DELETE hoặc tạo thất bại mà request sau vẫn 2xx; đổi parent hoặc token vẫn thành công; 5xx | Chỉ nhìn status, không so nội dung, không biết rule nghiệp vụ |
| Schemathesis [T3, T4, T5] | Property-based, stateful qua links | K4, K5, một phần K3 | `use_after_free` (không phải 404 sau DELETE), `ensure_resource_availability`, `ignored_auth`, `object_level_authorization` (peer nhận body tương đương) | Chỉ GET cho OLA; không kiểm role, ghi chéo, rule nghiệp vụ |
| Autorize [T6] | Burp extension, replay thụ động | K3, K4 | So response của request gốc (quyền cao) với bản thay header (quyền thấp, không xác thực); detector cấu hình | Chỉ thấy traffic đã duyệt; dễ dương tính giả với response giống nhau công khai |
| AuthMatrix [T7] | Burp extension, ma trận role x request | K3, K4 | Regex thành công hoặc thất bại theo từng request, so với role được phép | Tester phải tự khai ma trận và regex |
| ZAP Access Control Testing [T8] | Add-on ZAP | K3 | So kết quả truy cập từng URL theo từng user với access rule Allowed, Denied, Unknown | Phụ thuộc site tree và rule do người khai |
| BOLABuster [T9] | LLM + đồ thị phụ thuộc endpoint | K4, một phần K3 | User 2 làm hành động mà user 1 phải chặn; thành công là dấu hiệu, người xác nhận | Chỉ dựa spec OpenAPI 3; cần người xác nhận |
| BolaRay [T10] | White-box, SQL + static analysis | K4, K5, K6 | Thiếu kiểm theo bốn mô hình: ownership, membership, hierarchical, status | Cần source; FP 21,86% |
| BOLAZ [T11] | White-box, taint ID | K4, K6 | Phân producer, consumer của ID, xác định biên authorization | Cần source |
| AuthProbe [T12] | Black-box, OpenAPI, nhiều identity | K4 | So response chéo với ground-truth do owner lấy | Đánh giá trên API tổng hợp |
| EvoMaster security oracles [T13] | Fuzzer search-based | K3, K4 | Bộ oracle access policy chạy sau phiên fuzz (chi tiết chưa xác minh) | Chưa đọc toàn văn |
| RESTest [T15], AGORA [T16], Metamorphic [T17] | Sinh test và oracle | K5, K7 | Ràng buộc liên tham số; invariant suy từ response; quan hệ metamorphic | Không nhắm phân quyền |
| LogiAgent [T18] | LLM multi-agent | K7, K5 | "Logical oracle" so response với logic nghiệp vụ | Độ chính xác báo cáo 66,19% |

## 2. RESTler (Microsoft)

**Làm gì.** Fuzzer stateful: suy phụ thuộc producer và consumer giữa request từ OpenAPI, sinh chuỗi request. Checker chạy sau các chuỗi nhất định [T1]. Bài ICST 2020 giới thiệu bốn security rule và active checker cho từng rule; tìm được lỗi mới trên dịch vụ Azure và Office 365 [T2].

**Oracle theo checker** [T1, T2]:

| Checker | Rule | Oracle |
| --- | --- | --- |
| UseAfterFreeChecker | Use-after-free: tài nguyên đã xoá không còn truy cập được | Sau DELETE thành công, gửi request dùng ID cũ; nếu trả 20x thì báo bug [T1]. Bài báo assert "HTTP status code is 4xx" [T2, Fig. 1] |
| LeakageRuleChecker | Resource-leak: tạo thất bại không được để lại dấu vết | Sau request tạo trả 4xx, truy cập tài nguyên đó; bài báo nêu dấu hiệu: vẫn xuất hiện trong list, không xoá được, hoặc tạo lại bị 409 [T2] |
| ResourceHierarchyChecker | Resource-hierarchy: child không truy cập được qua parent khác | Thay parent của chuỗi có ít nhất hai tài nguyên tiêu thụ, truy cập child [T1, T2] |
| NameSpaceRuleChecker (tắt mặc định) | User-namespace: tài nguyên của user này không truy cập được bằng token user khác | Phát lại request bằng credential "attacker"; có thể chỉ định `trigger_objects` như tenantID, userID [T1, T2] |
| InvalidDynamicObjectChecker | Không có rule bảo mật riêng | Thay ID hợp lệ bằng giá trị biến dạng, tìm 5xx [T1] |
| PayloadBodyChecker, ExamplesChecker | Không có rule bảo mật riêng | Fuzz body; ghi 5xx [T1] |

**Không bắt được.**
- Bài báo nói fuzzer "only observes the HTTP status codes" của response [T2, mục IV]. Do đó không so được nội dung: một response 200 với body rỗng hoặc đã che trường vẫn bị tính như thành công, và một response 403 nhưng thao tác đã ghi vẫn bị tính như an toàn. (Suy luận từ T2.)
- Không biết role, không có khái niệm BFLA. Không biết rule nghiệp vụ (K7), idempotency hay race (K8). (Suy luận: không checker nào trong T1 nhắm các thứ này.)
- ResourceHierarchy chỉ áp cho quan hệ thể hiện qua path lồng nhau; tham chiếu nằm trong body (K6, gắn ID của owner khác vào trường) không được kiểm. (Suy luận từ định nghĩa rule trong T2.)
- Khám phá chuỗi bị giới hạn bởi chiến lược tìm kiếm; bài báo tự nêu BFS-Fast chỉ khám phá một phần chuỗi, nên giới hạn số vi phạm checker kiểm được [T2, mục III].

## 3. Schemathesis

**Làm gì.** Sinh request từ schema; giai đoạn stateful nối các operation qua dữ liệu thật trong response, tự phân tích schema, header `Location`, OpenAPI Links [T5].

**Oracle** [T3, T4]:
- `use_after_free` (ST301): tài nguyên vẫn truy cập được sau DELETE thành công; kỳ vọng 404.
- `ensure_resource_availability` (ST302): tài nguyên vừa POST thành công mà GET theo link lại 404.
- `ignored_auth` (ST401): operation khai báo cần xác thực mà nhận request không credential hoặc credential sai; 401, 403, redirect tính là có enforcement.
- `object_level_authorization` (ST402): cần ít nhất hai `peers` trong cấu hình `[auth.wfc]`. Object được coi là của user khi user tạo ra nó hoặc nó chỉ xuất hiện trong list của user đó. Khi owner GET object của mình, lặp lại bằng từng peer; báo lỗi khi peer nhận 2xx với body tương đương (cùng id, cùng giá trị các trường chung) [T4].
- Cách tránh dương tính giả của ST402 rất đáng học [T4]: không báo khi peer nhận giá trị khác (trường bị che, chỉ có id), khi request không xác thực cũng nhận cùng body (công khai), khi peer thấy object trong list mà peer được phép xem (chia sẻ có chủ đích). Operation có `security: []` bị bỏ qua.
- Các check khác như `negative_data_rejection`, `positive_data_acceptance`, `not_a_server_error`, `response_schema_conformance` là kiểm tuân thủ schema, không phải phân quyền [T3].

**Không bắt được.**
- ST402 chỉ dò thao tác đọc GET [T4]. Ghi chéo (PUT, PATCH, DELETE lên object người khác) không có trong mô tả. (Suy luận từ T4.)
- Không có check cho role (BFLA): `ignored_auth` chỉ phân biệt có và không có credential [T3].
- Nếu không gắn được object với user (create lỗi, response không có id, schema không khai trường) thì "không báo gì" và một lần chạy sạch không có nghĩa là an toàn [T4, mục "When nothing is reported"].
- Object chia sẻ có chủ đích không lộ qua list (ví dụ tài nguyên nhóm) phải tắt check bằng tay [T4].
- `use_after_free` kỳ vọng 404; API trả 410 Gone hoặc trả bản ghi đã soft-delete theo thiết kế có thể bị báo sai hoặc bỏ sót. (Suy luận; RFC 9110 coi 410 là hợp lệ cho tài nguyên không còn [S32, 15.5.11].)

## 4. Autorize (Burp)

**Làm gì.** Theo dõi thụ động traffic của user quyền cao, tự phát lại mỗi request bằng header của user quyền thấp và bằng request không xác thực [T6].

**Oracle.** Ba trạng thái: Bypassed, Enforced, "Is enforced???" (cần cấu hình). Enforcement detector dựa trên nội dung body (chuỗi, regex), header, độ dài nội dung, hoặc toàn response; có detector riêng cho quyền thấp và cho không xác thực [T6].

**Không bắt được.**
- Chỉ thấy request mà người dùng quyền cao đã thực sự gửi [T6, "Basic Workflow"]. Endpoint chưa duyệt tới thì không được kiểm. (Suy luận.)
- Thay header giữ nguyên ID, nên đây là kiểm "user B dùng đúng request của A". Kiểm IDOR khi B có object riêng và thay ID của A vào request của B cần thao tác tay. (Suy luận.)
- Response giống nhau không phân biệt được tài nguyên công khai và lỗi; cần detector. Thao tác ghi bị phát lại thật nên có tác dụng phụ. (Suy luận.)

## 5. AuthMatrix (Burp)

**Làm gì.** Tester khai bảng user, role, request; đánh dấu role nào được phép gọi request nào; chạy mọi tổ hợp [T7]. "Chains" lấy giá trị từ response trước (ví dụ ID mới tạo) để kiểm chéo user [T7].

**Oracle.** Response regex xác định thành công; chế độ Failure Regex xác định thất bại. Kết quả: xanh (không lỗi), đỏ (có thể lỗi), xanh dương (có thể dương tính giả, thường do token hết hạn hoặc regex sai) [T7].

**Không bắt được.** Chỉ kiểm những gì tester khai trong ma trận; không tự suy role hay rule. Không kiểm thay đổi state sau thao tác bị từ chối trừ khi tester tự thêm request đọc lại. (Suy luận từ T7.)

## 6. ZAP Access Control Testing add-on

**Làm gì.** Thử truy cập mọi URL trong site tree bằng mọi user, báo trang mỗi user tới được và chỗ vi phạm access rule [T8].

**Oracle.** Access rule cho từng node là Allowed, Denied hoặc Unknown; rule của node con suy từ node cha khi không khai. Vi phạm sinh alert Improper Authentication (10101) hoặc Improper Authorization (10102). Nhận diện response không được phép theo cấu hình panel Authorization của context [T8].

**Không bắt được.** Chỉ kiểm URL đã khám phá; node Unknown không có kỳ vọng; rule suy diễn có thể sai ý định [T8]. Kiểm theo URL, nên ít phù hợp với REST mà quyền phụ thuộc ID trong path hay body. (Suy luận.)

## 7. BOLABuster (Unit 42, 2024)

**Làm gì.** LLM đọc OpenAPI 3 để tìm endpoint có thể bị BOLA (nhận tham số định danh object hoặc trả dữ liệu nhạy cảm), suy quan hệ producer và consumer, dựng cây phụ thuộc với endpoint đích ở gốc, mỗi đường từ lá lên gốc thành một test plan, LLM sinh script, chạy test phá huỷ sau cùng [T9].

**Oracle.** Ít nhất hai user đã xác thực. User 1 tạo object, chia ID cho user 2; user 2 thử hành động mà user 1 phải chặn; thành công là dấu hiệu BOLA. Mọi bước trước endpoint đích phải thành công để kết quả chỉ phản ánh authorization. AI phân tích log, người xác nhận [T9].

**Kết quả và giới hạn.** Tìm được CVE ở Grafana (xoá snapshot của tổ chức khác), Harbor (role Maintainer làm được việc chỉ admin được làm), Easy!Appointments (15 endpoint) [T9]. Chỉ hỗ trợ OpenAPI 3, chỉ dựa spec, cần người xác nhận, nghiên cứu còn giai đoạn đầu [T9].

**Bài học cho LLM tester.** Kiểm điều kiện tiên quyết trước khi kết luận; tách test phá huỷ ra sau; cần người hoặc bước verify xác nhận. Ví dụ Harbor cho thấy BOLA và BFLA thường lẫn nhau trong thực tế. (Suy luận từ T9.)

## 8. BolaRay (CCS 2024)

**Làm gì.** Phân tích SQL và static analysis trên ứng dụng có database để suy mô hình authorization ở mức object, rồi kiểm code có thực thi kiểm tra phù hợp [T10].

**Bốn mô hình authorization** suy từ quan hệ bảng qua khoá ngoại ngầm [T10, mục 3.2, "Finding 1"]:
1. **Ownership**: user sở hữu object trực tiếp (1:1 hoặc 1:n); chỉ owner được thao tác. Ứng với K4.
2. **Membership**: quan hệ m:n qua bảng trung gian; một nhóm user truy cập được object. Ứng với K4 (tenant, nhóm).
3. **Hierarchical**: quyền trên object con suy từ quyền trên object cha; phải kiểm con thực sự thuộc cha. Ứng với K6.
4. **Status**: thao tác trên object phụ thuộc trạng thái object khác (ví dụ không được bình luận vào bài đã đóng). Ứng với K5.

**Oracle.** Thiếu kiểm ownership, membership, quan hệ cha con hoặc status trước câu SQL thao tác object [T10].

**Không bắt được, dương tính giả.** Cần source code (white-box). FP 21,86% (54 FP). Nguyên nhân FP: suy sai cột status; ứng dụng dùng quyền ở mức ứng dụng (ví dụ ai có quyền sửa ảnh thì sửa mọi ảnh); cột được thiết kế cho mọi user cập nhật (ví dụ giá thầu cao nhất trong đấu giá) [T10, mục 5.2.3]. BOLAZ cho rằng mô hình của BolaRay không hỗ trợ câu SELECT [T11, theo kết quả tìm kiếm].

**Bài học cho LLM tester.** Ba nguyên nhân FP trên cũng là ba bẫy cho tester black-box: trước khi báo, phải xác nhận rule thật là "theo owner" chứ không phải "theo permission toàn cục", và trường đó không phải trường chung có chủ đích. (Suy luận từ T10.)

## 9. AuthProbe (arXiv 2026)

Black-box, dẫn từ OpenAPI, cần hai identity trở lên. Với mỗi identity, tìm object nó sở hữu, rồi đọc bằng identity khác; duyệt ID dễ đoán để tìm enumeration; báo thiếu xác thực và "existence oracle" (phân biệt được object tồn tại hay không). Oracle: so response chéo với lần lấy ground-truth bởi owner thật. Đánh giá trên API tuyển dụng tổng hợp, không có FP trên bản đã gia cố [T12]. Chỉ đọc abstract; cách so sánh chi tiết chưa rõ.

## 10. EvoMaster access policy oracles (ISSRE 2025, arXiv 2026)

Sahin, Zhang, Arcuri đề xuất các oracle tự động phát hiện vi phạm access policy, tích hợp vào EvoMaster, chạy trong pha "security testing" sau phiên fuzz; xuất test chạy được bằng Java, Kotlin, Python, JavaScript; đánh giá trên 52 API [T13]. Bản arXiv có 9 oracle so với 3 ở bản trước (theo kết quả tìm kiếm). Danh sách oracle cụ thể chưa xác minh từ toàn văn.

## 11. Sinh test và oracle cho logic (K5, K7)

- **RESTest** [T15]: mô tả inter-parameter dependency bằng IDL, dùng constraint solver sinh test hợp lệ; abstract nêu tăng tới 99% test hợp lệ so với random. Liên quan K7 khi rule nghiệp vụ là ràng buộc giữa tham số. Chưa đọc toàn văn.
- **AGORA** [T16]: suy invariant từ cặp request và response (qua Daikon) làm oracle; bắt lỗi mà status và schema đều đúng. Chưa đọc toàn văn.
- **Metamorphic testing** [T17]: oracle là quan hệ giữa nhiều lần gọi (ví dụ lọc thêm điều kiện thì kết quả là tập con). Hữu ích cho K5 read-after-write và K7 giá trị tính toán. Chưa đọc toàn văn.
- **LogiAgent** [T18]: ba agent (sinh kịch bản, thực thi, kiểm response) và execution memory; oracle logic so response với logic nghiệp vụ thay vì chỉ 5xx; 234 lỗi logic trên 12 hệ thống, độ chính xác 66,19%. Gần nhất với hướng LLM tester; độ chính xác cho thấy cần bước verify độc lập.

## 12. Bài học chung cho department kiểm thử bằng LLM agent

Phần này là tổng hợp, mỗi ý dẫn nguồn gốc:

1. **Oracle bằng status là không đủ.** RESTler chỉ nhìn status [T2]; WSTG yêu cầu GET lại sau khi ghi vì 200 có thể do framework bỏ qua trường lạ [S24]. Oracle mạnh nhất là đọc lại state bằng tài khoản có quyền.
2. **So body với ground-truth của owner.** Schemathesis ST402 [T4] và AuthProbe [T12] đều so response chéo với response của owner, không chỉ so status.
3. **Lọc tài nguyên công khai bằng request không xác thực và bằng list của peer.** Theo cách ST402 tránh FP [T4].
4. **Điều kiện tiên quyết phải thành công.** BOLABuster yêu cầu mọi bước trước endpoint đích thành công [T9]; không có thì kết quả không nói gì về authorization.
5. **Chạy sạch không có nghĩa là an toàn.** Schemathesis nói rõ khi không gắn được object với user thì không báo gì [T4]; ZAP chỉ kiểm URL đã khám phá [T8].
6. **Đây là chỗ scanner hụt và tester agent có lợi thế:** ghi chéo, BFLA theo role, tham chiếu trong body (K6), rule nghiệp vụ (K7), idempotency và race (K8). Không công cụ nào ở trên có oracle cho K7, K8 ngoài LogiAgent (K7, độ chính xác hạn chế) [T1, T3, T18].
