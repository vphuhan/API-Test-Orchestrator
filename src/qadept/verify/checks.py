"""Phép kiểm của Verifier ngoài việc chạy lại (docs/features/F14-verifier-checks.md, docs/arch/09-quality.md tầng 2).

- `failure_status(result)`: status của bước FAIL (failure signature) trong một dòng results.jsonl của kit.
- `observed_statuses(text)`: các status HTTP mà finding nêu trong `observed`.
- `QuoteIndex`: tìm câu trích nguyên văn trong nguồn (input, docs chung, repo), sau khi chuẩn hóa.
- `code_ref(repo, ref)`: `đường_dẫn:dòng` có trỏ tới file và dòng có thật không.

Không có gì riêng của một service: chỉ dựa vào định dạng kết quả của kit và file văn bản.
"""
import re
from pathlib import Path

STATUS = re.compile(r"(?<![\w.])([1-5]\d\d)(?!\w|\.\d)")  # "500." cuối câu vẫn đọc; "1.500" thì không
MAX_BYTES = 2_000_000
STANDARDS_DIR = Path(__file__).resolve().parents[2] / "agent_kit" / "standards" / "sources"  # F43
MIN_FRAGMENT = 12
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".mypy_cache", ".pytest_cache"}
TEXT_EXT = {".md", ".rst", ".txt", ".adoc", ".html", ".htm", ".json", ".yaml", ".yml", ".py", ".ts", ".tsx", ".js",
            ".jsx", ".vue", ".go", ".java", ".kt", ".rb", ".php", ".cs", ".toml", ".ini", ".cfg", ".sql", ".feature"}
DOC_EXT = {".md", ".rst", ".txt", ".adoc", ".html", ".htm"}
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', " ": " ", "–": "-",
                        "—": "-"})
MARKUP = re.compile("[*_`#>|\\\\\"']+")  # ký tự đánh dấu Markdown và dấu nháy
SPACE = re.compile(r"\s+")
ELLIPSIS = re.compile(r"\.{3,}|…|\[\.\.\.\]")


def _status_failed(checks):
    """Có assertion về status bị FAIL không. Không có danh sách kiểm thì coi như có (không biết thì vẫn so)."""
    if not isinstance(checks, list) or not checks:
        return True
    return any(isinstance(c, dict) and c.get("ok") is False and "status" in str(c.get("expect", "")) for c in checks)


def failure_status(result):
    """Dòng kết quả của `kit test run` (có `response.status`) hoặc `kit scenario run` (có `steps`). Trả status của
    bước FAIL đầu tiên, hoặc None khi không có, hoặc khi bước đó FAIL vì assertion về body chứ không phải về status
    (ví dụ ghi bị từ chối bằng 404 nhưng đọc lại thấy dữ liệu đã đổi: status 200 của bước đọc không phải điều finding
    khẳng định)."""
    if not isinstance(result, dict):
        return None
    steps = result.get("steps")
    if isinstance(steps, list):
        for s in steps:
            if isinstance(s, dict) and s.get("ok") is False:
                return s.get("status") if _status_failed(s.get("checks")) else None
        return None
    resp = result.get("response")
    if not isinstance(resp, dict) or not _status_failed(result.get("checks")):
        return None
    return resp.get("status")


def observed_statuses(text):
    return {int(m) for m in STATUS.findall(text or "")}


def check_status(observed_text, rerun_statuses):
    """`ok` khi mọi lần chạy lại FAIL với một status mà finding đã nêu; `mismatch` khi có lần khác; `unchecked` khi
    `observed` không nêu status hoặc không đọc được status của lần chạy lại."""
    claimed = observed_statuses(observed_text)
    got = [s for s in rerun_statuses if s is not None]
    if not claimed or not got:
        return {"result": "unchecked", "claimed": sorted(claimed), "rerun": rerun_statuses}
    ok = all(s in claimed for s in got)
    return {"result": "ok" if ok else "mismatch", "claimed": sorted(claimed), "rerun": rerun_statuses}


def normalize(text):
    t = (text or "").translate(QUOTES).lower()
    t = MARKUP.sub(" ", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)  # liên kết Markdown: giữ chữ
    return SPACE.sub(" ", t).strip()


LOCATION_PREFIX = re.compile(r"^\s*(?:\w+\s+)?[\w./-]*/[\w.-]+\.\w+(?::\d+(?:-\d+)?)?\s*(?:[\w.]+\s*:)?\s*")
LABEL_PREFIX = re.compile(r"^\s*[A-Za-z_][\w.]*[_.][\w.]*\s*:\s*")  # nhãn kiểu `test_x:` hoặc `mod.func:` đứng đầu


def strip_location(quote):
    """Tester đôi khi chép cả vị trí vào câu trích (`tests/x.py test_y: '...'`): bỏ phần đường dẫn và nhãn đứng đầu."""
    q = quote or ""
    for rx in (LOCATION_PREFIX, LABEL_PREFIX):
        m = rx.match(q)
        if m and len(q) - m.end() >= MIN_FRAGMENT:
            q = q[m.end():]
    return q


def fragments(quote):
    """Câu trích có `...` thành các đoạn; đoạn ngắn hơn MIN_FRAGMENT bỏ qua (quá dễ khớp ngẫu nhiên)."""
    parts = [normalize(p).strip(" .,;:\"'()") for p in ELLIPSIS.split(quote or "")]
    return [p for p in parts if len(p) >= MIN_FRAGMENT]


class QuoteIndex:
    """Lập chỉ mục văn bản đã chuẩn hóa của các nguồn. `roots`: {nhóm: [thư mục hoặc file]}. Nhóm dùng để chọn nguồn
    theo `expect_from`: `docs` (input, docs chung, file tài liệu của repo), `tests` (repo), `spec` (spec)."""

    def __init__(self, input_dir=None, docs_dir=None, repo_dir=None, spec_path=None, standards_dir=None):
        self.input_dir, self.docs_dir, self.repo_dir = input_dir, docs_dir, repo_dir
        self.standards_dir = standards_dir or STANDARDS_DIR
        self.spec_path = spec_path
        self._cache = {}

    def _files(self, root, exts):
        root = Path(root)
        if root.is_file():
            yield root
            return
        if not root.is_dir():
            return
        for p in root.rglob("*"):
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            if p.is_file() and p.suffix.lower() in exts:
                try:
                    if p.stat().st_size <= MAX_BYTES:
                        yield p
                except OSError:
                    continue

    def _texts(self, group):
        if group in self._cache:
            return self._cache[group]
        files = []
        if group == "docs":
            for r in (self.input_dir, self.docs_dir):
                if r:
                    files += list(self._files(r, DOC_EXT | {".json", ".yaml", ".yml"}))
            if self.repo_dir:
                files += list(self._files(self.repo_dir, DOC_EXT))
        elif group == "tests":
            if self.repo_dir:
                files += list(self._files(self.repo_dir, TEXT_EXT))
        elif group == "standard":  # F43
            files += list(self._files(self.standards_dir, {".txt", ".md"}))
        elif group == "spec":
            for r in (self.spec_path, self.input_dir):
                if r:
                    files += list(self._files(r, {".json", ".yaml", ".yml"}))
        texts = []
        for f in dict.fromkeys(files):
            try:
                texts.append((f, normalize(f.read_text(errors="replace"))))
            except OSError:
                continue
        self._cache[group] = texts
        return texts

    def find(self, quote, expect_from):
        """Trả {"result": found|near|not_found|unchecked, "file": ...}. `near`: không có nguyên văn nhưng có đoạn gần
        giống (tỷ lệ token từ NEAR_RATIO, ví dụ chép lệch một từ); kèm `excerpt` là đoạn trong nguồn."""
        group = {"docs": "docs", "tests": "tests", "spec": "spec", "standard": "standard"}.get(expect_from)
        if group is None:
            return {"result": "unchecked", "reason": f"nguồn `{expect_from}` không kiểm nguyên văn được"}
        variants = [fragments(v) for v in dict.fromkeys([quote, strip_location(quote)])]  # bản gốc, rồi bỏ tiền tố vị trí
        variants = [v for v in variants if v]
        if not variants:
            return {"result": "unchecked", "reason": "câu trích quá ngắn"}
        groups = [group] + (["tests"] if group == "docs" else [])  # docs của dự án đôi khi nằm cạnh code
        if not any(self._texts(g) for g in groups):
            return {"result": "unchecked", "reason": f"không có file nguồn cho `{expect_from}`"}
        for frags in variants:
            for g in groups:
                for f, text in self._texts(g):
                    if all(fr in text for fr in frags):
                        return {"result": "found", "file": str(f)}
        best, frags = None, variants[-1]
        for g in groups:
            for f, text in self._texts(g):
                r = near_match(frags, text)
                if r and (best is None or r[0] > best[0]):
                    best = (r[0], f, r[1])
        if best and best[0] >= NEAR_RATIO:
            return {"result": "near", "file": str(best[1]), "ratio": round(best[0], 3), "excerpt": best[2]}
        return {"result": "not_found", "searched": groups}


NEAR_RATIO = 0.85
WORD = re.compile(r"\w+")
MAX_ANCHOR_HITS = 50


def _near_one(frag_tokens, tokens, index):
    """Tỷ lệ giống cao nhất giữa đoạn trích và một cửa sổ cùng độ dài trong văn bản. Tìm cửa sổ quanh các điểm neo
    (3 token đầu, giữa, cuối của đoạn trích) để không phải trượt qua cả văn bản."""
    import difflib
    n = len(frag_tokens)
    if n < 4:
        return 0.0, None
    best = (0.0, None)
    for off in sorted({0, max(0, n // 2 - 1), n - 3}):
        anchor = frag_tokens[off:off + 3]
        for pos in index.get(anchor[0], [])[:MAX_ANCHOR_HITS * 4]:
            if tokens[pos:pos + 3] != anchor:
                continue
            for delta in (-1, 0, 1):
                start = max(0, pos - off + delta)
                win = tokens[start:start + n]
                r = difflib.SequenceMatcher(None, frag_tokens, win, autojunk=False).ratio()
                if r > best[0]:
                    best = (r, " ".join(win))
    return best


def near_match(frags, text):
    """Mọi đoạn trích đều có cửa sổ gần giống trong `text`: trả (tỷ lệ nhỏ nhất, đoạn nguồn của đoạn đầu)."""
    tokens = WORD.findall(text)  # chỉ chữ và số: dấu câu dính vào từ không làm lệch so khớp
    index = {}
    for i, t in enumerate(tokens):
        index.setdefault(t, []).append(i)
    ratios, excerpt = [], None
    for fr in frags:
        r, win = _near_one(WORD.findall(fr), tokens, index)
        if r == 0:
            return None
        ratios.append(r)
        excerpt = excerpt or win
    return min(ratios), excerpt


CODE_REF = re.compile(r"^(?P<path>[^:]+):(?P<a>\d+)(?:-(?P<b>\d+))?$")


def code_ref(repo_dir, ref):
    """`đường_dẫn:dòng` hoặc `đường_dẫn:dòng-dòng`, tương đối với repo. Trả {"result": ok|missing|none|unchecked}."""
    if not ref:
        return {"result": "none"}
    if not repo_dir:
        return {"result": "unchecked", "reason": "không có repo"}
    m = CODE_REF.match(ref.strip())
    if not m:
        return {"result": "missing", "reason": "không đúng dạng path:dòng"}
    repo = Path(repo_dir).resolve()
    p = (repo / m["path"].lstrip("/")).resolve()
    if repo not in p.parents or not p.is_file():
        return {"result": "missing", "reason": "file không có trong repo"}
    try:
        n = sum(1 for _ in p.open(errors="replace"))
    except OSError:
        return {"result": "missing", "reason": "không đọc được file"}
    last = int(m["b"] or m["a"])
    if not 1 <= int(m["a"]) <= last <= n:
        return {"result": "missing", "reason": f"dòng ngoài file ({n} dòng)"}
    return {"result": "ok"}
