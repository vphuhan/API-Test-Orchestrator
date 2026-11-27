### Triage: sort a fuzzer's failures

**You own the verdict on every assigned failure group. Each one ends verified with a reproducing test, or dismissed
with a specific reason.** The user's question: of the failures the fuzzer returned, which are real bugs, which are
duplicates, and which can be dropped? (docs/04 section 9)

**Inputs:** `input/<spec>`, `input/service.md`, `input/accounts.json`, `input/docs/` if present. The harness ran these
before your session: Schemathesis over the whole API with real ids (`/work/out/st/*/`), the authorization matrix
(`/work/out/authz-matrix.json`), and `kit st-triage`, which grouped the failures into `/work/out/triage.json`. Each group
has an id (`T001`), an aspect, a priority, an example request, and `assigned: true` when you must settle it; the rest is
backlog.

**Splitting work:** groups of different aspects are independent, so they can go to child sessions, one aspect each
(`/kit/v4/skills/delegate.md`). You keep the todo list, the log, and every conclusion.

**Steps** (copy into `/work/out/todo.md` before starting):

0. **B0 Service profile.** `cat /kit/v4/skills/service-profile.md`, `kit doctor`, write `/work/out/service-profile.md`.
   The feature map covers the resources the assigned groups touch.
1. **B1 Read the groups.** `kit st-triage --stats`, then `kit st-triage --assigned <aspect>` for each aspect that has
   assigned groups. Note the families: many operations failing with the same message usually share one cause.
2. **B2 Investigate each assigned group**, highest priority first (5xx and authorization before the rest), one group at
   a time to the end: `cat /kit/v4/skills/investigate-failure-group.md`. Principles `reproducible-evidence`,
   `cite-the-source`.
3. **B3 Look past the groups.** For each cause you confirmed, try 2 or 3 sibling operations that the fuzzer did not
   flag (same path pattern, same field). A confirmed cause that reaches further is one finding listing every operation.
4. **B4 Backlog.** If time remains, take backlog groups (`assigned: false`) in priority order, same procedure.
5. **B5 Verify findings.** `cat /kit/v4/skills/verify-findings.md`. Then `kit invariants --only I8`: a 5xx group in the
   traffic that no finding covers needs a replay (`kit replay <request id>`) and either a finding or a coverage line
   `- I8 <METHOD> <path>: đã loại, vì <replay result and reason>`.
6. **B6 Gate.** `kit done --mode triage`. `CHƯA XONG` means go back to the matching step. `XONG` means reply `DONE`.

**Running out of time:** when `kit time` shows under 3 minutes, write the coverage line for the group in progress, do
the findings part of B5, then B6. Never leave an assigned group without a coverage line: write
`- triage <Txxx>: bỏ, vì hết giờ khi còn <n> phút` (dropped, out of time) so it is reported as untouched.
