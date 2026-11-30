"""Sức khỏe service và circuit breaker (docs/features/F20-env-health.md, `docs/arch/08-environment.md` mục 5).

Code, 0 token. Breaker mở khi có `fail_threshold` lần kiểm hỏng liên tiếp (timeout, không kết nối, 5xx), thử lại sau
`base_retry` giây rồi giãn gấp đôi tới `max_retry`. Khi mở, Dispatcher ngừng giao task cần service (Tester, Verifier);
Analyst và Reviewer vẫn chạy. Kết quả Tester thu được trong lúc mở thì unit về ready ("không kết luận: môi trường")."""
import time
import urllib.error
import urllib.request

SERVICE_ROLES = ("tester",)


def http_probe(url, timeout=5.0):
    """Hàm kiểm: GET `url`, đạt khi có trả lời dưới 500 trong `timeout` giây. Trả (ok, độ trễ giây, ghi chú)."""
    def probe():
        t0 = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as r:
                return r.status < 500, time.time() - t0, f"HTTP {r.status}"
        except urllib.error.HTTPError as e:
            return e.code < 500, time.time() - t0, f"HTTP {e.code}"
        except Exception as e:  # noqa: BLE001  timeout, từ chối kết nối...
            return False, time.time() - t0, type(e).__name__
    return probe


class CircuitBreaker:
    def __init__(self, probe, clock=time.time, interval=15.0, fail_threshold=3, base_retry=30.0, max_retry=300.0,
                 on_event=None, max_open=1800.0):
        self.probe, self.clock, self.interval = probe, clock, interval
        self.fail_threshold, self.base_retry, self.max_retry = fail_threshold, base_retry, max_retry
        self.on_event = on_event or (lambda kind, payload: None)
        self.max_open = max_open   # mở quá lâu thì Dispatcher tạm dừng campaign (người xem môi trường)
        self.state = "closed"
        self.fails = 0
        self.retry = base_retry
        self.next_check = 0.0
        self.opened_at = None
        self.last = None

    @property
    def open(self):
        return self.state == "open"

    def tick(self):
        """Gọi mỗi vòng của Dispatcher; chỉ kiểm khi tới hạn. Trả trạng thái."""
        now = self.clock()
        if now < self.next_check:
            return self.state
        ok, latency, note = self.probe()
        self.last = {"ok": ok, "latency": round(latency, 3), "note": note, "at": now}
        if self.state == "closed":
            self.fails = 0 if ok else self.fails + 1
            if self.fails >= self.fail_threshold:
                self.state, self.opened_at, self.retry = "open", now, self.base_retry
                self.on_event("circuit.opened", {"reason": f"{self.fails} lần kiểm hỏng liên tiếp ({note})",
                                                 "latency": round(latency, 3)})
                self.next_check = now + self.retry
            else:
                self.next_check = now + self.interval
        else:
            if ok:
                self.on_event("circuit.closed", {"reason": f"kiểm lại đạt ({note})",
                                                 "open_seconds": round(now - (self.opened_at or now), 1)})
                self.state, self.fails, self.opened_at = "closed", 0, None
                self.next_check = now + self.interval
            else:
                self.retry = min(self.retry * 2, self.max_retry)
                self.next_check = now + self.retry
        return self.state

    def too_long(self):
        return self.open and self.opened_at is not None and self.clock() - self.opened_at > self.max_open
