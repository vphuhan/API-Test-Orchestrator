# Technique: observing non-functional requirements

Use when the requirement is about response time, rate limits, page size, or display format.

1. Measure several times (at least 5). Record the median and the maximum. Never conclude from a single run.
2. Compare with the number in the source. No number in the source means `question`.
3. State the measurement conditions (data size, object count) in `note`, because results depend on the test environment.

Common failure: recording `fail` because of one slow run. The test environment is noisy; conclude only when the
difference is larger than the run-to-run spread.
