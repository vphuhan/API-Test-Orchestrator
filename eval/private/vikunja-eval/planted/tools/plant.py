#!/usr/bin/env python3
"""Grader (02/12/2026): cài lỗi vào eval/cases/vikunja-eval/source. 0 token.

    python3 eval/private/vikunja-eval/planted/tools/plant.py write    # sinh patches/<id>.patch, cất source-clean, áp mọi patch
    python3 eval/private/vikunja-eval/planted/tools/plant.py revert   # trả source về bản gốc (từ source-clean)
    python3 eval/private/vikunja-eval/planted/tools/plant.py check    # patch -R --dry-run từng patch trên source hiện tại

Mỗi lỗi là một phép thay chuỗi trên bản gốc (EDITS). Patch của từng lỗi sinh riêng trên bản gốc, nên áp độc lập được.
Bỏ một lỗi: xóa khỏi EDITS (hoặc thêm id vào DROPPED) rồi chạy lại `write`.
"""
import difflib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SRC = ROOT / "eval/cases/vikunja-eval/source"
PL = ROOT / "eval/private/vikunja-eval/planted"
CLEAN = PL / "source-clean"
PATCHES = PL / "patches"
M = "pkg/models/"

DROPPED = set()

EDITS = [
    ("P01", M + "team_members_rights.go",
     'Where("user_id = ? AND team_id = ? AND admin = ?", a.GetID(), tm.TeamID, true).',
     'Where("user_id = ? AND team_id = ?", a.GetID(), tm.TeamID).'),
    ("P02", M + "project_users_rights.go",
     "\tl := Project{ID: lu.ProjectID}\n\treturn l.IsAdmin(s, a)\n",
     "\tl := Project{ID: lu.ProjectID}\n\treturn l.CanWrite(s, a)\n"),
    ("P03", M + "link_sharing_rights.go",
     "\t// Check if the user is admin when the link right is admin\n\tif share.Right == RightAdmin {\n"
     "\t\treturn l.IsAdmin(s, a)\n\t}\n\n\treturn l.CanWrite(s, a)\n",
     "\treturn l.CanWrite(s, a)\n"),
    ("P04", M + "task_assignees_rights.go",
     "\t\treturn false, err\n\t}\n\treturn project.CanUpdate(s, a)\n",
     "\t\treturn false, err\n\t}\n\tcan, _, err := project.CanRead(s, a)\n\treturn can, err\n"),
    ("P05", M + "teams.go",
     "\t\t\tcontinue\n\t\t}\n\t\tu.User.Email = \"\"\n\t\tteamMap[u.TeamID].Members",
     "\t\t\tcontinue\n\t\t}\n\t\tteamMap[u.TeamID].Members"),
    ("P06", M + "teams_rights.go",
     "\t\tWhere(\"team_id = ?\", t.ID).\n\t\tAnd(\"user_id = ?\", a.GetID()).\n\t\tGet(tm)\n",
     "\t\tWhere(\"team_id = ?\", t.ID).\n\t\tGet(tm)\n"),
    ("P07", M + "link_sharing.go",
     "\t\tWhere(builder.And(\n\t\t\tbuilder.Eq{\"project_id\": share.ProjectID},\n\t\t\tbuilder.Or(\n"
     "\t\t\t\tdb.ILIKE(\"hash\", search),\n\t\t\t\tdb.ILIKE(\"name\", search),\n\t\t\t),\n\t\t))\n",
     "\t\tWhere(builder.Or(\n\t\t\tbuilder.Eq{\"project_id\": share.ProjectID},\n"
     "\t\t\tdb.ILIKE(\"hash\", search),\n\t\t\tdb.ILIKE(\"name\", search),\n\t\t))\n"),
    ("P08", M + "project.go",
     "\t\t\tbuilder.Or(\n\t\t\t\tbuilder.Eq{\"tm2.user_id\": userID},\n",
     "\t\t\tbuilder.Or(\n\t\t\t\tbuilder.NotNull{\"tm2.user_id\"},\n"),
    ("P09", M + "saved_filters_rights.go",
     "\tsff := &SavedFilter{ID: sf.ID}\n\treturn sff.canDoFilter(s, auth)\n",
     "\tif _, is := auth.(*LinkSharing); is {\n"
     "\t\treturn false, ErrSavedFilterNotAvailableForLinkShare{LinkShareID: auth.GetID(), SavedFilterID: sf.ID}\n\t}\n"
     "\t_, err := getSavedFilterSimpleByID(s, sf.ID)\n\treturn err == nil, err\n"),
    ("P10", M + "label_rights.go",
     "\treturn l.isLabelOwner(s, a) // Only owners should be allowed to update a label\n",
     "\thas, _, err := l.hasAccessToLabel(s, a)\n\treturn has, err\n"),
    ("P11", M + "project_rights.go",
     "if is && !p.IsArchived && archivedErr.ProjectID == p.ID {",
     "if is && archivedErr.ProjectID == p.ID {"),
    ("P12", M + "tasks.go",
     "\t\t\tnewTask.EndDate = newTask.EndDate.Add(repeatDuration)\n\t\t}\n\t}\n\n\tnewTask.Done = false\n}\n",
     "\t\t\tnewTask.EndDate = newTask.EndDate.Add(repeatDuration)\n\t\t}\n\t}\n}\n"),
    ("P13", M + "tasks.go",
     "\t\tif taskCount >= bucket.Limit {\n",
     "\t\tif taskCount > bucket.Limit {\n"),
    ("P14", M + "label.go",
     "\t\t\t\"title\",\n\t\t\t\"description\",\n\t\t\t\"hex_color\",\n",
     "\t\t\t\"title\",\n\t\t\t\"hex_color\",\n"),
    ("P15", M + "label_task.go",
     "\t// Check if the label is already added\n\texists, err := s.Exist(&LabelTask{LabelID: lt.LabelID, TaskID: lt.TaskID})\n"
     "\tif err != nil {\n\t\treturn err\n\t}\n\tif exists {\n\t\treturn ErrLabelIsAlreadyOnTask{lt.LabelID, lt.TaskID}\n\t}\n\n"
     "\t// Insert it\n\t_, err = s.Insert(lt)\n",
     "\t// Insert it\n\t_, err = s.Insert(lt)\n"),
    ("P16", M + "tasks.go",
     "\t// If there is a bucket set, make sure they belong to the same project as the task\n"
     "\terr = checkBucketAndTaskBelongToSameProject(task, bucket)\n\tif err != nil {\n\t\treturn\n\t}\n",
     "\t// If there is a bucket set, make sure they belong to the same project as the task\n"
     "\tif originalTask != nil {\n\t\terr = checkBucketAndTaskBelongToSameProject(task, bucket)\n"
     "\t\tif err != nil {\n\t\t\treturn\n\t\t}\n\t}\n"),
    ("P17", M + "project.go",
     "\t// Check if the identifier is unique and not empty\n\tif project.Identifier != \"\" {\n",
     "\t// Check if the identifier is unique and not empty\n\tif project.Identifier != \"\" && project.ID == 0 {\n"),
    ("P18", M + "project_team.go",
     "func (tl *TeamProject) Update(s *xorm.Session, _ web.Auth) (err error) {\n\n"
     "\t// Check if the right is valid\n\tif err := tl.Right.isValid(); err != nil {\n\t\treturn err\n\t}\n\n",
     "func (tl *TeamProject) Update(s *xorm.Session, _ web.Auth) (err error) {\n\n"),
    ("P19", M + "kanban.go",
     'Limit int64 `xorm:"default 0" json:"limit" minimum:"0" valid:"range(0|9223372036854775807)"`',
     'Limit int64 `xorm:"default 0" json:"limit" minimum:"0"`'),
    ("P20", M + "saved_filters.go",
     'json:"title" valid:"required,runelength(1|250)" minLength:"1"',
     'json:"title" valid:"runelength(1|250)" minLength:"1"'),
    # P21 bản đầu (bỏ kiểm URL của webhook) cho 500 thay vì nhận dữ liệu: thay bằng tiêu đề bucket (02/12, xem README)
    ("P21", M + "kanban.go",
     'Title string `xorm:"text not null" valid:"required" minLength:"1" json:"title"`',
     'Title string `xorm:"text not null" minLength:"1" json:"title"`'),
    ("P22", M + "team_members.go",
     "\ttotal, err := s.Where(\"team_id = ?\", tm.TeamID).Count(&TeamMember{})\n\tif err != nil {\n\t\treturn\n\t}\n"
     "\tif total == 1 {\n",
     "\ttotal, err := s.Where(\"team_id = ? AND user_id != ?\", tm.TeamID, tm.UserID).Count(&TeamMember{})\n"
     "\tif err != nil {\n\t\treturn\n\t}\n\tif total == 0 {\n"),
    ("P23", M + "link_sharing.go",
     "\tif share.Password != \"\" {\n\t\tshare.SharingType = SharingTypeWithPassword\n"
     "\t\tshare.Password, err = user.HashPassword(share.Password)\n\t\tif err != nil {\n\t\t\treturn\n\t\t}\n"
     "\t} else {\n\t\tshare.SharingType = SharingTypeWithoutPassword\n\t}\n",
     "\tif share.Password != \"\" {\n\t\tshare.Password, err = user.HashPassword(share.Password)\n"
     "\t\tif err != nil {\n\t\t\treturn\n\t\t}\n\t}\n"
     "\tif share.SharingType == SharingTypeUnknown {\n\t\tshare.SharingType = SharingTypeWithoutPassword\n\t}\n"),
    ("P24", M + "project.go",
     'Identifier string `xorm:"varchar(10) null" json:"identifier" valid:"runelength(0|10)" minLength:"0" maxLength:"10"`',
     'Identifier string `xorm:"varchar(10) null" json:"identifier" minLength:"0" maxLength:"10"`'),
    ("P25", M + "error.go",
     "func (err ErrSavedFilterDoesNotExist) HTTPError() web.HTTPError {\n\treturn web.HTTPError{\n"
     "\t\tHTTPCode: http.StatusNotFound,\n",
     "func (err ErrSavedFilterDoesNotExist) HTTPError() web.HTTPError {\n\treturn web.HTTPError{\n"
     "\t\tHTTPCode: http.StatusPreconditionFailed,\n"),
]


def clean_text(rel):
    p = CLEAN / rel
    return p.read_text() if p.exists() else (SRC / rel).read_text()


def write():
    active = [e for e in EDITS if e[0] not in DROPPED]
    files = sorted({e[1] for e in EDITS})
    # cất bản gốc trước (lần đầu: source đang sạch)
    for rel in files:
        dst = CLEAN / rel
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SRC / rel, dst)
    PATCHES.mkdir(parents=True, exist_ok=True)
    for old in PATCHES.glob("*.patch"):
        old.unlink()
    cur = {rel: clean_text(rel) for rel in files}
    for pid, rel, a, b in active:
        base = clean_text(rel)
        n = base.count(a)
        if n != 1:
            raise SystemExit(f"{pid}: chuỗi gốc xuất hiện {n} lần trong {rel}")
        one = base.replace(a, b)
        diff = difflib.unified_diff(base.splitlines(True), one.splitlines(True), f"a/{rel}", f"b/{rel}")
        (PATCHES / f"{pid}.patch").write_text("".join(diff))
        if cur[rel].count(a) != 1:
            raise SystemExit(f"{pid}: chồng với lỗi khác trong {rel}")
        cur[rel] = cur[rel].replace(a, b)
    for rel in files:
        (SRC / rel).write_text(cur[rel])
    print(f"đã áp {len(active)} lỗi vào {len(files)} file; patch ở {PATCHES.relative_to(ROOT)}")


def revert():
    for p in CLEAN.rglob("*"):
        if p.is_file():
            shutil.copy2(p, SRC / p.relative_to(CLEAN))
    print("source đã về bản gốc")


def check():
    bad = 0
    for p in sorted(PATCHES.glob("*.patch")):
        r = subprocess.run(["patch", "-R", "--dry-run", "-p1", "-d", str(SRC), "-i", str(p)], capture_output=True, text=True)
        if r.returncode != 0:
            bad += 1
            print(p.stem, "KHÔNG đảo được:", r.stdout.strip()[:200])
    print(f"{len(list(PATCHES.glob('*.patch')))} patch, {bad} lỗi")


if __name__ == "__main__":
    {"write": write, "revert": revert, "check": check}[sys.argv[1]]()
