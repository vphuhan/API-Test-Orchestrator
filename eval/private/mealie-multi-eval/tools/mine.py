"""Đếm commit sửa lỗi upstream áp được (chiều thuận) lên bản nền: lỗi có sẵn trên nền.
mine.py <repo> -> in thống kê, ghi danh sách vào out/<repo>.tsv (không in tiêu đề ra màn hình)."""
import re, subprocess as sp, sys, os, json
CFG = {
 "netbox":  dict(base="v4.2.1", ends=["v4.2.9", "v4.3.7"], keep=r"^netbox/", drop=r"/(tests|templates|static|forms|tables|migrations)/|/views\.py$|/ui/|\.html$",
                 strong=r"/api/|serializers|filtersets|/graphql/"),
 "mastodon":dict(base="v4.2.7", ends=["v4.2.29", "v4.3.8"], keep=r"^app/(controllers|serializers|models|services|lib|policies|validators|presenters)/", drop=r"^spec/|javascript",
                 strong=r"controllers/api/|serializers/rest/|policies/"),
 "nocodb":  dict(base="0.90.11", ends=["0.99.0", "0.99.1"], keep=r"^packages/nocodb/src/", drop=r"/(tests?|__tests__)/|\.spec\.|/gui|nc-gui",
                 strong=r"api|apis|controllers|meta/|services"),
 "podman":  dict(base="v4.4.0", ends=["v4.4.4", "v4.9.5"], keep=r"^(pkg|libpod)/", drop=r"_test\.go$|/test/|/docs/",
                 strong=r"^pkg/api/"),
 "flowable-engine": dict(base="flowable-6.7.2", ends=["flowable-6.8.1", "flowable-7.0.1"], keep=r"^modules/.*/src/main/", drop=r"/src/test/|-ui-|/static/",
                 strong=r"-rest/|/rest/"),
 "mealie":  dict(base="v3.0.0", ends=["v3.10.0", "v3.15.0", "v3.20.0"], keep=r"^mealie/", drop=r"/(tests?|alembic|migrations|static|frontend)/|/lang/|\.json$",
                 strong=r"mealie/routes/|mealie/schema/|mealie/services/|mealie/repos/|mealie/core/security"),
 "dolibarr":dict(base="20.0.4", ends=["origin/20.0", "origin/21.0"], keep=r"^htdocs/", drop=r"/langs/|/theme/|/js/|\.css|/tpl/|/test/|/install/",
                 strong=r"/api_[a-z_]+\.class\.php|^htdocs/api/"),
}
FIX = re.compile(r"(?i)\b(fix(e[sd])?|bug|error|500|wrong|incorrect|crash|exception|regression|broken|missing|invalid|not (work|return|allow)|should)\b")
NOFIX = re.compile(r"(?i)\b(typo|translation|i18n|docs?|readme|changelog|bump|deps?|dependabot|ci|lint|refactor|css|release|version)\b")
name = sys.argv[1]; c = CFG[name]
G = lambda *a, **k: sp.run(["git", "-C", name, *a], capture_output=True, text=True, **k)
tags = set(G("tag").stdout.split())
ends = [e for e in c["ends"] if G("rev-parse","--verify","-q",e).returncode==0]
if c["base"] not in tags: sys.exit(f"thiếu tag nền {c['base']}")
G("checkout", "-qf", c["base"])
seen, rows = set(), []
for end in ends:
    for line in G("log", "--no-merges", "--format=%H\t%s", f"{c['base']}..{end}").stdout.splitlines():
        h, s = line.split("\t", 1)
        if h in seen: continue
        seen.add(h)
        if not FIX.search(s) or NOFIX.search(s): continue
        files = [f for f in G("diff-tree", "--no-commit-id", "--name-only", "-r", h).stdout.split()
                 if re.search(c["keep"], f) and not re.search(c["drop"], f)]
        if not files: continue
        diff = G("diff", h + "^", h, "--", *files).stdout
        if not diff.strip(): continue
        nl = sum(1 for l in diff.splitlines() if l[:1] in "+-" and l[:3] not in ("+++", "---"))
        p = os.path.abspath(f"_mf_{name}.diff"); open(p, "w").write(diff)
        nat = sp.run(["git", "-C", name, "apply", "--check", p], capture_output=True).returncode == 0
        strong = any(re.search(c["strong"], f) for f in files)
        rows.append(dict(sha=h, subj=s, files=files, lines=nl, nat=nat, strong=strong))
os.makedirs("out", exist_ok=True)
with open(f"out/{name}.tsv", "w") as f:
    for r in rows: f.write(f"{r['sha']}\t{int(r['nat'])}\t{int(r['strong'])}\t{r['lines']}\t{r['subj']}\t{','.join(r['files'])}\n")
nat = [r for r in rows if r["nat"]]; small = [r for r in nat if r["lines"] <= 40]
print(json.dumps(dict(repo=name, base=c["base"], ends=ends, fix_commits=len(rows), nat=len(nat), nat_small=len(small),
                      nat_small_strong=sum(r["strong"] for r in small))))
