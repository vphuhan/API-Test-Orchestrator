# Cite the source

Applies when writing a requirement, recording a finding, or deciding pass or fail.

- Every requirement carries a verbatim quote: `SOURCED: docs/ticket.md#...`, `SOURCED: docs/brd/<file>#<section>: <quote>`,
  `SOURCED: spec <METHOD path>: <description>`. Quote in the document's own language.
- Behavior that follows only from common sense (one household must not see another household's data, bad input returns
  4xx, not 5xx) is `INFERRED: <reasoning>`. Never dress it up as `SOURCED`.
- Never use the server's current response as the expectation.
- Before relying on a quote, re-read it in context. Sharing a keyword does not mean sharing a meaning.

**Common failure:** the BRD says "users can rename a household", and the agent records "only the household owner can
rename it". The source says nothing about permissions. That is a question for the BA, not a requirement.
