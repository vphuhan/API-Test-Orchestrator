"""Chuẩn bị nguồn đọc cho Analyst (docs/features/F30-analyze-handover.md mục 2.5). 0 token, chỉ thư viện chuẩn.

    python3 -m qadept prepare-docs <thư mục xuất> <thư mục đích>

HTML (xuất từ Confluence, wiki tĩnh) thành văn bản `.md` cùng tên; định dạng văn bản chép nguyên; nhị phân bỏ qua.
"""
import html
import re
import shutil
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

HTML_EXT = {".html", ".htm", ".xhtml"}
TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".json", ".jsonl", ".yaml", ".yml", ".csv", ".xml", ".adoc"}
SKIP_TAGS = {"script", "style", "nav", "noscript", "svg", "head", "template"}
BLOCK_TAGS = {"p", "div", "section", "article", "br", "tr", "li", "ul", "ol", "table", "pre", "blockquote",
              "h1", "h2", "h3", "h4", "h5", "h6", "dt", "dd", "header", "footer", "main", "hr", "figure"}
MAX_BYTES = 20_000_000


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
        elif not self.skip:
            if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                self.out.append("\n\n" + "#" * int(tag[1]) + " ")
            elif tag == "li":
                self.out.append("\n- ")
            elif tag in ("td", "th"):
                self.out.append(" | ")
            elif tag in BLOCK_TAGS:
                self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
        elif not self.skip and tag in BLOCK_TAGS:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(text):
    p = _Text()
    try:
        p.feed(text)
        p.close()
    except Exception:  # HTML hỏng: bỏ thẻ bằng regex
        return re.sub(r"<[^>]+>", " ", html.unescape(text))
    t = "".join(p.out)
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in t.splitlines()]
    out, blank = [], 0
    for ln in lines:
        blank = blank + 1 if not ln else 0
        if blank <= 1:
            out.append(ln)
    return "\n".join(out).strip() + "\n"


def prepare_docs(src, dest):
    """Trả Counter: html, html_has_md (bỏ vì có bản .md cùng tên), text, skipped (nhị phân hoặc quá lớn)."""
    src, dest = Path(src).resolve(), Path(dest).resolve()
    if not src.is_dir():
        raise ValueError(f"không có thư mục {src}")
    if dest == src or src in dest.parents:
        raise ValueError("thư mục đích phải nằm ngoài thư mục nguồn")
    n = Counter()
    for f in sorted(src.rglob("*")):
        if not f.is_file() or any(part.startswith(".") for part in f.relative_to(src).parts):
            continue
        ext = f.suffix.lower()
        rel = f.relative_to(src)
        if f.stat().st_size > MAX_BYTES:
            n["skipped"] += 1
        elif ext in HTML_EXT and any(f.with_suffix(x).exists() for x in (".md", ".markdown")):
            n["html_has_md"] += 1  # trang có sẵn bản Markdown gốc: dùng bản đó, không ghi đè
        elif ext in HTML_EXT:
            out = dest / rel.with_suffix(".md")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(html_to_text(f.read_text(errors="replace")))
            n["html"] += 1
        elif ext in TEXT_EXT:
            out = dest / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, out)
            n["text"] += 1
        else:
            n["skipped"] += 1
    return n


def stats(path):
    """(số file, byte, số file HTML) dưới path; bỏ thư mục ẩn như `.git`."""
    p = Path(path)
    files = size = htmls = 0
    for f in p.rglob("*"):
        if f.is_file() and not any(x.startswith(".") for x in f.relative_to(p).parts):
            files += 1
            size += f.stat().st_size
            htmls += f.suffix.lower() in HTML_EXT
    return files, size, htmls
