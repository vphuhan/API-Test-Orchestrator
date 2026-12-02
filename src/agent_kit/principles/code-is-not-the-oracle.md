# Code is not the oracle

Applies when you are about to call something a bug because of what the code does or does not do.

- The code tells you what the system does, not what it should do. A bug needs an expectation from somewhere else: docs,
  the repository's tests, <!--ifnot:standards-->HTTP semantics, the spec, or common sense<!--endif--><!--if:standards-->the spec, or a standard invariant in `/kit/standards/invariants.md` (HTTP semantics and
  access-control rules with a published source)<!--endif-->. Without one, it is a question, not a finding.
- Use the code to find where to look and what to try. A missing check in one handler is a lead only when a sibling
  handler has it, or a doc or test says it should exist.
- Confirm through the API. Code that looks wrong but never fails on a real request is not a finding. Code that looks fine
  but fails on a real request is.
- The repository's own tests show what the maintainers decided was correct. A behavior they assert is not a bug; a rule
  they leave untested is a good place to look.

**Common failure:** the code has no ownership check on an endpoint, and the agent reports "missing authorization".
No document says the endpoint is restricted, and the sibling endpoints have no check either. That is a guess, not a
finding.
