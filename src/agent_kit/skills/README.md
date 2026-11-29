# Skills by aspect

One file per aspect (K3 to K8). Read the file of a unit's aspect before you settle that unit. Each skill lists when it
applies, how to set up accounts and data, the test cases, the oracle (what proves a bug), and the usual false
positives. Codes in brackets are the source: OWASP API Security Top 10 2023 (API1 to API10), OWASP ASVS 5.0 (V8 access
control, V2 business logic, V15 secure coding), OWASP WSTG (ATHZ, BUSL, APIT), CWE ids, RFC 9110. The research behind
them is in the framework repository (`research_notes/aspects/`), not in this container.

Rules that hold for every aspect:
- A bug needs an expectation from a source (docs, spec, the repository's tests, RFC). The code is not the oracle.
- After every write, refused or not, read the state back with an account that may read it. A refusal that still
  changed data is a bug; a 2xx that changed nothing is not proof of anything.
- 401, 403, 404, 405, 409, 422 can all be correct refusals (RFC 9110 allows 404 to hide existence). Report the state,
  not the status code.
- Build your own data with a unique marker per account, so the oracle is "is my marker where it must not be".
- Read first, write next, delete last, on objects created for the delete step.
