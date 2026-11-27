"""Pipeline Mode 2: quét sẵn, agent, quét sau, review, báo cáo (docs/DESIGN.md mục 4, DECISIONS 27/11/2026).

    run(Config(), backend) -> dict kết quả

Mọi bước ghi một dòng vào out/pipeline.log. Bước tất định lỗi thì ghi log và đi tiếp (không làm sập lượt); cổng của
agent và của review thì chặn, và cho tối đa `max_rounds` vòng nối tiếp.
"""
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


@dataclass
class Config:
    total_minutes: float = 60
    agent_minutes: float = 35
    review_minutes: float = 8
    max_rounds: int = 4            # số vòng agent tối đa (vòng đầu + nối tiếp)
    max_review_returns: int = 1    # số lần review được trả phát hiện về cho agent
    agent_model: str = ""
    review_model: str = ""
    prescan: List[str] = field(default_factory=lambda: [
        "kit surface", "kit st-scan --minutes 3", "kit authz-matrix --minutes 2", "kit lifecycle --minutes 3"])
    rerun_times: int = 2
    kit: bool = True               # False: chỉ một phiên agent, không quét sẵn, cổng, quét sau, review (điều kiện không kit)
    kickoff: str = ""              # ghi đè prompts/kickoff.md


class Pipeline:
    def __init__(self, cfg: Config, be):
        self.cfg, self.be = cfg, be
        self.t0 = time.time()
        self.out = Path(be.out_dir)
        self.out.mkdir(parents=True, exist_ok=True)

    def log(self, msg):
        with (self.out / "pipeline.log").open("a") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} [pipeline] {msg}\n")

    def left(self):
        return self.cfg.total_minutes - (time.time() - self.t0) / 60

    # ---- 0
    def prescan(self):
        for cmd in self.cfg.prescan:
            rc, text = self.be.sh(cmd)
            self.log(f"prescan `{cmd}` rc={rc}")
            if rc:
                (self.out / "prescan-errors.log").open("a").write(f"$ {cmd}\n{text[-2000:]}\n")
        # quét sẵn có thể làm service treo hoặc bẩn trạng thái: trả về sạch trước khi agent vào
        self.log(f"prescan: reset trước agent: {self.be.reset(warm=True)}")

    # ---- 1
    def agent_stage(self, extra=""):
        prompt = (self.cfg.kickoff or (HERE / "prompts" / "kickoff.md").read_text()) + extra
        resume = False
        for n in range(1, self.cfg.max_rounds + 1):
            m = min(self.cfg.agent_minutes, self.left() - self.cfg.review_minutes)
            if m < 2:
                self.log("hết giờ cho agent")
                return False
            self.be.agent(prompt, m, resume=resume, model=self.cfg.agent_model or None)
            rc, text = self.be.sh("kit done")
            self.log(f"agent vòng {n}: cổng rc={rc}")
            if rc == 0:
                return True
            prompt = (HERE / "prompts" / "continue.md").read_text().replace("{GATE}", text.strip())
            resume = True
        return False

    # ---- 2
    def postscan(self):
        """Chạy lại test của agent sau mỗi lần reset: test phải cho cùng kết quả (ổn định, tự chứa)."""
        runs = []
        for i in range(self.cfg.rerun_times):
            ok = self.be.reset(warm=True)
            rc, text = self.be.sh("kit test run --all", timeout=900)
            self.log(f"postscan lần {i + 1}: reset={ok} rc={rc}")
            runs.append(self._results(text))
        stable = {n for n in runs[0] if all(r.get(n) == runs[0][n] for r in runs[1:])} if runs else set()
        res = {"runs": runs, "unstable": sorted(set().union(*map(set, runs)) - stable) if runs else []}
        res["chains"] = self.chains()
        (self.out / "postscan.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
        return res

    def chains(self):
        """Tiền đề của test mỗi phát hiện (delta debugging). Lỗi ở đây không làm sập lượt."""
        tests = sorted({f["test"] for f in self._findings().values() if f.get("test")})
        if not tests:
            return {}
        try:
            import minimize
            res = minimize.analyze(self.be, tests)
        except Exception as e:  # noqa: BLE001
            self.log(f"chains lỗi: {e!r}")
            return {}
        self.log(f"chains: {sum(1 for r in res.values() if r['standalone'])}/{len(res)} test tự chứa")
        return res

    def feedback(self, res):
        """Lời nhắn cho agent: test không tự chứa hoặc không ổn định."""
        out = []
        for t, r in res.get("chains", {}).items():
            if not r["standalone"]:
                need = ", ".join(r["needs"]) if r["needs"] else "(chưa xác định: " + r["note"] + ")"
                out.append(f"- test `{t}` không cho cùng kết quả khi chạy riêng sau reset; tiền đề thiếu: {need}. "
                           "Viết lại thành kịch bản tự dựng tiền đề.")
        out += [f"- test `{t}` không ổn định giữa hai lần chạy lại." for t in res.get("unstable", [])]
        return out

    @staticmethod
    def _results(text):
        out = {}
        for line in text.splitlines():
            for tag in ("PASS", "FAIL"):
                if line.strip().startswith(tag):
                    # định dạng thật của `kit test run`: "PASS <tên>: status <n>"
                    out[line.strip()[len(tag):].strip().split(":")[0].strip()] = tag
        return out

    # ---- 3
    def review_stage(self):
        for k in range(self.cfg.max_review_returns + 1):
            if not self._findings():
                self.log("không có phát hiện, bỏ review")
                return True
            self.be.agent((HERE / "prompts" / "review.md").read_text(), self.cfg.review_minutes, fresh=True,
                          model=self.cfg.review_model or None)
            miss, back = self._review_state()
            self.log(f"review lần {k + 1}: thiếu phán quyết={len(miss)}, trả về={len(back)}")
            if not back:
                return not miss
            if k == self.cfg.max_review_returns or self.left() < 5:
                return False
            self.agent_stage("\n\nThe reviewer returned these findings for more work: " + ", ".join(back)
                             + ". Read /work/out/review.json for the reasons.")
            self.postscan()  # test mới/sửa của agent phải qua giai đoạn 2 trước lần review kế
        return False

    def _findings(self):
        f = self.out / "findings.jsonl"
        rows = {}
        if f.exists():
            for line in f.read_text(errors="replace").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                rows[r["id"]] = {**rows.get(r["id"], {}), **r}
        return rows

    def _review(self):
        f = self.out / "review.json"
        try:
            return {r["id"]: r for r in json.loads(f.read_text())}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def _review_state(self):
        rv = self._review()
        ids = list(self._findings())
        miss = [i for i in ids if rv.get(i, {}).get("verdict") not in ("accept", "reject", "return")]
        back = [i for i in ids if rv.get(i, {}).get("verdict") == "return"]
        return miss, back

    # ---- 4
    def report(self):
        rv, fs = self._review(), self._findings()
        try:
            chains = json.loads((self.out / "postscan.json").read_text()).get("chains", {})
        except (OSError, ValueError):
            chains = {}
        acc = [f for i, f in fs.items() if rv.get(i, {}).get("verdict") == "accept"]
        lines = ["# Báo cáo Mode 2", "", f"Phát hiện đã chấp nhận: {len(acc)} trên {len(fs)}.", ""]
        for f in acc:
            lines += [f"## {f['id']} {f['title']}", f"- Code: {f.get('code') or '-'}",
                      f"- Kỳ vọng ({f['expect_from']}): {f['quote']}", f"- Mong đợi: {f.get('expected')}",
                      f"- Quan sát: {f.get('observed')}", f"- Test: {f.get('test')}",
                      f"- Review: {rv[f['id']].get('reason', '')}"]
            ch = chains.get(f.get("test"))
            if ch and ch["needs"]:
                lines.append("- Chuỗi tối thiểu: " + " → ".join(ch["needs"] + [f["test"]]))
            lines.append("")
        rest = [f for i, f in fs.items() if rv.get(i, {}).get("verdict") != "accept"]
        if rest:
            lines += ["# Chưa được review chấp nhận (không tính vào số phát hiện)", ""]
            for f in rest:
                v = rv.get(f["id"], {})
                lines += [f"## {f['id']} {f['title']}", f"- Review: {v.get('verdict', 'chưa có')}: {v.get('reason', '')}",
                          f"- Đã xác minh bởi agent: {f.get('verified')}; test: {f.get('test')}",
                          f"- Quan sát: {f.get('observed')}", ""]
        (self.out / "report.md").write_text("\n".join(lines))
        self.log(f"report: {len(acc)} phát hiện")

    def run(self):
        if not self.cfg.kit:
            self.be.agent(self.cfg.kickoff, self.cfg.agent_minutes, model=self.cfg.agent_model or None)
            return {"agent_gate": None, "review_gate": None, "minutes": round((time.time() - self.t0) / 60, 1)}
        self.prescan()
        ok1 = self.agent_stage()
        post = self.postscan()
        fb = self.feedback(post)
        if fb and self.left() > self.cfg.review_minutes + 4:
            self.log(f"phản hồi giai đoạn 2 cho agent: {len(fb)} mục")
            ok1 = self.agent_stage("\n\nThe post-run check found problems with your tests:\n" + "\n".join(fb)
                                   + "\nFix them, then run `kit done`.") and ok1
            post = self.postscan()
        ok3 = self.review_stage()
        self.report()
        return {"agent_gate": ok1, "review_gate": ok3, "minutes": round((time.time() - self.t0) / 60, 1)}


def run(cfg, be):
    return Pipeline(cfg, be).run()
