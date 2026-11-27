# Inconclusive is not a pass

Applies when you could not settle a hypothesis.

- Every hypothesis ends as exactly one of: `confirmed`, `rejected` (tested, behavior matches the expectation),
  `inconclusive` (could not test, with the reason).
- `inconclusive` never counts as `rejected`. A hypothesis you could not build a prerequisite for stays open and is
  listed in the report.
- Do not hide a bad result. A test that still fails after verification stays a finding.
