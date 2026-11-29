# Classic automated REST API testing tools (RESTler, Schemathesis, EvoMaster, Dredd) and lessons for an LLM-based API-testing department

Research date: 2026-11-28. Source dates are given where known. Budget: about 16 tool calls, so several areas are thin (see Gaps). Pact and Postman/Newman were not researched (no added insight found within budget).

## Key Question 0: How does each tool work, per dimension (a) model/dependencies, (b) what to test and coverage, (c) oracles, (d) state/cleanup/rate/destructive, (e) dedup/triage, (f) scale/resume, (g) benchmarks and weaknesses?

### Takeaway
All three main tools derive operations from OpenAPI and infer producer/consumer links by schema analysis; they differ in how they pick tests (grammar BFS vs property-based generation plus phases vs evolutionary search with code feedback). Their oracles are overwhelmingly generic (5xx, schema conformance, a few stateful and authorization properties). None encodes business rules. Independent evidence shows that on real APIs most tools often reach only a small share of endpoints with a 2xx response.

### Cited Findings

**RESTler (Microsoft Research, ICSE 2019; arXiv 2018 version and later repo docs)**
- (a) Reads a Swagger/OpenAPI spec and builds a fuzzing grammar recording each request type's dependencies on others; producer/consumer ordering means a request consuming an `id` must follow one that produces it — [RESTler arXiv 1806.09739 (ar5iv)](https://ar5iv.labs.arxiv.org/html/1806.09739); [MSR RESTler page](https://www.microsoft.com/en-us/research/publication/restler-stateful-rest-api-fuzzing)
- (b) Search strategies in the 2018 paper: BFS (full grammar coverage per sequence length), BFS-Fast (covers every request type with fewer sequences, goes deeper faster), RandomWalk (deepest, no full coverage). Coverage is tracked at the level of grammar/request-type and sequence length, not code — [ar5iv 1806.09739](https://ar5iv.labs.arxiv.org/html/1806.09739)
- (b) Dynamic feedback: it learns from responses and discards sequences that get 400 or 500 errors to prune the search space; on a planted-bug service both dependency inference and dynamic feedback were needed to find the bug efficiently — [ar5iv 1806.09739](https://ar5iv.labs.arxiv.org/html/1806.09739)
- (b) CLI workflow described by a third-party summary: compile, test, fuzz-lean (each endpoint+method once with default checkers), fuzz — [Tessl skill page, secondary source](https://tessl.io/registry/testland/restler-fuzzing)
- (c) Original oracle: HTTP 500 only. The paper itself states it misses vulnerabilities such as information exposure — [ar5iv 1806.09739](https://ar5iv.labs.arxiv.org/html/1806.09739)
- (c) Current checkers (repo docs): UseAfterFree (20x on a resource after a DELETE is a bug), NameSpaceRule (replay as another user, default OFF), ResourceHierarchy (child accessible through a different parent), LeakageRule (access to a resource whose creation failed with 4xx), InvalidDynamicObject (swap consumed IDs for invalid values), PayloadBody (fuzz bodies, FSE'20), Examples (send each example; 5xx recorded), InvalidValues (experimental; 5xx reported). Custom checkers can be added via settings `custom_checkers`; checkers are on by default during fuzzing and off in `test` mode — [RESTler Checkers.md](https://raw.githubusercontent.com/microsoft/restler-fuzzer/main/docs/user-guide/Checkers.md)
- (d) Checker doc says nothing about destructive operations or production use; a fetch-tool summary inferred that default-on checkers could mutate live data (inference, not stated in doc) — [Checkers.md](https://raw.githubusercontent.com/microsoft/restler-fuzzer/main/docs/user-guide/Checkers.md). Auth support in the 2018 paper: token-based only, no web-UI flows or redirects — [ar5iv 1806.09739](https://ar5iv.labs.arxiv.org/html/1806.09739)
- (e) Bug bucketing: bugs grouped by request-sequence suffix so duplicates share one bucket — [ar5iv 1806.09739](https://ar5iv.labs.arxiv.org/html/1806.09739)
- (g) On GitLab found input-validation, concurrency and error-handling bugs, some with possible security impact — [ar5iv 1806.09739](https://ar5iv.labs.arxiv.org/html/1806.09739)

**Schemathesis (open source, Python, Hypothesis-based; docs "stable/latest", read Nov 2026)**
- (a) Infers producer/consumer from the schema (e.g. POST /users creates ids that GET /users/{id} needs) and orders producers first; also manual OpenAPI links, "inferred links" (schema analysis), and "learned links" taken from `Location` headers and same-host URLs in successful JSON bodies during earlier phases — [Adaptive testing](https://schemathesis.readthedocs.io/en/stable/explanations/adaptive-testing/); [Stateful explanation](https://schemathesis.readthedocs.io/en/stable/explanations/stateful/)
- (a) Link values are applied only with some probability, otherwise generated values are kept, so random ids deliberately test nonexistent-resource handling; regex extraction with one capture group is supported — [Stateful explanation](https://schemathesis.readthedocs.io/en/stable/explanations/stateful/)
- (b) Phases: Examples, Coverage, Fuzzing, Stateful (last, default on); stateful is built on Hypothesis rule-based state machines; `max-examples` also limits the number of generated sequences; a shared resource pool carries real ids across phases — [Stateful guide](https://schemathesis.readthedocs.io/en/latest/guides/stateful-testing/); [Stateful explanation](https://schemathesis.readthedocs.io/en/stable/explanations/stateful/)
- (b) Coverage in the CLI is reported as exercised links and operations/phases; no code coverage in black-box mode (not stated explicitly in docs; see Gaps)
- (c) Checks (all default except `max_response_time`): `not_a_server_error`, `status_code_conformance`, `content_type_conformance`, `response_headers_conformance`, `response_schema_conformance`, `negative_data_rejection` (invalid input accepted), `positive_data_acceptance` (valid input rejected), `missing_required_header`, `unsupported_method` (undeclared method should give 405), `allow_header_conformance`, `ignored_auth` (accepts missing/invalid credentials), `object_level_authorization` (BOLA; needs at least two configured peers). Stateful-only: `use_after_free` (still accessible after DELETE) and `ensure_resource_availability` (404 right after successful POST). Findings carry codes ST101..ST402 — [Checks reference](https://schemathesis.readthedocs.io/en/stable/reference/checks/)
- (d) Stateful phase creates, updates and deletes real data; docs say to use a disposable environment. No cleanup feature. Docs pages read do not cover rate limits or parallel workers — [Stateful explanation](https://schemathesis.readthedocs.io/en/stable/explanations/stateful/)
- (d) After a successful DELETE the id is marked gone in the pool and made less likely to be reused — [Adaptive testing](https://schemathesis.readthedocs.io/en/stable/explanations/adaptive-testing/)
- (e) The pages read do not describe failure deduplication (but finding codes give a per-category key) — [Adaptive testing](https://schemathesis.readthedocs.io/en/stable/explanations/adaptive-testing/)

**EvoMaster (Arcuri et al., search-based; white-box on JVM/others, black-box for any API)**
- (a/b) White-box mode uses the MIO evolutionary algorithm; fitness combines line coverage, branch coverage, HTTP status coverage and detected faults. Advanced heuristics (SQL data generation, etc.) were evaluated on 14 JVM REST APIs from EMB plus one industrial API; EMB is succeeded by the Web Fuzzing Dataset — [Core/summary search result set](https://arxiv.org/pdf/2309.08360); [Web Fuzzing Commons paper](https://arxiv.org/pdf/2509.01612)
- (c) Oracles: HTTP 500, schema-vs-response mismatch, plus an HTTP-oracle family (`httpOracles`, `statusOracles`, `schemaOracles` all default true), WFC fault codes that can be individually disabled (`disabledOracleCodes`), experimental oracles behind `useExperimentalOracles`. Security phase (default on): SQLi (time-based, baseline 2000 ms then injected 5000 ms sleep), SSRF, XSS; capped at 10% of the main budget — [EvoMaster options](https://github.com/WebFuzzing/EvoMaster/blob/master/docs/options.md)
- (d) `ratePerMinute` (default unlimited), `defaultDelayInSecondsFor429` (10 s), `tcpTimeoutMs` (30000). `blackBoxCleanUp` (default true) adds DELETE after successful POST/PUT on a best-effort basis; docs say state restoration is not guaranteed. White-box mode resets the database via the driver (`employSmartDbClean`) — [EvoMaster options](https://github.com/WebFuzzing/EvoMaster/blob/master/docs/options.md)
- (e) A fault is identified by (fault category code, endpoint, optional context). In white-box the context is the last executed line in business logic; the paper says standardizing context strategies is premature. Generated test suites are split per fault (`testSuiteSplitType=FAULTS`), with `executiveSummary` giving one example per category — [Web Fuzzing Commons paper](https://arxiv.org/pdf/2509.01612); [EvoMaster options](https://github.com/WebFuzzing/EvoMaster/blob/master/docs/options.md)
- (e) Test minimization on by default (`minimize`, timeout 5 min, tolerated loss 20% of targets) — [EvoMaster options](https://github.com/WebFuzzing/EvoMaster/blob/master/docs/options.md)
- (f) The options doc has no resume option and no explicit parallel-execution option (only threads for the external-request harvester and LLM calls) — [EvoMaster options](https://github.com/WebFuzzing/EvoMaster/blob/master/docs/options.md). Emits executable regression tests; in one study about 20% of about 54,600 generated tests failed on re-run, mostly from time-dependent assertions and test-order dependencies — [WFC paper](https://arxiv.org/html/2509.01612v1)

**Dredd (API Blueprint / OpenAPI 2 contract tester)**
- Builds one transaction per documented request/response, runs them in fixed document order with hooks (`beforeAll`, `beforeEach`, `before`, validation, `after`, `afterEach`, `afterAll`); state between transactions is only what hooks carry — [Dredd how it works](https://dredd.org/en/latest/how-it-works.html)
- Oracle: documented headers present, JSON body structure validated against a JSON Schema, non-JSON bodies compared as exact text; hooks can add custom expectations. OpenAPI 2: only 2xx responses are tested by default; needs sample values for URI parameters or the run stops — [Dredd how it works](https://dredd.org/en/latest/how-it-works.html)
- Lesson-relevant: hooks are the escape hatch where humans put business assertions and setup/teardown; Dredd has no discovery of dependencies — same source.

**Benchmarks**
- Web Fuzzing Commons study (arXiv 2509.01612, 2025; authors include EvoMaster and Schemathesis maintainers): 6 fuzzers, 36 APIs, 1 hour each, 10 repetitions (2,160 runs). Mean share of endpoints with a 2xx: EvoMaster 57.2%, RESTler 23.6%, Schemathesis 17.8%, ARAT-RL 13.8%, LLamaRestTest 12.9%, EmRest 5.6%. Endpoints with an HTTP 500: EvoMaster 11.0, Schemathesis 2.7, LLamaRestTest 1.8, ARAT-RL 1.8, RESTler 1.0, EmRest 0.8. JaCoCo line coverage: no fuzzing 15.1%, EvoMaster 45.5%, RESTler 27.6%, Schemathesis 25.9%. EvoMaster ran in black-box mode — [WFC paper HTML](https://arxiv.org/html/2509.01612v1)
- Same study caveats: authors built EvoMaster; only EvoMaster supports the WFC auth format so others ran without credentials; a cherry-picked subset of 6 APIs changed the ranking (Schemathesis best there); most non-EvoMaster tools crashed or made no calls on many APIs (schema errors, wrong basePath/servers prefix handling, no auth support) — [WFC paper HTML](https://arxiv.org/html/2509.01612v1)
- Healthcare IoT regression study (arXiv 2410.12547, 2024): RESTest, EvoMaster, Schemathesis, RESTler, RestTestGen on 17 APIs / 120 endpoints; EvoMaster tests produced most failures; coverage about 82-84% across tools — [arXiv 2410.12547](https://arxiv.org/html/2410.12547v2)
- Fault-injection paper (arXiv 2607.12101): picks EvoMaster, RESTler, Schemathesis as strongest earlier-ranked tools for evaluating black-box effectiveness on injected spec faults (results not read) — [arXiv 2607.12101](https://arxiv.org/pdf/2607.12101)
- Earlier baseline: "Open Problems in Fuzzing RESTful APIs: A Comparison of Tools", seven fuzzers (arXiv 2205.05325; results not read here) — [arXiv 2205.05325](https://arxiv.org/pdf/2205.05325)

### Inferences
- Tools differ mainly on dependency discovery depth (RESTler grammar, Schemathesis links plus learned links, EvoMaster search plus SQL/white-box) but converge on the same weak oracle set, so oracle breadth is the main gap an LLM can fill.
- Most reported "faults" in benchmarks are 5xx, which are crash-like and are a poor proxy for logic correctness; the benchmark literature itself flags this narrowness.
- Fault identity = (code, endpoint, context) is a simple, reusable dedup key; RESTler's sequence-suffix bucketing is a second one.

### Gaps
- Not verified from primary source this session: RESTler's dynamic-object/garbage-collector cleanup, Pythia coverage feedback, RESTler parallelism, and the ICSE 2019 and ICST 2020 numbers (PDF fetch returned binary). Only the 2018 arXiv version was read.
- Schemathesis rate-limit, parallel worker (`--workers`), dedup and resume behavior not found on pages read.
- EvoMaster paper-level details on MIO, mutation and resource-dependency handling were not read in full; only options docs.
- Pact-style and Postman/Newman not researched.
- Whether numbers in WFC paper are fully reproducible by independent parties: no independent confirmation found.

## Key Question 1: What do these tools miss that an LLM Analyst reading docs/BRD could catch (business rules)?

### Takeaway
The tools check generic, spec-derivable properties (crash, schema, status-code, a handful of authorization/lifecycle invariants). Anything whose expected behavior is stated only in prose or a BRD (value rules, state machines, role permissions, cross-field and cross-resource constraints, side effects) has no oracle in them, so they cannot report it.

### Cited Findings
- RESTler's original oracle is 500-only and the authors say it misses vulnerabilities like information exposure — [ar5iv 1806.09739](https://ar5iv.labs.arxiv.org/html/1806.09739)
- Many tool comparisons count only HTTP 500 responses, which the WFC authors call a limited view of fault detection; they also note self-reported faults can be wrong and need external measures — [WFC paper](https://arxiv.org/html/2509.01612v1)
- Schemathesis' checks are all spec-conformance or generic security (listed above); `positive_data_acceptance` and `negative_data_rejection` depend on the schema's constraints being complete and correct — [Checks reference](https://schemathesis.readthedocs.io/en/stable/reference/checks/)
- Dredd validates only documented status and structure; non-JSON bodies must match exactly, and OpenAPI 2 default tests only 2xx — [Dredd](https://dredd.org/en/latest/how-it-works.html)
- Even the best tool (EvoMaster black-box) gets a 2xx on only 57% of endpoints on average; the others 6-24%, so deep, valid-state business flows are often never reached — [WFC paper](https://arxiv.org/html/2509.01612v1)
- Schemathesis' stateful links come from the schema or observed Location headers; relationships expressed only in prose need manual links — [Stateful explanation](https://schemathesis.readthedocs.io/en/stable/explanations/stateful/)

### Inferences
- Business-rule classes an Analyst can supply that no tool oracle covers: value/format rules not in the schema (e.g. totals, ranges, uniqueness); state-machine transitions (allowed/forbidden status changes); role/permission matrices beyond BOLA; cross-resource invariants (counts, balances, referential rules); idempotency and side effects (emails, audit rows, counters); pagination/filter/sort semantics; error-message contracts; time-based rules.
- Tools can produce reachability (valid-state sequences) cheaply, while the LLM supplies the expected result; combining them is complementary rather than competing.
- The "positive_data_acceptance" family shows the tools trust the schema; an Analyst can find where schema and documentation disagree (spec drift), which tools cannot.

### Gaps
- No published benchmark found that measures business-logic bug detection by these tools specifically. The claim that they miss them is an inference from their oracle sets, not a measured result.
- Did not research LLM-based tools (LLamaRestTest, etc.) beyond their appearance in the benchmark table.

## Key Question 2: Which oracles and dependency-inference techniques could a code Scanner/Verifier reuse?

### Takeaway
Reuse: the stateful lifecycle and authorization oracles (use-after-free, resource availability after create, hierarchy, leakage, ignored auth, BOLA), schema/status/header conformance, negative/positive data acceptance, and link/producer-consumer inference with a shared resource pool. These are deterministic and cheap, so they fit a code Scanner/Verifier and can pre-fill evidence for LLM work units.

### Cited Findings
- Deterministic oracles with explicit pass/fail rules: RESTler UseAfterFree (20x after delete), ResourceHierarchy, LeakageRule, NameSpaceRule — [Checkers.md](https://raw.githubusercontent.com/microsoft/restler-fuzzer/main/docs/user-guide/Checkers.md); Schemathesis `use_after_free` ST301, `ensure_resource_availability` ST302, `ignored_auth` ST401, `object_level_authorization` ST402, `unsupported_method` ST204, `missing_required_header` ST203 — [Checks reference](https://schemathesis.readthedocs.io/en/stable/reference/checks/)
- Stable finding codes (ST1xx response, ST2xx input handling, ST3xx stateful, ST4xx auth) — [Checks reference](https://schemathesis.readthedocs.io/en/stable/reference/checks/); WFC fault codes (900-999 reserved for experimental) with identity (code, endpoint, context) — [WFC paper](https://arxiv.org/html/2509.01612v1)
- Dependency inference: RESTler static producer/consumer analysis and dynamic pruning of sequences giving 400/500; Schemathesis inferred plus learned links (Location header, same-host URLs in 2xx JSON), resource pool marking deleted ids — sources above.
- Custom checkers extension point in RESTler (`custom_checkers`) is a precedent for plugin Verifiers — [Checkers.md](https://raw.githubusercontent.com/microsoft/restler-fuzzer/main/docs/user-guide/Checkers.md)
- EvoMaster time-based SQLi oracle (baseline latency vs injected sleep) is a concrete parameterised detector — [EvoMaster options](https://github.com/WebFuzzing/EvoMaster/blob/master/docs/options.md)
- Dredd's hook lifecycle (before/after per transaction, beforeAll/afterAll) maps to setup/teardown per work unit — [Dredd](https://dredd.org/en/latest/how-it-works.html)

### Inferences
- A Scanner can run the generic oracle set once per (operation, aspect) and attach results as evidence; an LLM Tester then only designs business-specific cases.
- Dependency graph (producer, consumer, parent/child path, delete ops) can become a first-class table in the ledger, populated by code from the spec and enriched by observed Location/id flows; the LLM Analyst adds prose-only links.
- Finding dedup key: (oracle code, operation, normalized context such as response status or schema path) with RESTler-style sequence-suffix bucketing as a secondary key; this fits an append-only ledger.
- Oracles depend on a correct spec; the Verifier should flag "spec says X, doc says Y" as a finding class instead of silently trusting the schema.

### Gaps
- Exact algorithms for RESTler's dynamic-object extraction and Schemathesis' link inference heuristics (name matching, etc.) were not read at source-code level.
- License/integration cost of embedding these tools versus reimplementing oracles was not examined.

## Key Question 3: How do the tools classify dangerous operations and avoid damaging live environments?

### Takeaway
They mostly do not. Documentation tells users to run against disposable or test environments; mitigation is limited to default-off risky checkers (RESTler NameSpaceRule), rate caps, best-effort DELETE cleanup (EvoMaster black-box), and white-box DB reset. No tool classifies operations by blast radius automatically from the found sources.

### Cited Findings
- Schemathesis: stateful phase creates, updates and deletes real data; docs advise a disposable environment; no cleanup feature — [Stateful explanation](https://schemathesis.readthedocs.io/en/stable/explanations/stateful/)
- RESTler checker doc is silent on destructive operations or production use; default-on checkers can send mutated and use-after-delete requests; only NameSpaceRule is default off and must be used with authorized accounts (the last point is the fetch tool's inference, not doc text) — [Checkers.md](https://raw.githubusercontent.com/microsoft/restler-fuzzer/main/docs/user-guide/Checkers.md)
- RESTler selection control: `--enable_checkers` / `--disable_checkers`, per-checker settings in the settings file — same source.
- EvoMaster: `ratePerMinute`, 429 back-off (`defaultDelayInSecondsFor429`), `blackBoxCleanUp` (heuristic DELETE after POST/PUT), security phase budget capped at 10% (`extraPhaseBudgetPercentage`), and white-box DB cleaning — [EvoMaster options](https://github.com/WebFuzzing/EvoMaster/blob/master/docs/options.md)
- WFC authors note online APIs have rate limits, change without notice, and hurt repeatability, so benchmarks use locally deployed APIs — [WFC paper](https://arxiv.org/html/2509.01612v1)
- Dredd: test output may contain sensitive data and the Apiary reporter uploads the API description and full results (results stored unencrypted), so sanitize before reporting — [Dredd](https://dredd.org/en/latest/how-it-works.html)

### Inferences
- The department's proxy that classifies operations (read-only, create, update, delete, bulk/irreversible, side-effecting) addresses a gap none of the tools fill; a method-based default (GET safe, DELETE/PUT/POST mutating) is too crude since POST can be a read or a trigger, so the Analyst should confirm class from docs.
- Stateful checks that need DELETE (use-after-free) are exactly the ones most dangerous on shared data; they should be gated to sandbox autonomy levels and to resources the run itself created (RESTler/Schemathesis chain only resources they created, which bounds blast radius, but this was not verified as a guarantee).
- Per-operation rate limit and 429 handling should live in the code Dispatcher, not in the LLM.

### Gaps
- No source found that describes any of these tools classifying operations as dangerous automatically.
- RESTler's own safety guidance (README/FAQ) was not retrieved (GitHub page returned 503; raw doc silent).
- Schemathesis rate-limit and auth-safety documentation not read.
