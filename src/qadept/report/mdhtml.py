"""Markdown của report thành trang HTML tự chứa (F32 còn mở: analysis report HTML). Chỉ phần Markdown mà report dùng:
tiêu đề, đoạn, danh sách, bảng, khối code, `code`, **đậm**, liên kết. Mọi chữ đều được escape."""
import html
import re

from .html import CSS

_INLINE = [(re.compile(r"`([^`]+)`"), r"<code>\1</code>"), (re.compile(r"\*\*([^*]+)\*\*"), r"<b>\1</b>")]
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_SAFE = re.compile(r"^(https?://[^'\"<>]+|[\w./#-]+)$")  # chỉ link http(s) hoặc đường dẫn tương đối


def _inline(text):
    t = html.escape(text, quote=True)
    for rx, rep in _INLINE:
        t = rx.sub(rep, t)
    return _LINK.sub(lambda m: f"<a href='{m.group(2)}'>{m.group(1)}</a>" if _SAFE.match(m.group(2))
                     else f"<a>{m.group(1)}</a>", t)


def _row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def md_to_html(md, title="Report"):
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre>" + html.escape("\n".join(lines[i + 1:j])) + "</pre>")
            i = j + 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", ln)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
        elif ln.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            head = _row(ln)
            body = []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                body.append(_row(lines[i]))
                i += 1
            out.append("<div class=tablewrap><table><thead><tr>" + "".join(f"<th>{_inline(h)}</th>" for h in head)
                       + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r)
                                                         + "</tr>" for r in body) + "</tbody></table></div>")
            continue
        elif re.match(r"^\s*[-*]\s+", ln):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i]))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            continue
        elif ln.strip():
            out.append(f"<p>{_inline(ln.strip())}</p>")
        i += 1
    return (f"<!doctype html><html lang=vi><head><meta charset=utf-8><meta name=viewport content='width=device-width,"
            f"initial-scale=1'><title>{html.escape(title)}</title><style>{CSS}</style></head><body><main>"
            + "\n".join(out) + "</main></body></html>")
