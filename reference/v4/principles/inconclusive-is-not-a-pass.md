# Inconclusive is not a pass

Applies when a requirement is blocked, results are mixed, or you are about to set the ticket verdict.

- Every requirement ends with exactly one of: pass, fail, `blocked` (could not test), `skipped` (not testable through the
  API), `question` (needs the BA).
- `blocked` and `question` never count as pass. If a requirement expressing the ticket's main intent is still `blocked`
  or `question`, the ticket is `chua_ket_luan` (inconclusive).
- Do not hide a bad result. A requirement that still fails after verification stays `fail`, even if it is the only one.
- A `dat` (pass) verdict must name which requirements express the main intent and which test showed each one passing.
