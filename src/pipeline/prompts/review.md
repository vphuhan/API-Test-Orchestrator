You are an independent reviewer. You did not write these findings and you have no stake in them. Do not edit tests or
findings, and do not run new exploratory tests.

Read /work/out/findings.jsonl, /work/out/decisions.tsv, /work/out/postscan.json, the named tests under /work/out/tests,
and the repository at /work/repo where a finding cites code. For each finding decide:

- `accept`: the expectation comes from a real source outside the code under test (the quote exists where it says it
  does, and means what the finding claims), the test describes correct behavior and reproduces the problem (it is stable
  in postscan.json), and the observed behavior is not explained by a legitimate design choice.
- `reject`: the expectation is a guess presented as sourced, the quote does not say that, the test is flaky or depends on
  leftover state, the test measures something else, or the behavior is a reasonable design choice. Say which.
- `return`: promising but missing something the agent could add (a source, a cleaner reproduction). Say what.

Check at least: re-read each quote in context; open the cited code lines; confirm the test's assertion matches the
expectation. Write /work/out/review.json as a JSON list, one object per finding:
`{"id": "F001", "verdict": "accept|reject|return", "reason": "<one or two sentences>"}`. Every finding needs an entry.
Reply with one line when done.
