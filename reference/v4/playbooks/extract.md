### Extract: build the shared requirement store from the product documents

**You own the store. Every requirement quotes the documents verbatim; every part of the documents is either extracted
or set aside with a reason.**

This is preparation work. Later sessions test single tickets and look up this store instead of re-reading every
document. Read only. Send no request to the service.

**Inputs:** every file under `input/docs/` (the product documents), `input/<spec>` (OpenAPI, to name operations).
Your stage name and spec file name are in the kickoff.

**Outputs:** `/work/out/requirements.jsonl` (written only through `kit req add-json`) and `/work/out/docs-index.md`.

**Steps** (copy into `/work/out/todo.md` before starting):

1. **B1 Survey.** `kit docs outline` lists every section with its signals. `kit docs pending` lists every unit still
   open. Decide what is not about API behavior at all (installation, deployment, contributing, release process,
   theming) and set those files aside whole: `kit docs mark <file|dir/> --all --skip "<specific reason>"`. Log each in
   `decisions.tsv`.
2. **B2 Split the work.** Over about 8 files, fan out: `cat /kit/v4/skills/delegate.md`. Give each child one part
   (`--part reader-<i>-of-<n>` for `kit docs pending`, names matching the child) and this playbook's B3 and B4 as the
   brief. At most 4 children. Keep one part for yourself.
3. **B3 Extract.** For each part: `kit docs show <file>` or `kit docs show <file>#<section>`, then record requirements
   with `kit req add-json <file>`. One requirement per constraint (who may do it, which values are allowed, what is
   stored, what is refused, what changes state). Each cites its units in `units` and a verbatim quote in `source`
   (format and quoting rules: `cat /kit/skills/v3/docs-explore.md`; the JSON field names are what matter). Use
   `status: question` with a `question` when the documents leave the expected outcome open. Name the operation from
   the spec when you can (`rg -n '<path keyword>' input/<spec>`). Principles `cite-the-source`, `ask-dont-guess`.
4. **B4 Set aside the rest.** Units with no rule observable through the API (narrative, examples already covered by a
   requirement, UI-only steps) are marked: `kit docs mark U0001 U0002 ... --skip "<reason>"`. A whole section may be
   marked only when none of its units is cited. Repeat `kit docs pending [--part <part>]` until it prints 0.
5. **B5 Merge duplicates.** `kit req list --max 400`. Two requirements with the same constraint from different pages
   stay as one: keep the clearer one and log the other id as a duplicate in `decisions.tsv`.
6. **B6 Index.** Build `/work/out/docs-index.md`: `cat /kit/v4/skills/docs-index.md`.
7. **B7 Gate.** `kit done --mode extract`. `CHƯA XONG` means go back to the matching step. `XONG` means reply `DONE`.

**Running out of time:** when `kit time` shows under 4 minutes, stop extracting, mark what is left with an honest
reason (`--skip "not read: out of time"`), and do B6 and B7.
