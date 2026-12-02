"""Fake tester: chạy trong container session, chỉ dùng kit, không gọi model (docs/features/F06-session-runner.md).

Dùng để kiểm trọn luồng ở L1 mà không tốn token. Với mỗi unit: GET không tham số path thì viết test `status < 500`;
PASS thì passed, FAIL thì ghi finding (nguồn RFC 9110) rồi defect. Unit khác thì blocked (missing_data).
In một dòng `result` giống stream-json của Claude Code để runner đọc chi phí (0).
"""
import json
import os
import re
import subprocess
import time

RFC = "RFC 9110 15.6: the 5xx class of status code indicates that the server erred or is incapable of performing the request"


def kit(*args):
    r = subprocess.run(["kit", *args], capture_output=True, text=True)
    print(json.dumps({"type": "tool", "cmd": ["kit", *args], "rc": r.returncode,
                      "out": (r.stdout + r.stderr)[-400:]}), flush=True)
    return r.returncode, r.stdout + r.stderr


def last_result(name):
    res = None
    try:
        for line in open("/work/out/tests/results.jsonl"):
            r = json.loads(line)
            if r.get("name") == name:
                res = r.get("result")
    except OSError:
        pass
    return res


def main():
    task = json.load(open("/work/task/task.json"))
    delay = float(os.environ.get("QA_FAKE_DELAY", "0"))  # làm chậm để kiểm dừng giữa chừng (F11)
    for u in task["units"]:
        time.sleep(delay)
        uid, subject = u["id"], u["subject"]
        if os.environ.get("QA_FAKE_ASK") and u["aspect"] == "K3":  # F46: hỏi Analyst, rồi kết luận khi có trả lời
            if u.get("clarification"):
                c = u["clarification"][0]
                kit("unit", "set", uid, "blocked", "--reason", "missing_data",
                    "--note", f"fake tester đã nhận {c['id']} ({c['status']}): {c.get('rule')}")
            else:
                kit("unit", "set", uid, "inconclusive", "--reason", "ambiguous_expectation",
                    "--note", "fake tester: không nguồn nào nói role nào được gọi",
                    "--ask", f"role nào được gọi {subject}?", "--searched", "input/service.md")
            continue
        m = re.match(r"^GET (/\S*)$", subject) if u["subject_kind"] == "operation" else None
        if not m or "{" in m.group(1):
            kit("unit", "set", uid, "blocked", "--reason", "missing_data",
                "--note", "fake tester chỉ làm GET không tham số path")
            continue
        name = f"fake_{uid}"
        kit("test", "add", "--name", name, "--request", f"GET {m.group(1)}", "--expect", "status < 500",
            "--source", "ASSUMED: fake tester kiểm không có lỗi 5xx")
        if last_result(name) == "PASS":
            kit("unit", "set", uid, "passed", "--test", name)
            continue
        rc, out = kit("finding", "add", "--title", f"{subject} trả 5xx", "--expect-from", "rfc", "--quote", RFC,
                      "--expected", "status < 500", "--observed", "5xx hoặc lỗi kết nối", "--test", name)
        fid = re.search(r"ghi (F\d{3})", out)
        if not fid:
            kit("unit", "set", uid, "inconclusive", "--reason", "env_error", "--note", out[-200:])
            continue
        kit("test", "run", name)
        kit("finding", "update", fid.group(1), "--verified")
        kit("unit", "set", uid, "defect", "--test", name, "--finding", fid.group(1))
    rc, out = kit("done", "--task")
    print(json.dumps({"type": "result", "subtype": "success" if rc == 0 else "gate_failed", "total_cost_usd": 0.0,
                      "num_turns": 0, "result": out[-500:]}), flush=True)


if __name__ == "__main__":
    main()
