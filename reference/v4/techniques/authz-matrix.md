# Technique: authorization matrix

Use when the requirement is about who may do what: role, owner, member, data scope (household, organization, group).

1. Build a matrix of account × the requirement's operations × object (yours, a same-group peer's, another group's).
   Accounts and roles come from `input/accounts.json` and `input/service.md`. Add an unauthenticated column.
2. Allowed cells: `allow`, the operation succeeds. Forbidden cells: `deny`, 401 or 403 (or 404 if the source says
   existence is hidden), and the object is unchanged (read back with an account that has access).
3. Run only on the requirement's operations. In Scoped mode, never run the service-wide `kit authz-matrix` (principle
   `stay-in-scope`).
4. Generate with a script, one test per cell, named after the account: `<stage>-R0007-<account>-<operation>`.

Common failure: checking that an unprivileged account gets 403 on writes and forgetting reads. Leaking data through a
list or search is also a permission violation.
