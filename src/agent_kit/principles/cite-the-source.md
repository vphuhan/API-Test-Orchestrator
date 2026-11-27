# Cite the source

Applies when recording a finding or deciding pass or fail.

- Every expectation carries a verbatim quote and where it came from: `docs` (product documents), `tests` (an assertion in
  the repository's own tests), `rfc` (HTTP semantics), `spec` (the API spec), or `common-sense` (a short reason, for
  example one household must not see another household's data, bad input returns 4xx not 5xx).
- Quote in the source's own language. Give `path:line` for anything from the repository.
- Never use the server's current response as the expectation. Never use the code's current behavior as the expectation
  (see `code-is-not-the-oracle`).
- Before relying on a quote, re-read it in context. Sharing a keyword does not mean sharing a meaning.
- Do not dress `common-sense` up as `docs`.
