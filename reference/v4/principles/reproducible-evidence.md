# Reproducible evidence

Applies when you have a failing test, a 5xx, or a finding you are about to record.

- Every finding is tied to a `kit test` or `kit scenario` that can be rerun on a fresh database (it builds whatever it
  needs). The test describes correct behavior, so FAIL means the bug is
  still there.
- Rerun at least once before marking `--verified`. Two runs with different results are FLAKY, not a bug.
- Check that the test measures what you think: a 400 caused by a malformed payload does not prove the server enforces a
  business rule; an unexpected 401 or 404 may come from a harness reset (`/work/out/_harness-events.log`, `kit doctor`).
- A claim in a note is not evidence. Evidence is a test name, a request id, a response.
