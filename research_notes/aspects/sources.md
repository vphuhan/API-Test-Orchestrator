# Nguồn tham khảo cho các aspect K3 đến K8

Ngày truy cập mọi nguồn: 2026-11-30. Mỗi nguồn có mã để các file K3.md đến K8.md và tools-and-papers.md trích. Câu trích nguyên văn giữ dưới 15 từ. Cột "Cách đọc" ghi rõ nguồn đã đọc toàn văn hay chỉ biết qua abstract hoặc kết quả tìm kiếm.

## 1. OWASP API Security Top 10 (2023)

Các URL `owasp.org/API-Security/...` hiện chuyển hướng 308 sang `api-security.owasp.org/...`. Nội dung đọc từ URL đích.

| Mã | Nguồn | URL | Nội dung chính | Cách đọc |
| --- | --- | --- | --- | --- |
| S1 | API1:2023 Broken Object Level Authorization | https://api-security.owasp.org/editions/2023/en/0xa1-broken-object-level-authorization | Định nghĩa BOLA: API không kiểm người gọi có quyền trên object cụ thể. Mục "Is the API Vulnerable?" nói so user ID trong session với tham số ID là chưa đủ. Kịch bản: đổi ID trong path, query, header, body ("manipulating the ID of an object"). Mục "How To Prevent": kiểm quyền ở mọi hàm dùng input của client để truy cập record, dùng ID khó đoán, viết test phân quyền. | Toàn trang |
| S2 | API3:2023 Broken Object Property Level Authorization | https://api-security.owasp.org/editions/2023/en/0xa3-broken-object-property-level-authorization | Gộp excessive data exposure và mass assignment. "Is the API Vulnerable?": endpoint trả thuộc tính nhạy cảm, hoặc cho đổi, thêm, xoá giá trị thuộc tính không được phép. Kịch bản: thêm trường giá vào request duyệt booking; tự đặt cờ "blocked" về false. "How To Prevent": chỉ trả thuộc tính cần, giới hạn trường được ghi, tránh serialize chung. | Toàn trang |
| S3 | API5:2023 Broken Function Level Authorization | https://api-security.owasp.org/editions/2023/en/0xa5-broken-function-level-authorization | BFLA: user thường hoặc ẩn danh gọi được hàm quản trị. Câu hỏi kiểm: user thường vào endpoint admin, đổi method GET sang DELETE, đoán URL của nhóm khác. Cảnh báo không suy ra endpoint được bảo vệ chỉ từ path. Phòng: "deny all access by default", kiểm role tập trung. | Toàn trang |
| S4 | API6:2023 Unrestricted Access to Sensitive Business Flows | https://api-security.owasp.org/editions/2023/en/0xa6-unrestricted-access-to-sensitive-business-flows | Luồng nghiệp vụ nhạy cảm (mua, đặt chỗ, đăng bài, referral) bị lạm dụng tự động dù không có lỗi kỹ thuật. Kịch bản: giữ chỗ hàng loạt rồi huỷ, tạo tài khoản giả để lấy credit. Phòng: xác định luồng nhạy cảm ở tầng business, rồi chặn ở tầng kỹ thuật. | Toàn trang |
| S5 | API4:2023 Unrestricted Resource Consumption | https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption | Thiếu giới hạn: timeout, kích thước upload, số thao tác trong một request (batch), số record mỗi trang, chi tiêu với bên thứ ba. Phòng: kiểm phía server tham số điều khiển số record trả về, throttle thao tác nhạy cảm. | Toàn trang |

## 2. OWASP ASVS

ASVS 5.0.0 phát hành ngày 2025-05-30 (GitHub release `v5.0.0_release`). Repo còn có tag `latest` cập nhật 2026-11-27; ghi chú này trích theo tag `v5.0.0` để mã yêu cầu ổn định. So sánh: nội dung V8 và V2 ở `master` giống tag `v5.0.0`, chỉ khác một link tham khảo.

| Mã | Nguồn | URL | Nội dung chính | Cách đọc |
| --- | --- | --- | --- | --- |
| S6 | ASVS 4.0.3, V4 Access Control | https://github.com/OWASP/ASVS/blob/v4.0.3/4.0/en/0x12-V4-Access-Control.md | 4.1.1 kiểm ở tầng server tin cậy; 4.1.2 thuộc tính dùng cho access control không bị user sửa; 4.1.3 least privilege; 4.1.5 fail securely; 4.2.1 chống IDOR cho tạo, đọc, sửa, xoá record (CWE-639). | Toàn file (raw) |
| S7 | ASVS 4.0.3, V11 Business Logic | https://github.com/OWASP/ASVS/blob/v4.0.3/4.0/en/0x19-V11-BusLogic.md | 11.1.1 xử lý luồng theo đúng thứ tự, không bỏ bước (CWE-841); 11.1.2 thời gian thực tế; 11.1.3 giới hạn theo từng user; 11.1.4 chống tự động hoá; 11.1.5 giới hạn từ threat model; 11.1.6 TOCTOU và race condition (CWE-367). | Toàn file (raw) |
| S8 | ASVS 5.0.0, V8 Authorization | https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x17-V8-Authorization.md | 8.1.1 và 8.1.2 tài liệu phải định nghĩa quy tắc function-level, data-specific, field-level (đọc và ghi), có thể phụ thuộc state; 8.2.1 function-level; 8.2.2 data-specific chống IDOR, BOLA; 8.2.3 field-level chống BOPLA; 8.3.1 kiểm ở tầng tin cậy; 8.3.2 thay đổi quyền có hiệu lực ngay; 8.3.3 quyền theo chủ thể gốc, không theo dịch vụ trung gian; 8.4.1 kiểm soát cross-tenant. | Toàn file (raw) |
| S9 | ASVS 5.0.0, V2 Validation and Business Logic | https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x11-V2-Validation-and-Business-Logic.md | 2.1.3 tài liệu hoá giới hạn nghiệp vụ theo user và toàn cục; 2.2.3 tổ hợp dữ liệu liên quan phải hợp lý; 2.3.1 đúng thứ tự bước; 2.3.2 giới hạn theo tài liệu; 2.3.3 giao dịch thành công trọn vẹn hoặc rollback; 2.3.4 khoá chống double-booking tài nguyên số lượng giới hạn; 2.3.5 duyệt nhiều người cho luồng giá trị cao; 2.4.1 anti-automation. | Toàn file (raw) |
| S10 | ASVS 5.0.0, V15 Secure Coding and Architecture | https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x24-V15-Secure-Coding-and-Architecture.md | 15.3.1 chỉ trả tập trường cần thiết; 15.3.3 chống mass assignment bằng giới hạn trường theo action; 15.3.7 HTTP parameter pollution; 15.4.2 kiểm state và hành động phụ thuộc phải nguyên tử (TOCTOU). | Toàn file (raw) |

## 3. OWASP WSTG

WSTG bản ổn định mới nhất là v4.2 (GitHub release ngày 2020-12-03). Nhánh `master` (bản "latest", đang phát triển) đã tổ chức lại thư mục và thêm chương API Testing với mã `WSTG-APIT-*`. Các mã APIT và BUSL-11 dưới đây lấy từ `master` nên có thể còn đổi.

| Mã | Nguồn | URL | Nội dung chính | Cách đọc |
| --- | --- | --- | --- | --- |
| S11 | WSTG-ATHZ-02 Testing for Bypassing Authorization Schema (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/05-Authorization_Testing/02-Testing_for_Bypassing_Authorization_Schema.md | Kiểm ngang: hai user cùng quyền, hai session, đổi tham số và token, coi là lỗi khi response giống nhau hoặc báo thao tác thành công trên dữ liệu người khác. Kiểm dọc: hai role, đổi session, coi là lỗi khi session quyền thấp nhận cùng dữ liệu hoặc thao tác thành công. Có mục kiểm header đặc biệt (X-Original-Url, X-Rewrite-Url). | Toàn file (raw) |
| S12 | WSTG-ATHZ-03 Testing for Privilege Escalation (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/05-Authorization_Testing/03-Testing_for_Privilege_Escalation.md | Thao túng nhóm user, hồ sơ user, giá trị điều kiện, địa chỉ IP; URL traversal. | Đọc đề mục |
| S13 | WSTG-ATHZ-04 Testing for Insecure Direct Object References (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/05-Authorization_Testing/04-Testing_for_Insecure_Direct_Object_References.md | Lập bản đồ mọi chỗ input tham chiếu object, rồi đổi giá trị. Khuyến nghị có ít nhất hai user sở hữu object khác nhau. Tham chiếu có thể tách qua nhiều tham số. | Toàn file (raw) |
| S14 | WSTG-BUSL-01 Test Business Logic Data Validation (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/10-Business_Logic_Testing/01-Test_Business_Logic_Data_Validation.md | Kiểm dữ liệu hợp lệ về logic ở phía server, chèn dữ liệu sai logic (ID không tồn tại, giá trị không khớp nghiệp vụ). | Toàn file (raw) |
| S15 | WSTG-BUSL-02 Test Ability to Forge Requests (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/10-Business_Logic_Testing/02-Test_Ability_to_Forge_Requests.md | Tìm giá trị đoán được và tuỳ chọn ẩn, gửi dữ liệu hợp lệ về logic để vượt luồng. | Toàn file (raw) |
| S16 | WSTG-BUSL-03 Test Integrity Checks (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/10-Business_Logic_Testing/03-Test_Integrity_Checks.md | Xác định ai được đọc, sửa dữ liệu ở từng thành phần; thử ghi vào vùng không được sửa, trường ẩn. | Toàn file (raw) |
| S17 | WSTG-BUSL-04 Test for Process Timing (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/10-Business_Logic_Testing/04-Test_for_Process_Timing.md | Tìm quy trình phụ thuộc thời gian, tự động hoá request để phân tích timing. | Toàn file (raw) |
| S18 | WSTG-BUSL-05 Test Number of Times a Function Can Be Used Limits (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/10-Business_Logic_Testing/05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md | Tìm hàm chỉ được dùng một lần hoặc số lần giới hạn, viết misuse case để vượt số lần. | Toàn file (raw) |
| S19 | WSTG-BUSL-06 Testing for the Circumvention of Work Flows (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/10-Business_Logic_Testing/06-Testing_for_the_Circumvention_of_Work_Flows.md | Bỏ bước, đổi thứ tự bước; huỷ giao dịch sau khi đã cộng điểm rồi kiểm điểm có bị trừ lại; sửa dữ liệu thành trạng thái không hợp lệ. | Toàn file (raw) |
| S20 | WSTG-BUSL-07 Test Defenses Against Application Misuse (v4.2) | https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/10-Business_Logic_Testing/07-Test_Defenses_Against_Application_Misuse.md | Danh sách tín hiệu misuse: forced browsing, nhiều lỗi access control, tham số thừa, trùng, thiếu. | Toàn file (raw) |
| S21 | WSTG-APIT-02 API Broken Object Level Authorization (master) | https://github.com/OWASP/wstg/blob/master/document/16-API_Testing/02-API_Broken_Object_Level_Authorization.md | Dùng hai tài khoản: A tạo object, B truy cập. Thử GET, POST/PUT/PATCH, DELETE và bulk access trên endpoint danh sách. Mục "Indicators of BOLA": 200 cho object người khác là dấu hiệu; enforcement không nhất quán giữa endpoint. | Toàn file (raw) |
| S22 | WSTG-APIT-03 Excessive Data Exposure (master) | https://github.com/OWASP/wstg/blob/master/document/16-API_Testing/03-Excessive_Data_Exposure.md | So response với dữ liệu thực cần; kiểm list, search, object nhúng, response lỗi; so trường trả về giữa các mức quyền. | Toàn file (raw) |
| S23 | WSTG-APIT-04 API Broken Function Level Authorization (master) | https://github.com/OWASP/wstg/blob/master/document/16-API_Testing/04-API_Broken_Function_Level_Authorization.md | Đăng nhập user quyền thấp, gọi hàm của role cao; thử method không có trong tài liệu. Indicators: user quyền thấp thực thi được; enforcement không nhất quán. | Toàn file (raw) |
| S24 | WSTG-APIT-07 API Mass Assignment (master) | https://github.com/OWASP/wstg/blob/master/document/16-API_Testing/07-API_Mass_Assignment.md | So trường trong GET với trường mà endpoint ghi chấp nhận; so PUT và PATCH; object lồng nhau. Điểm then chốt: 200 chưa phải bằng chứng vì framework thường bỏ qua trường lạ; phải GET lại thấy giá trị đổi. | Toàn file (raw) |
| S25 | WSTG-BUSL-11 Denial of Inventory (master) | https://github.com/OWASP/wstg/blob/master/document/14-Business_Logic/11-Denial_of_Inventory.md | Xác định hành động giữ, xác nhận, huỷ tài nguyên; kiểm giới hạn tổng theo mọi trạng thái giữ chỗ và mọi đường đặt; chứng minh ảnh hưởng tới khách khác và khả năng phục hồi. | Đọc mục tiêu và đề mục |

## 4. CWE (MITRE)

Định nghĩa lấy qua CWE REST API `https://cwe-api.mitre.org/api/v1/cwe/weakness/<id>` và `.../category/840`. URL đọc cho người: `https://cwe.mitre.org/data/definitions/<id>.html`.

| Mã | CWE | URL | Nghĩa (tóm tắt từ mô tả chính thức) |
| --- | --- | --- | --- |
| C284 | CWE-284 Improper Access Control | https://cwe.mitre.org/data/definitions/284.html | Không hạn chế hoặc hạn chế sai quyền truy cập tài nguyên. Gốc của nhóm access control. |
| C285 | CWE-285 Improper Authorization | https://cwe.mitre.org/data/definitions/285.html | Không kiểm hoặc kiểm sai quyền khi actor truy cập tài nguyên hay thực hiện hành động. |
| C862 | CWE-862 Missing Authorization | https://cwe.mitre.org/data/definitions/862.html | Hoàn toàn không có kiểm quyền. |
| C863 | CWE-863 Incorrect Authorization | https://cwe.mitre.org/data/definitions/863.html | Có kiểm quyền nhưng kiểm sai. |
| C639 | CWE-639 Authorization Bypass Through User-Controlled Key | https://cwe.mitre.org/data/definitions/639.html | Đổi giá trị khoá định danh dữ liệu là đọc được dữ liệu của user khác (IDOR, BOLA). |
| C566 | CWE-566 Authorization Bypass Through User-Controlled SQL Primary Key | https://cwe.mitre.org/data/definitions/566.html | Biến thể của CWE-639 khi khoá là primary key SQL. |
| C269 | CWE-269 Improper Privilege Management | https://cwe.mitre.org/data/definitions/269.html | Cấp, sửa, theo dõi hoặc kiểm privilege sai, tạo vùng kiểm soát ngoài dự kiến. |
| C602 | CWE-602 Client-Side Enforcement of Server-Side Security | https://cwe.mitre.org/data/definitions/602.html | Server dựa vào client để thực thi cơ chế bảo vệ. |
| C708 | CWE-708 Incorrect Ownership Assignment | https://cwe.mitre.org/data/definitions/708.html | Gán owner nằm ngoài vùng kiểm soát dự kiến. |
| C610 | CWE-610 Externally Controlled Reference to a Resource in Another Sphere | https://cwe.mitre.org/data/definitions/610.html | Tham chiếu do bên ngoài điều khiển trỏ tới tài nguyên ngoài vùng kiểm soát. |
| C915 | CWE-915 Improperly Controlled Modification of Dynamically-Determined Object Attributes | https://cwe.mitre.org/data/definitions/915.html | Nhận nhiều thuộc tính từ input để khởi tạo hoặc cập nhật object mà không kiểm thuộc tính nào được sửa (mass assignment). |
| C213 | CWE-213 Exposure of Sensitive Information Due to Incompatible Policies | https://cwe.mitre.org/data/definitions/213.html | Chức năng trả thông tin đúng chính sách của dev nhưng nhạy cảm theo góc nhìn khác. |
| C359 | CWE-359 Exposure of Private Personal Information to an Unauthorized Actor | https://cwe.mitre.org/data/definitions/359.html | Lộ thông tin cá nhân cho actor không được phép. |
| C471 | CWE-471 Modification of Assumed-Immutable Data | https://cwe.mitre.org/data/definitions/471.html | Không bảo vệ phần tử được giả định là bất biến. |
| C672 | CWE-672 Operation on a Resource after Expiration or Release | https://cwe.mitre.org/data/definitions/672.html | Dùng tài nguyên sau khi đã hết hạn, giải phóng hoặc thu hồi. |
| C664 | CWE-664 Improper Control of a Resource Through its Lifetime | https://cwe.mitre.org/data/definitions/664.html | Không kiểm soát đúng tài nguyên qua vòng đời tạo, dùng, giải phóng. |
| C840 | CWE-840 Business Logic Errors (category) | https://cwe.mitre.org/data/definitions/840.html | Nhóm điểm yếu cho phép thao túng logic nghiệp vụ. |
| C841 | CWE-841 Improper Enforcement of Behavioral Workflow | https://cwe.mitre.org/data/definitions/841.html | Không bảo đảm actor thực hiện các hành vi theo đúng thứ tự hoặc khung thời gian. |
| C837 | CWE-837 Improper Enforcement of a Single, Unique Action | https://cwe.mitre.org/data/definitions/837.html | Hành động chỉ được làm một lần nhưng không được thực thi đúng. |
| C799 | CWE-799 Improper Control of Interaction Frequency | https://cwe.mitre.org/data/definitions/799.html | Không giới hạn số lần hoặc tần suất tương tác. |
| C770 | CWE-770 Allocation of Resources Without Limits or Throttling | https://cwe.mitre.org/data/definitions/770.html | Cấp tài nguyên cho actor mà không giới hạn số lượng hoặc kích thước. |
| C1284 | CWE-1284 Improper Validation of Specified Quantity in Input | https://cwe.mitre.org/data/definitions/1284.html | Không kiểm hoặc kiểm sai giá trị số lượng trong input. |
| C20 | CWE-20 Improper Input Validation | https://cwe.mitre.org/data/definitions/20.html | Không kiểm hoặc kiểm sai input. |
| C362 | CWE-362 Concurrent Execution using Shared Resource with Improper Synchronization | https://cwe.mitre.org/data/definitions/362.html | Có cửa sổ thời gian để code khác sửa tài nguyên dùng chung (race condition). |
| C367 | CWE-367 Time-of-check Time-of-use (TOCTOU) Race Condition | https://cwe.mitre.org/data/definitions/367.html | State tài nguyên đổi giữa lúc kiểm và lúc dùng. |
| C820 | CWE-820 Missing Synchronization | https://cwe.mitre.org/data/definitions/820.html | Dùng tài nguyên chung đồng thời mà không đồng bộ. |
| C821 | CWE-821 Incorrect Synchronization | https://cwe.mitre.org/data/definitions/821.html | Đồng bộ truy cập tài nguyên chung sai. |

## 5. OWASP Cheat Sheet Series

| Mã | Nguồn | URL | Nội dung chính | Cách đọc |
| --- | --- | --- | --- | --- |
| S28 | Authorization Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html | Deny by default; kiểm quyền mỗi request; ưu tiên ABAC, ReBAC; mục "Exit Safely when Authorization Checks Fail" (CWE-280): lỗi phân quyền không được đưa hệ thống vào trạng thái bất định. | Đề mục và mục Exit Safely (raw) |
| S29 | Insecure Direct Object Reference Prevention Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet.html | Mục "Verifying access controls": tạo User A, User B, mỗi người có object riêng, A thử truy cập object của B; kiểm cả khi ID khó đoán; áp cho đọc, tạo, sửa, xoá, export, admin. | Mục Verifying (raw) |
| S30 | Multi-Tenant Application Security Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html | "Key Risks": cross-tenant leakage, tenant context injection, shared resource poisoning, noisy neighbor. "Verify Tenant Isolation": kiểm ma trận, cả đường chia sẻ có chủ đích. "Tenant-Aware Asynchronous Work": consumer phải dựng lại tenant context và kiểm quyền lại; idempotency key và dedup phải theo tenant. | Các mục nêu (raw) |
| S31 | Mass Assignment Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Mass_Assignment_Cheat_Sheet.html | Định nghĩa mass assignment, tên khác (autobinding, object injection), liên hệ CWE-915. | Phần đầu (raw) |

## 6. Chuẩn HTTP và idempotency

| Mã | Nguồn | URL | Nội dung chính | Cách đọc |
| --- | --- | --- | --- | --- |
| S32 | RFC 9110 HTTP Semantics | https://www.rfc-editor.org/rfc/rfc9110.html | 9.2.2: PUT, DELETE và method an toàn là idempotent. 13.1.1 If-Match chống "lost update". 15.3.2 201 Created; 15.3.3 202 Accepted: request có thể bị từ chối khi thực sự xử lý. 15.5.4 403: server muốn giấu sự tồn tại "MAY instead respond with" 404. 15.5.5 404 có thể nghĩa là không muốn tiết lộ. 15.5.10 409 Conflict; 15.5.11 410 Gone; 15.5.13 412; 15.5.21 422. | Bản txt, các mục nêu |
| S33 | IETF draft-ietf-httpapi-idempotency-key-header-09 | https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/ | Internet-Draft ngày 2026-11-21, chưa là RFC. Mục 2.2 key duy nhất, không dùng lại với payload khác; 2.4 fingerprint; 2.6 retry sau khi xong nhận response nhất quán với ý định ban đầu, retry khi đang xử lý nhận lỗi conflict; 2.7: 400 thiếu key, 422 dùng lại key với payload khác, 409 request gốc chưa xong; mục 5 khuyên composite cache key để tránh lộ dữ liệu giữa client. | Trang datatracker |
| S34 | Stripe API, Idempotent requests | https://docs.stripe.com/api/idempotent_requests | Ví dụ triển khai thật: lưu status và body của lần đầu, retry trả lại cả lỗi 500 (API v1); key có thể bị xoá sau ít nhất 24 giờ; so tham số và báo lỗi nếu khác; không lưu kết quả khi request xung đột với request đang chạy. Là tài liệu vendor, không phải chuẩn. | Toàn trang |

## 7. Race condition

| Mã | Nguồn | URL | Nội dung chính | Cách đọc |
| --- | --- | --- | --- | --- |
| S35 | PortSwigger Web Security Academy, Race conditions | https://portswigger.net/web-security/race-conditions | Các loại: limit overrun, multi-endpoint, single-endpoint, partial construction, time-sensitive. Phương pháp ba bước: predict, probe, prove. Phòng: bỏ sub-state ở endpoint nhạy cảm. | Đề mục |
| S36 | James Kettle, "Smashing the state machine: the true potential of web race conditions", PortSwigger Research, 2023-08-09 | https://portswigger.net/research/smashing-the-state-machine | Sub-state ngắn khi xử lý request; single-packet attack gom khoảng 20 đến 30 request HTTP/2 trong một gói TCP; collision đa endpoint, partial construction, deferred collision do batch. Quyết định lỗi: lệch so với baseline đã đo, tái hiện với tập request tối thiểu, trạng thái cuối khai thác được. | Toàn bài (qua tóm tắt fetch) |

## 8. Công cụ và bài báo

Chi tiết oracle và giới hạn ở `tools-and-papers.md`.

| Mã | Nguồn | URL | Cách đọc |
| --- | --- | --- | --- |
| T1 | RESTler, tài liệu Checkers | https://github.com/microsoft/restler-fuzzer/blob/main/docs/user-guide/Checkers.md | Toàn file (raw) |
| T2 | Atlidakis, Godefroid, Polishchuk, "Checking Security Properties of Cloud Service REST APIs", ICST 2020, DOI 10.1109/ICST46399.2020.00046 | https://patricegodefroid.github.io/public_psfiles/icst2020.pdf | Toàn văn (trích text từ PDF) |
| T3 | Schemathesis, Checks Reference | https://schemathesis.readthedocs.io/en/stable/reference/checks/ | Toàn trang; đối chiếu `docs/reference/checks.md` nhánh master |
| T4 | Schemathesis, Testing Object-Level Authorization | https://github.com/schemathesis/schemathesis/blob/master/docs/guides/object-level-authorization.md | Toàn file (raw, nhánh master; release mới nhất v4.34.4 ngày 2026-11-27) |
| T5 | Schemathesis, Understanding Stateful Testing | https://github.com/schemathesis/schemathesis/blob/master/docs/explanations/stateful.md | Phần đầu (raw) |
| T6 | Autorize (Burp extension), README | https://github.com/PortSwigger/autorize | README (raw) |
| T7 | AuthMatrix v0.8.2 (Burp extension), README | https://github.com/SecurityInnovation/AuthMatrix | README (raw) |
| T8 | ZAP Access Control Testing add-on | https://www.zaproxy.org/docs/desktop/addons/access-control-testing/ | Toàn trang |
| T9 | Ravid Mazon, Jay Chen, "Harnessing LLMs for Automating BOLA Detection" (BOLABuster), Unit 42, 2024-08-12 | https://unit42.paloaltonetworks.com/automated-bola-detection-and-ai/ | Toàn trang (qua tóm tắt fetch). Blog vendor, không bình duyệt |
| T10 | Huang và cộng sự, "Detecting Broken Object-Level Authorization Vulnerabilities in Database-Backed Applications" (BolaRay), ACM CCS 2024, DOI 10.1145/3658644.3690227 | https://leehaofeng.github.io/papers/2024-BolaRay.pdf | Toàn văn mục 3 và 5.2.3 (trích text từ PDF) |
| T11 | Wu và cộng sự, "Rethinking Broken Object Level Authorization Attacks Under Zero Trust Principle" (BOLAZ), arXiv 2507.02309, 2025-07 | https://arxiv.org/abs/2507.02309 | Abstract |
| T12 | Jay Barach, "AuthProbe: Specification-Driven, Multi-Identity Detection of Broken Object-Level Authorization in Recruitment API", arXiv 2607.20574, 2026-07-22 | https://arxiv.org/abs/2607.20574 | Abstract |
| T13 | Sahin, Zhang, Arcuri, "Enhancing REST API Fuzzing with Access Policy Violation Checks and Injection Attacks", arXiv 2604.00702, 2026-04-01 | https://arxiv.org/abs/2604.00702 | Abstract. Danh sách oracle cụ thể không có trong abstract, chưa đọc toàn văn. Bản trước "Fuzzing for Detecting Access Policy Violations in REST APIs" (ISSRE 2025) chỉ biết qua kết quả tìm kiếm: https://research.buaa.edu.cn/en/publications/fuzzing-for-detecting-access-policy-violations-in-rest-apis/ |
| T14 | Haddad, El Malki, Cozma, "OpenAPI Specification Extended Security Scheme: A method to reduce the prevalence of Broken Object Level Authorization", arXiv 2212.06606 | https://arxiv.org/abs/2212.06606 | Abstract |
| T15 | Martin-Lopez, Segura, Ruiz-Cortés, "RESTest: Black-Box Constraint-Based Testing of RESTful Web APIs", ICSOC 2020 | https://idus.us.es/bitstream/handle/11441/133642/RESTest%20Black-Box%20Constraint-Based%20Testing%20of%20RESTful%20Web%20APIs.pdf?sequence=1 | Chỉ qua kết quả tìm kiếm (abstract). Chưa đọc toàn văn |
| T16 | Alonso, Segura, Ruiz-Cortés, "AGORA: Automated Generation of Test Oracles for REST APIs", ISSTA 2023 | https://2023.issta.org/details/issta-2023-technical-papers/73/AGORA-Automated-Generation-of-Test-Oracles-for-REST-APIs | Chỉ qua kết quả tìm kiếm. Chưa đọc toàn văn |
| T17 | Segura, Parejo, Troya, Ruiz-Cortés, "Metamorphic Testing of RESTful Web APIs", IEEE TSE 44(11), 2018, DOI 10.1109/TSE.2017.2764464 | https://ieeexplore.ieee.org/document/8074764 | Chỉ qua kết quả tìm kiếm. Chưa đọc toàn văn |
| T18 | Zhang và cộng sự, "LogiAgent: Automated Logical Testing for REST Systems with LLM-Based Multi-Agents", arXiv 2503.15079, 2025-03-19 | https://arxiv.org/abs/2503.15079 | Abstract |

## 9. Trang không lấy được hoặc chưa xác minh

- GitHub web (`github.com/OWASP/ASVS/blob/...`) trả 503 khi fetch; đã đọc cùng nội dung qua `raw.githubusercontent.com`.
- Tìm kiếm GitHub code API cần xác thực; không dùng.
- Không tìm thấy trang WSTG riêng cho race condition hay idempotency ở cả v4.2 lẫn `master` (chỉ có `10-Session_Management/11-Concurrent_Sessions.md`, không liên quan K8). Phần race condition dựa vào S35, S36, ASVS (S7, S9, S10).
- Trang WSTG-APIT-06 (rate limiting, nhánh master) đã tải nhưng chưa đọc kỹ; không trích.
- Danh sách oracle chi tiết của T13 (EvoMaster) và nội dung toàn văn của T15, T16, T17 chưa xác minh.
