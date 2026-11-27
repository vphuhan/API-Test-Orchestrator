### Discovery: sweep a service against its documents

**You own the findings list. Every finding has a reproducing request and an expectation with a source, or is marked
"no source".** There is no ticket. The user's question: what bugs does this service have that a reader of the product
documents could find? (docs/04 section 9.2)

**Inputs:** `input/<spec>`, `input/service.md`, `input/accounts.json`, `input/docs/` (product documents). The harness
ran these before your session: `/work/out/surface.txt` (API map), `kit docs base`, `/work/out/object-graph.md` and
`/work/out/lifecycle.md` (object model, lifecycle anomalies), `/work/out/plan.json` (default plan over 8 aspects), and
requirements derived from the spec. The authorization matrix and probes (`/work/out/probes/`) run in the background
from the start.

**Splitting work:** document reading and testing can go to child sessions with `kit spawn`
(`/kit/v4/skills/delegate.md`). You keep the todo list, the log, and every conclusion. Children do their part and
report back.

**Steps** (copy into `/work/out/todo.md` before starting):

0. **B0 Service profile.** `cat /kit/v4/skills/service-profile.md`, `kit doctor`, write
   `/work/out/service-profile.md`. The feature map works at resource-group level, not per operation.
1. **B1 Turn documents into requirements.** `cat /kit/skills/v3/docs-discovery.md`, then read by part:
   `kit docs batch --part <stage>-<i>-of-<n>`, record requirements with `kit req add-json`, and read every page of the
   part (kit prints "Đây là trang cuối", meaning "this is the last page"). For long documents, give each of `n` child
   sessions one part. Principles `cite-the-source`, `ask-dont-guess`.
2. **B2 Review skipped document sections.** `kit docs skips --strong`: for each group of skipped sections with strong
   signals, re-read them (`kit docs show <section>`) and turn them into requirements if the skip reason does not hold.
   Finish with `kit docs coverage`.
3. **B3 System model.** Read `object-graph.md`, `lifecycle.md`, `probes/actiondiff.md`, `probes/partition.md`. Write
   `/work/out/domain-model.md` (entities and relations, lifecycles, invariants with reasoning, risky spots) and 6 to 10
   hypotheses with `kit hypothesis add --source "INFERRED: ..."` about what the spec does not say outright. Detailed
   procedure: `cat /kit/prompts/v34/modeler.md` (Vietnamese; `{STAGE}` there means your stage name).
4. **B4 Settle the plan.** `kit req stats`, `jq '.aspects | map_values(length)' /work/out/plan.json`. Edit `plan.json` if
   needed: drop an aspect that does not apply with a specific reason under `skipped`, add `MD-` hypotheses from B3.
   Prioritize sourced rules, valid input that gets rejected, permission inconsistencies, and state.
5. **B5 Test document requirements.** `kit req assign --part <stage>-<i>-of-<n>`, each requirement per
   `/kit/v4/skills/test-a-requirement.md`. With many requirements, split `n` parts across child sessions.
6. **B6 Test by aspect.** One pass per aspect in `plan.json`: `cat /kit/skills/v3/_common.md
   /kit/skills/v3/<aspect>.md` (Vietnamese), work through each plan item, `kit hypothesis add` before trying each
   hypothesis, then `kit hypothesis update`. As each item finishes, append one line to `/work/out/coverage.md` with
   `echo ... >>`: `- <aspect> <idea>: đã thử (<what, how many requests, result>)` when tried, or
   `- <aspect> <idea>: bỏ, vì <reason>` when dropped. Keep the Vietnamese markers `đã thử` and `bỏ, vì`; the gate parses
   them. Aspects are independent, so they can run in parallel child sessions.
7. **B7 Verify.** `cat /kit/prompts/v34/verifier.md` (Vietnamese) and do all three parts: findings in the log, 5xx groups
   no one recorded (`kit invariants --only I8`), and kit's automatic findings. Principle `reproducible-evidence`.
8. **B8 Gate.** `kit done --mode discovery`. `CHƯA XONG` means go back to the matching step. `XONG` means reply `DONE`.

**Running out of time:** when `kit time` shows under 3 minutes, stop at the current item, record its result and
coverage line, do the findings part of B7, then B8. Mark unfinished items `bỏ, vì hết giờ khi còn <n> phút` (dropped,
out of time with n minutes left).
