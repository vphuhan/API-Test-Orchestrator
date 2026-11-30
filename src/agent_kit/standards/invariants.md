# Standard invariants

Rules that hold for any HTTP API unless the project's own docs, spec or tests say otherwise. Each rule is taken from a
published, project-independent source kept verbatim in `/kit/standards/sources/`. Cite a rule by its code; quote the
source text exactly as given under **Quote**.

How to use them:
- A project source wins. When the docs, the spec or the repository's tests describe a different behavior (soft delete,
  a read that has side effects by design, a public object), the invariant does not apply. Look for such a source first.
- **Level** says how firm the rule is. `MUST` (RFC 2119 keyword): a violation is a defect. `DEF`: the behavior
  contradicts what the standard defines the method or status to mean; a defect when the effect is observed through the
  API. `SHOULD`: a defect of low severity, or a question for the product owner.
- Show the violation through the API (a request that breaks the rule and a read that shows it), never from code alone.

| Code | Rule | Level | Aspect | Source |
| --- | --- | --- | --- | --- |
| S01 | A GET (or HEAD) does not change server state | DEF | K5 | RFC 9110 9.2.1 |
| S02 | Repeating a PUT or DELETE has the same effect as sending it once | DEF | K5 | RFC 9110 9.2.2 |
| S03 | After a successful PUT, a GET returns the state that was sent | SHOULD | K5 | RFC 9110 9.3.4 |
| S04 | PATCH applies all of its changes or none of them | MUST | K5 | RFC 5789 2 |
| S05 | A request refused with 401 has not been applied | DEF | K3 | RFC 9110 15.5.2 |
| S06 | A request refused with 403 has not been fulfilled; 404 may hide an object instead | DEF | K3, K4 | RFC 9110 15.5.4 |
| S07 | A request refused with 409 or 422 has not been carried out | DEF | K5, K7 | RFC 9110 15.5.10, 15.5.21 |
| S08 | A 5xx means the server erred, whatever the input | DEF | K1, K2 | RFC 9110 15.6 |
| S09 | Every operation that takes an object id checks that the caller may act on that object | SHOULD | K4 | OWASP API1:2023 |
| S10 | A caller cannot read properties of an object it is not allowed to see | SHOULD | K3, K4 | OWASP API3:2023 |
| S11 | A caller can change only the properties it is allowed to update (no mass assignment) | SHOULD | K3 | OWASP API3:2023 |
| S12 | Functions are denied by default; each role reaches only the functions granted to it | SHOULD | K3 | OWASP API5:2023 |
| S13 | A deleted object cannot be used afterwards | DEF | K5, K6 | RESTler UseAfterFree |
| S14 | A failed creation leaves no object behind | DEF | K5 | RESTler LeakageRule |
| S15 | A child object cannot be reached through a parent it does not belong to | DEF | K4, K6 | RESTler ResourceHierarchy |
| S16 | A user cannot use objects of another user's namespace | DEF | K4 | RESTler NameSpaceRule |

## S01. GET does not change state
- **Source:** `rfc9110.txt`, section 9.2.1.
- **Quote:** "the client does not request, and does not expect, any state change on the origin server as a result of applying a safe method to a target resource" ... "the GET, HEAD, OPTIONS, and TRACE methods are defined to be safe"
- **Check:** read the object, call the GET under test, read again: the fields the GET could touch are unchanged.
- **Not a violation:** logs, counters such as "last viewed" when the docs describe them (the source allows side effects
  the client did not request).

## S02. PUT and DELETE are idempotent
- **Source:** `rfc9110.txt`, section 9.2.2.
- **Quote:** "the intended effect on the server of multiple identical requests with that method is the same as the effect for a single such request" ... "PUT, DELETE, and safe request methods are idempotent"
- **Check:** send the same PUT twice, the state after the second equals the state after the first; send DELETE twice,
  nothing else is removed. The status of the second response may differ (for example 404 after a DELETE).

## S03. A read after PUT shows what was sent
- **Source:** `rfc9110.txt`, section 9.3.4.
- **Quote:** "A successful PUT of a given representation would suggest that a subsequent GET on that same target resource will result in an equivalent representation being sent in a 200 (OK) response."
- **Check:** PUT, then GET: the fields sent have the values sent. Server-computed fields (timestamps, versions) are excluded.
- **Level:** SHOULD, because the source itself says "there is no guarantee that such a state change will be observable". A project rule (docs, tests) that the value is stored makes it a defect.

## S04. PATCH is atomic
- **Source:** `rfc5789.txt`, section 2.
- **Quote:** "The server MUST apply the entire set of changes atomically and never provide (e.g., in response to a GET during this operation) a partially modified representation. If the entire patch document cannot be successfully applied, then the server MUST NOT apply any of the changes."
- **Check:** PATCH with one valid and one invalid change; the request is refused and a read shows neither change.

## S05. 401 means not applied
- **Source:** `rfc9110.txt`, section 15.5.2.
- **Quote:** "the request has not been applied because it lacks valid authentication credentials for the target resource"
- **Check:** a write without valid credentials returns 401 and a read with a valid account shows no change.

## S06. 403 means not fulfilled; 404 may hide
- **Source:** `rfc9110.txt`, section 15.5.4.
- **Quote:** "the server understood the request but refuses to fulfill it" ... "An origin server that wishes to \"hide\" the current existence of a forbidden target resource MAY instead respond with a status code of 404 (Not Found)."
- **Check:** a refused write leaves the object unchanged. For access across scopes, 403 and 404 are both correct; only a
  2xx (or a changed object) is a violation.

## S07. 409 and 422 mean not carried out
- **Source:** `rfc9110.txt`, sections 15.5.10 and 15.5.21.
- **Quote:** "the request could not be completed due to a conflict with the current state of the target resource" ... "it was unable to process the contained instructions"
- **Check:** after a 409 or 422 on a write, a read shows the object as before and no new object exists.

## S08. 5xx means the server erred
- **Source:** `rfc9110.txt`, section 15.6.
- **Quote:** "the server is aware that it has erred or is incapable of performing the requested method"
- **Check:** any request, valid or not, that returns 5xx on rerun. A malformed request deserves a 4xx (section 15.5:
  "the client seems to have erred").

## S09. Object-level authorization on every id
- **Source:** `owasp-api1-2023.md`.
- **Quote:** "Every API endpoint that receives an ID of an object, and performs any action on the object, should implement object-level authorization checks. The checks should validate that the logged-in user has permissions to perform the requested action on the requested object."
- **Check:** create an object with one account, act on its id with an account of another scope or owner. Which accounts
  may act on it comes from the project (docs, roles in `service.md`, a sibling operation); the invariant only says the
  check must exist on every operation that takes the id.

## S10. No exposure of properties the caller may not see
- **Source:** `owasp-api3-2023.md`.
- **Quote:** "The API endpoint exposes properties of an object that are considered sensitive and should not be read by the user."
- **Check:** compare what one account can read about an object through each operation (list, detail, search, embedded
  in another object). A property hidden in one place and shown in another is a lead; which properties are sensitive
  comes from the project or is obvious (password hashes, tokens, other users' private data).

## S11. No mass assignment
- **Source:** `owasp-api3-2023.md`.
- **Quote:** "Allow changes only to the object's properties that should be updated by the client."
- **Check:** send a write that also sets a property the caller should not control (owner, role, scope, a server-computed
  field); read back: it is unchanged.

## S12. Function-level authorization, deny by default
- **Source:** `owasp-api5-2023.md`.
- **Quote:** "The enforcement mechanism(s) should deny all access by default, requiring explicit grants to specific roles for access to every function."
- **Check:** call an operation reserved to a higher role with a lower role; also try the same path with another method.

## S13. Use after delete
- **Source:** `restler-checkers.md`, UseAfterFreeChecker.
- **Quote:** "Detects that a deleted resource can still be accessed after deletion."
- **Check:** delete an object (2xx), then read, update or reference it: none of these succeed (2xx). RFC 9110 9.3.5
  allows the stored data to remain; a project that documents soft delete or restore is out of scope for this rule.

## S14. No leak after a failed creation
- **Source:** `restler-checkers.md`, LeakageRuleChecker.
- **Quote:** "Detects that a failed resource creation leaks data in subsequent requests."
- **Check:** a create that returns 4xx; list and search afterwards do not show the object.

## S15. Child through the right parent only
- **Source:** `restler-checkers.md`, ResourceHierarchyChecker.
- **Quote:** "Detects that a child resource can be accessed from a different parent resource."
- **Check:** for `/parents/{a}/children/{c}`, use the id of a child of `a` with another parent `b`; it is not found or refused.

## S16. Namespace isolation
- **Source:** `restler-checkers.md`, NameSpaceRuleChecker.
- **Quote:** "Detects that an unauthorized user can access service resources."
- **Check:** replay a request that uses an object created by one user with the credentials of another user who has no
  access to it.

## Not yet sourced
Relations from metamorphic testing of REST APIs (a narrower filter returns a subset; the pages of a list together hold
the whole list; sorting does not change the set) are used in research (Segura et al., IEEE TSE 2018) but no verbatim
text is kept here yet. Do not cite them as a standard source.
