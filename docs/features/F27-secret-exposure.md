# F27. Phép thử mức lộ bí mật

Trạng thái: kiểm · Mốc: W6 · Kiến trúc liên quan: `docs/arch/01-requirements.md` (hai cách xác thực), `docs/arch/10-observability-eval.md` mục 1 (lọc bí mật), `docs/features/F31-target-proxy.md`

## 1. Mục tiêu
Bên nhận cần biết agent nhìn thấy bí mật nào và bí mật nào có thể lọt ra kết quả. Xác thực bằng subscription đã có ở harness (`qadept_run.py --auth subscription`, token lấy từ Keychain) nhưng chưa có phép thử mức lộ.

## 2. Thiết kế
- `eval/harness/secret_exposure.py --config <qadept.json>` (0 token): dựng đúng lệnh `docker run` của một session Tester (`runner.build_command`, cùng mount, cùng biến), đặt biến xác thực model bằng giá trị mồi, đặt một file tài khoản của proxy có mồi riêng ở ngoài mọi mount (như `target.accounts_file`), mạng `none`. Thay `claude` bằng script dò: đọc biến môi trường, `/proc/*/environ`, quét mọi file nhìn thấy (`/work`, `/kit`, `/tmp`, `/root`, `/home`, `/etc`), và cố ghi bí mật ra output. Sau đó chạy `scrub` như runner và kiểm output.
- Subscription dùng cùng cơ chế (biến `CLAUDE_CODE_OAUTH_TOKEN` thay cho `ANTHROPIC_AUTH_TOKEN`), nên mức lộ như nhau. Phép thử không cần và không dùng token thật.

## 3. Tiêu chí xong
1. Phép thử chạy được trên cấu hình lượt thật, ra bảng mức lộ.
2. Bí mật tài khoản của target không nhìn thấy trong container.
3. Output có token model (agent cố ghi ra) bị lọc hết sau `scrub`.

## 4. Thay đổi code
- `eval/harness/secret_exposure.py`: mới.

## 5. Kiểm thử
- **01/12, lần một** (cấu hình `f20-l1` VAmPI): mồi không vào container vì cấu hình của lượt giả có `auth.mode: none`. Không có kết luận; đổi cấu hình.
- **01/12, lần hai** (cấu hình `f41-cal-1`, `auth.vars` relay): token model **nhìn thấy** trong biến môi trường và `/proc/*/environ` của container; không file nào trong mount chứa mồi; mồi tài khoản của proxy **không nhìn thấy**; agent ghi token vào 2 file output, `scrub` lọc cả 2, sau đó 0 file còn mồi. **Tiêu chí 1 đến 3 đạt.**

## 6. Đánh giá theo phần
Mức lộ hiện tại:

| Bí mật | Agent nhìn thấy | Có thể lọt ra kết quả |
| --- | --- | --- |
| Token model (relay hoặc subscription) | Có (Claude Code cần để gọi model) | Output của session: không (scrub). Traffic: có thể, nếu agent cố gửi token tới service qua proxy; traffic của harness chưa lọc, diagnostic bundle (F28) có lọc |
| Mật khẩu, token tài khoản target | Không (proxy giữ, F31) | Không qua session; proxy chỉ chèn header ở phía upstream |
| Cookie, token tài khoản trong eval (`input/accounts.json` của case) | Có (bản eval đưa token cho agent) | Có trong traffic và test; chỉ là tài khoản thử của case |

Khuyến nghị cho bên nhận: dùng relay với token có hạn mức và thu hồi được, không dùng khóa chính; dùng `target` (proxy giữ tài khoản) thay vì đưa token tài khoản vào `input/`.

## 7. Còn mở
- Lọc token model trong traffic của proxy lúc ghi.
- Đưa phép thử vào preflight dạng tùy chọn.
