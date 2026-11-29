"""Analysis report HTML (F32 còn mở): Markdown sang HTML tự chứa."""
from qadept.report.mdhtml import md_to_html


def test_md_to_html():
    md = ("# Tiêu đề\n\nĐoạn có `code` và **đậm** <script>x</script>\n\n- một\n- hai\n\n| A | B |\n| --- | --- |\n"
          "| 1 | `x` |\n\n```\na < b\n```\n[ok](area-maps/x.md) [bad](javascript:alert(1))\n")
    h = md_to_html(md, "t")
    assert "<h1>Tiêu đề</h1>" in h and "<code>code</code>" in h and "<b>đậm</b>" in h
    assert "&lt;script&gt;" in h and h.count("<script") == 0
    assert "<li>hai</li>" in h and "<th>A</th>" in h and "<td><code>x</code></td>" in h
    assert "<pre>a &lt; b</pre>" in h and "href='area-maps/x.md'" in h and "javascript:" not in h.split("bad")[0][-40:]
    assert "href='javascript" not in h
