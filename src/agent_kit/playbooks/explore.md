### Explore: read the repository, find what is wrong, prove it through the API

**You own the findings list. Every finding is a request that reproduces, an expectation from a source that is not the
code under test, and (when you have it) the code location that explains it.** The user's question: what is wrong with
this service that a reader of its repository could find?

**Inputs:** see the router. You can read everything in `/work/repo` but cannot run it. All behavior is proven by calling
the running service.

**Steps** (copy into `/work/out/todo.md` before starting):

1. **B1 Profile the service.** `kit doctor`, read `input/service.md`, fetch the API spec from the service if it serves
   one, `kit surface`. Write what you learn to `/work/out/service-profile.md`: base URL, accounts and roles, what data
   exists.
2. **B2 Map the repository.** Find the route definitions (every endpoint, method, parameters), the data models and
   validators, the permission checks (roles, ownership, tenant or household scoping), the state transitions, the error
   handling, and the existing tests and docs. Write `/work/out/repo-map.md`: one section per area, each fact with
   `path:line`. If no API spec exists, the endpoint list from the routes is your spec; save it to
   `/work/out/endpoints.md`. For large repositories give each area to a subagent.
3. **B3 Mine expectations.** Expectations come from places that say what should happen: product docs, the repository's
   own tests (what they assert, and what they do not cover), comments and docstrings, error messages, HTTP semantics.
   Write them to `/work/out/expectations.md`, each with its quote and `path:line`. Principle `cite-the-source`.
4. **B4 Form hypotheses.** For each place where the code looks inconsistent with an expectation, or where no expectation
   is covered by a test, or where the same rule is enforced in one operation and missing in a sibling: one hypothesis
   (`/work/out/hypotheses.md`: rule, code location, expectation and its source, the request that would show it).
   Look especially for: a permission or scope check present in one handler and absent in a sibling; validation present
   on create but not update; an unhandled `None` or empty value; a limit or boundary off by one; a state transition with
   no guard; a query filter that ignores a parameter. Principle `code-is-not-the-oracle`.
5. **B5 Test the hypotheses.** Riskiest first. Each as a `kit test` (or `kit scenario` for multi-step), per
   `/kit/principles/reproducible-evidence.md`. Build prerequisites with `kit build`. Repeating shapes: principle
   `build-the-generator`. Mark each hypothesis confirmed, rejected, or inconclusive in `hypotheses.md`.
6. **B6 Sweep what the code did not suggest.** Deterministic tools find what reading misses: `kit authz-matrix`,
   `kit lifecycle`, `kit st-scan`, `kit invariants`. Settle each 5xx group and each failure group: a real bug, or
   dismissed with a reason.
7. **B7 Record findings.** `kit finding add` for each confirmed hypothesis and each real sweep result. `--expect-from`
   says where the expectation comes from; `--code` gives the location when you have one. Rerun each test once before
   `kit finding update <id> --verified`.
8. **B8 Gate.** `kit done`. `CHƯA XONG` means go back to the matching step. `XONG` means reply `DONE`.

**Running out of time:** when `kit time` shows under 3 minutes, stop at the current item, record its result, do B7, then
B8. Mark unfinished hypotheses `inconclusive: out of time`.
