"""v3.4: file mẫu nhỏ cho request multipart (upload ảnh, import, khôi phục bản sao lưu). Lượt v33-max trên Mealie bỏ 18
kỳ vọng vì `kit test` chỉ gửi JSON. Không chứa nội dung riêng của service nào.

Cách ghi trong `--file trường=<mẫu>`: `@png`, `@jpg`, `@gif`, `@webp`, `@pdf`, `@zip`, `@json`, `@txt`, `@csv`, `@html`,
`@empty` (file rỗng), `@big` (2 MB), hoặc `@png:ten.png` để đặt tên file, hoặc `@/work/out/x.bin` (file có sẵn).
"""
import base64
import io
import json
import mimetypes
import zipfile
from pathlib import Path

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
JPG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABALDA4MChAODQ4SERATGCgaGBYWGDEjJR0oOjM9PDkzODdASFxOQERXRTc4UG1RV19iZ2hnPk1xeXBkeFxlZ2P/2wBDARESEhgVGC8aGi9jQjhCY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2P/wAARCAABAAEDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDFoooryz7w/9k=")
GIF = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
WEBP = base64.b64decode("UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoBAAEAAwA0JaQAA3AA/vuUAAA=")
PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 10 10]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")


def _zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("probe.txt", "probe\n")
        z.writestr("probe.json", json.dumps({"name": "probe"}))
    return buf.getvalue()


KINDS = {
    "png": ("probe.png", lambda: PNG, "image/png"),
    "jpg": ("probe.jpg", lambda: JPG, "image/jpeg"),
    "jpeg": ("probe.jpg", lambda: JPG, "image/jpeg"),
    "gif": ("probe.gif", lambda: GIF, "image/gif"),
    "webp": ("probe.webp", lambda: WEBP, "image/webp"),
    "pdf": ("probe.pdf", lambda: PDF, "application/pdf"),
    "zip": ("probe.zip", _zip, "application/zip"),
    "json": ("probe.json", lambda: json.dumps({"name": "probe"}).encode(), "application/json"),
    "txt": ("probe.txt", lambda: b"probe\n", "text/plain"),
    "csv": ("probe.csv", lambda: b"name,value\nprobe,1\n", "text/csv"),
    "html": ("probe.html", lambda: b"<html><body>probe</body></html>", "text/html"),
    "empty": ("empty.bin", lambda: b"", "application/octet-stream"),
    "big": ("big.bin", lambda: b"0" * (2 * 1024 * 1024), "application/octet-stream"),
}


def resolve(spec):
    """'@png' | '@png:ten.png' | '@/đường/dẫn' -> (tên file, bytes, mime)."""
    s = str(spec)
    if not s.startswith("@"):
        raise SystemExit(f"--file: giá trị phải bắt đầu bằng @ (ví dụ @png, @zip, @/work/out/x.bin), nhận '{s}'")
    s = s[1:]
    if s.startswith("/") or s.startswith("."):
        p = Path(s)
        if not p.is_file():
            raise SystemExit(f"--file: không có file {p}")
        return p.name, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    kind, _, name = s.partition(":")
    if kind.lower() not in KINDS:
        raise SystemExit(f"--file: mẫu '{kind}' không có; dùng một trong {', '.join(sorted(KINDS))} hoặc @/đường/dẫn")
    fname, mk, mime = KINDS[kind.lower()]
    return name or fname, mk(), mime


def request_kwargs(body=None, form=None, files=None):
    """kwargs cho requests: multipart khi có form/files (trường form dạng dict/list gửi chuỗi JSON), không thì JSON."""
    if form or files:
        data = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)) for k, v in (form or {}).items()}
        if isinstance(body, dict):  # body JSON đi kèm file: gửi thành các trường form
            data = {**{k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))
                       for k, v in body.items()}, **data}
        fl = {k: resolve(v) for k, v in (files or {}).items()}
        return {"data": data, "files": fl or None}
    return {"json": body} if body is not None else {}
