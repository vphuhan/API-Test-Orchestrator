# LLM-based and multi-agent API/QA testing systems (2023-2026): survey for the mode2-explore department design

Scope note: about 20 tool calls. Primary sources are arXiv abstracts or HTML. Several 2026 papers (MASTOR, ARMeta, RESTifAI) could only be read at abstract level because the PDFs were not machine-readable; their numbers are limited to what the abstract gives. Dates are arXiv submission dates unless stated. Dates in 2026 are as shown by the arXiv listings I fetched; I could not independently confirm them.

## System catalogue: architecture, grounding, verification, state, cost, results, limits

### Takeaway
Most published REST-testing systems are pipelines with 1 LLM call site (value generation) inside a non-LLM search loop (AutoRestTest, LlamaRestTest, KAT). Only a few have LLM roles that include a validator (LogiAgent, MASTEST, MASTOR, ARMeta). Almost none report token or dollar cost. Only LogiAgent reports a bug-level false-positive rate (33.8%), and it is verified by hand.

### Cited Findings

**RESTGPT (ICSE 2024 NIER; arXiv 2312.00894, Dec 2023)**
- Single LLM pass over an OpenAPI spec: extracts rules from natural-language descriptions, generates example values, and outputs an augmented spec. Not an agent. Not a bug finder. — [arXiv 2312.00894](https://arxiv.org/pdf/2312.00894)
- Reported 73% of parameters get syntactically and semantically valid inputs; a later paper re-measured it at 68.82% and found it detects 9 of 17 inter-parameter dependencies. — [arXiv 2312.00894](https://arxiv.org/pdf/2312.00894); [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2)
- Cost: LlamaRestTest says RESTGPT costs about $10 per spec. The repo says gpt-4o-mini, a third-party page says GPT-3.5 Turbo (conflict, unresolved). — [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2); [search result for RESTGPT repo](https://gitee.com/my-elle/RESTGPT)
- Limit: works only on static spec text, no runtime feedback. — [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2)

**KAT (Katalon, ICST 2024; arXiv 2407.10227, Jul 2024)**
- Prompted GPT pipeline, not autonomous. Input is an OpenAPI spec. Builds an Operation Dependency Graph (name-matching heuristic plus GPT-inferred schema dependencies), derives call sequences, generates 10 JSONL test data items per operation (valid and invalid), Groovy test scripts, and Python validation scripts for inter-parameter constraints. — [KAT HTML](https://arxiv.org/html/2407.10227v1)
- Results over 12 services versus RestTestGen (RTG): status code coverage 74.9% vs 59.2%; 500 errors 23 vs 23; undocumented status codes 245 vs 221; mismatches (response differs from expected label) 94 vs 119. No false-positive rate; mismatches are reported, not confirmed as bugs. — [KAT HTML](https://arxiv.org/html/2407.10227v1)
- Mitigations for hallucination: narrow prompts, temperature 0, and executing generated tests against the live service. Cost not reported. Only 1 baseline. — [KAT HTML](https://arxiv.org/html/2407.10227v1)

**AutoRestTest (ICSE 2025; arXiv 2411.07098, Nov 2024; tool paper 2501.08600)**
- Multi-agent in the reinforcement-learning sense: operation, dependency, parameter, value agents (tool paper lists a fifth, header agent) using Q-learning with value decomposition. There is no LLM orchestrator; coordination is via the learning algorithm and a Semantic Property Dependency Graph (SPDG). — [arXiv 2411.07098 HTML](https://arxiv.org/html/2411.07098); [arXiv 2501.08600](https://arxiv.org/pdf/2501.08600)
- LLM is used only for parameter value generation (GPT-3.5 Turbo, few-shot, temperature 0.8). A mutator alters 20% of requests to trigger error paths. — [arXiv 2411.07098 HTML](https://arxiv.org/html/2411.07098)
- Results on 12 services versus ARAT-RL, EvoMaster, MoRest, RESTler: 58.3% method coverage vs 31.5-43.1%; 42 distinct 500 errors vs 14-33. — [arXiv 2411.07098 HTML](https://arxiv.org/html/2411.07098)
- Ablation (coverage): removing learning is the largest drop (method 45.6% vs 58.3%), removing SPDG 46.7%, removing LLM 47.4%. — [arXiv 2411.07098 HTML](https://arxiv.org/html/2411.07098) (the paper labels line/branch columns inconsistently; I kept the body-text numbers)
- State: services restarted and databases restored before each session. 500s are deduplicated per operation by response message. Cost, tokens, false positives not reported. — [arXiv 2411.07098 HTML](https://arxiv.org/html/2411.07098)
- Reported first in all three categories at the SBFT 2026 REST League (competition paper arXiv 2607.01063; seen only through a search snippet). — [search result](https://arxiv.org/abs/2607.01063)

**LlamaRestTest (FSE 2025; arXiv 2501.08598, Jan 2025)**
- Two fine-tuned Llama3-8B models (IPD: inter-parameter dependency; EX: example values) plugged into the ARAT-RL Q-learning tester. LLMs are invoked after repeated 4xx failures and see the server's error message, so grounding includes runtime feedback. — [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2)
- Results: 204 unique 500 errors over 10 runs vs 130-160 for other tools; method coverage 10.0-22.7 points above other tools; only tool to find faults in Ohsome (36) and Spotify (8). — [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2)
- Ablation: removing the IPD model costs 6.2-9.2 coverage points, removing server-response analysis 4.4-6.3 points. — [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2)
- Cost: avoids cloud LLM cost; per-IPD inference time 26-49 s depending on quantization; no $ comparison. No false-positive analysis; unique 500s counted by response message. 2-bit quantization degrades on domain-specific services. — [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2)

**LogiAgent (arXiv 2503.15079, Mar 2025)**
- Three LLM agents (Test Scenario Generator, API Request Executor, API Response Validator) plus a code Scenario Scheduler (add/retrieve step, retry up to 3 times, termination) and a long-term Execution Memory (BM25 retrieval of passing parameter values and failure reflections). The Generator starts new scenarios; Executor and Validator cycle over steps. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- Grounding: OpenAPI spec; an API Relationship Graph (embedding cosine threshold 0.5, then GPT-4o-mini confirms dependency); random walks of max length 10 pick API subsets; 8-12 steps per scenario. Oracles come from docs, scenario context and general LLM knowledge. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- Verification: the LLM Validator flags logical issues; two experts (5+ years) manually verified every report. Result: 349 reports, 234 confirmed (66.19%: 139 bugs, 95 "enhancements"), 115 false positives (33.81%). Per-system accuracy ranged from 93.02% (RESTCountries) down to 47.83% (Bill-Service) and 50.00% (Project-Track). — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- Crashes: 49 distinct 500s at 1,000 requests vs 18-39 for baselines at the same budget; RESTler found 54 in 1 hour (it sends >100K requests/hour). Average line coverage about 71.8% vs 62.4% for the best 1,000-request baseline. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- Ablation: removing parameter-memory retrieval cut branch coverage by 10.4% relative; removing reflection retrieval by 5.6%. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- State: agents, scheduler, memory cleared and databases reset before each system run. Model GPT-4o-mini, budget 1,000 API requests per system. Token/dollar cost not reported. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- Limits (authors): hallucination-driven false positives in complex domain-specific systems; depends on LLM domain knowledge; suggest domain knowledge bases and code access. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)

**MASTEST (arXiv 2511.18038, Nov 2025)**
- Staged workflow of 9 agents, mix of LLM and programmed: API Parser (code), Unit Scenario Generator (LLM), System Scenario Generator (LLM), Test Script Generator (LLM, PyTest), Data Type Checker (LLM), Syntax Checker (code, `ast.parse`), Executor (code), Result Correctness Checker (code), Status Code Coverage Checker (LLM). A human reviews between stages through a GUI; no central orchestrator component is described. — [MASTEST HTML](https://arxiv.org/html/2511.18038v1)
- Results on 5 public APIs, 1 human tester: GPT-4o vs DeepSeek V3.1: operation coverage 100% / 98%, data type correctness 74.6% / 87.8%, status code coverage 54.6% / 83.8%, syntax correctness 100% both, "bugs detected" 158 / 162. — [MASTEST HTML](https://arxiv.org/html/2511.18038v1)
- "Bugs detected" are raw assertion failures; no precision measurement. Cost not reported. Limits: only 5 APIs and 2 LLMs; performance falls as operation count rises (system-scenario coverage 40-50% on Bills); invalid or unrealistic generated test data; review results are not fed back to agents. — [MASTEST HTML](https://arxiv.org/html/2511.18038v1)

**MASTOR (arXiv 2606.10465, Jun 2026; abstract only)**
- Generates semantic oracles from implementation source code (white-box). Extraction agent builds per-endpoint context from the transitive import closure; two parallel paths (single-operation status/field oracles, sequence consistency oracles); a "challenger" reviewer agent flags weaknesses and gives hints for regeneration; a normalization step filters structurally invalid oracles; outputs JUnit/Postman assertions. — [arXiv abs 2606.10465](https://arxiv.org/abs/2606.10465)
- 13 projects, 296 operations, 10,022 oracles, average mutation score 75.4%; on 50 operations MASTOR 69.9% vs Direct Prompting 39.8% vs SATORI 20.5%. Precision, false-positive rate and cost not in the abstract. Venue field in the PDF is a placeholder, so publication status is unconfirmed. — [arXiv abs 2606.10465](https://arxiv.org/abs/2606.10465)

**ARMeta (COMPSAC 2026; arXiv 2605.28321, May 2026; abstract only)**
- Multi-agent (CrewAI per the bibliography keys, not confirmed) metamorphic testing: agents propose metamorphic scenarios in Given-When-Then, convert them to executable tests, run them. Evaluated on 2 public web apps against a scenario-based baseline; abstract has no numbers. — [arXiv abs 2605.28321](https://arxiv.org/abs/2605.28321)
- A search snippet attributes a 56.9% true-positive rate on a UserManagement case study to the paper, with false positives named as the main cause. I could not verify this in the paper body. — [search result](https://arxiv.org/pdf/2605.28321)

**SAINT (IBM, ICSE 2026; arXiv 2511.13305, Nov 2025; abstract only)**
- White-box service-level testing for enterprise Java: static analysis builds an endpoint model and operation dependency graph; endpoint-focused tests maximize code and DB coverage; scenario tests come from use cases extracted from code and refined by an LLM agent through plan, act, reflect. — [arXiv abs 2511.13305](https://arxiv.org/abs/2511.13305)
- 8 Java apps; a search snippet says it beats EvoMaster on coverage but is weaker at triggering server failures (not verified in the paper). — [search result](https://arxiv.org/pdf/2511.13305v1)

**EvoMaster and LLMs**
- I found no canonical "LLM agents in EvoMaster" paper. MioHint (arXiv 2504.05738) feeds LLM guidance into EvoMaster's white-box request mutation; EvoMaster is mostly used as a baseline elsewhere. Details of MioHint not read. — [search result](https://arxiv.org/html/2504.05738v4)

**Meta ACH (FSE Companion 2025; arXiv 2501.12862, Jan 2025)** (unit-level, not API, but the strongest industrial evidence on filtering)
- Pipeline: fault-generation agent (LLM) makes mutants; rule-based build-and-pass check; Equivalence Detector agent (LLM judge) drops equivalent mutants; Test generation agent (modified TestGen-LLM) writes tests that pass on original and fail on the mutant. Llama 3.1 70B for all agents. — [ACH HTML](https://arxiv.org/html/2501.12862v1)
- Equivalence detector: precision 0.79 / recall 0.47 by default; 0.95 / 0.96 with comment-stripping preprocessing. — [ACH HTML](https://arxiv.org/html/2501.12862v1)
- Human review: 27 of 30 accepted in initial trial (90%); 140 of 191 (73%) in test-a-thons; per team 56% (WhatsApp) to 90% (Messenger). Rejections: no or trivial added coverage, unsuitable style. Cost not reported. Tests are regression oracles only, cannot find existing faults. — [ACH HTML](https://arxiv.org/html/2501.12862v1); [Meta engineering blog, Sep 2025](https://engineering.fb.com/2025/09/30/security/llms-are-the-key-to-mutation-testing-and-better-compliance/)

**Google BRT Agent (arXiv 2502.01821, 2025)**
- LLM agent with a fine-tuned code-editing model generates bug reproduction tests; plausible BRT for 28% of 80 internal bugs (LIBRO baseline 10%). Fail-to-pass is the plausibility criterion; Ensemble Pass Rate ranks candidate fixes (top-1 correct in 70% of cases of 20 candidates). Precision not in the abstract. — [arXiv abs 2502.01821](https://arxiv.org/abs/2502.01821)
- I did not find a Google engineering report on LLM API testing specifically. Google Cloud blog posts on agent evaluation (Nov 2025, plus an Oct 2026-dated post) discuss evaluating agents, not testing APIs with agents. — [Google Cloud blog](https://cloud.google.com/blog/topics/developers-practitioners/a-methodical-approach-to-agent-evaluation)

### Inferences
- Systems that win on crash counts and coverage (AutoRestTest, LlamaRestTest) keep the LLM narrow and let a cheap search loop do the work; systems that attempt logical bugs (LogiAgent, MASTEST, ARMeta) pay with false positives and manual verification.
- "Bugs found" is not comparable across papers: 500s deduplicated by message (cheap, objective) versus LLM-flagged logical issues (needs human adjudication) versus raw assertion failures.

### Gaps
- No token counts or dollar costs reported by AutoRestTest, LlamaRestTest, KAT, LogiAgent, MASTEST, MASTOR, ACH. Only RESTGPT's roughly $10 per spec (secondhand).
- Agentic QA commercial products (Postman, Katalon agent features, Meticulous, etc.) were not researched; no vendor evidence collected.
- Full text of MASTOR, ARMeta, RESTifAI, SAINT, MioHint not read.

## False-positive rates and verification techniques for LLM-found API bugs

### Takeaway
The only direct measurement is LogiAgent: 33.8% of LLM-reported logical issues were false positives (up to about 52% on complex business-logic systems), checked manually. Verification techniques that appear in the literature are execution-based (run on original, fail on mutant; fail-to-pass; re-run against live service), deterministic filters (syntax, build, flakiness, equivalence), a challenger/judge LLM, and human review. Few papers report precision gains from each step.

### Cited Findings
- LogiAgent: 115 of 349 reports false positives (33.81%); accuracy 93.02% on RESTCountries but 47.83% on Bill-Service; hallucination and weak domain knowledge cited as causes. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- ARMeta: 56.9% true-positive rate on one case study (snippet only, unverified). — [search result](https://arxiv.org/pdf/2605.28321)
- Crash-type findings (500 responses) are treated as objective in AutoRestTest, LlamaRestTest and KAT; none of the three reports a false-positive analysis, and they deduplicate by operation or response message. — [AutoRestTest HTML](https://arxiv.org/html/2411.07098); [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2); [KAT HTML](https://arxiv.org/html/2407.10227v1)
- KAT: reports "mismatches" instead of confirmed bugs, because no oracle exists; the paper says RTG false positives come from ignoring inter-parameter constraints and misapplied mutations. Constraint validation scripts and temperature 0 are the mitigations. — [KAT HTML](https://arxiv.org/html/2407.10227v1)
- ACH: equivalence-detector filter moved from precision 0.79 / recall 0.47 to 0.95 / 0.96 with comment stripping; tests must build, pass consistently and fail on the mutant; human acceptance 73% (140/191). — [ACH HTML](https://arxiv.org/html/2501.12862v1)
- Google BRT Agent: fail-to-pass on buggy vs fixed code defines a plausible test; ranking by ensemble pass rate selects fixes. — [arXiv abs 2502.01821](https://arxiv.org/abs/2502.01821)
- MASTOR: challenger agent plus normalization step to filter invalid oracles; evaluated by mutation score, not precision. — [arXiv abs 2606.10465](https://arxiv.org/abs/2606.10465)
- A separate paper on REST mutation notes LLM-inferred undocumented query parameters can produce false positives (snippet only). — [search result](https://arxiv.org/pdf/2402.05102)

### Inferences
- Assume 30-50% raw precision loss for LLM-judged logical findings on complex domains; a funnel must be designed so that a code-verifiable class (5xx, schema violation, replayable differential) is separated from LLM-judged class.
- Replay and differential checks (run again, compare to a baseline or fixed version) are the only reported techniques that give objective evidence; LLM Reviewer should be applied after, not instead of, them.
- No paper measures the marginal false-positive reduction of each funnel stage; this would be a novel measurement for mode2-explore.

### Gaps
- No ablation of "judge LLM on or off" versus false-positive rate for API bugs was found.
- No measurement of false-positive rate for crash-type findings (for example 5xx caused by invalid input that the spec allows to reject with 5xx versus real defects).
- Human review cost per finding not reported by any API-testing paper.

## Multi-agent role splits versus a single agent

### Takeaway
Measured evidence for multi-role benefit is thin. The strongest ablations show that memory, learning and dependency graph matter more than role count. The one direct multi-agent versus direct-prompt comparison (MASTOR, 69.9% vs 39.8% mutation score) is from an abstract and is not an isolated role-split ablation.

### Cited Findings
- AutoRestTest ablation: removing learning, SPDG or LLM each lowers coverage by roughly 11-13 points; the learning component is largest. This tests components, not an LLM role split. — [AutoRestTest HTML](https://arxiv.org/html/2411.07098)
- LogiAgent ablation tests memory (params, reflections), not the Generator/Executor/Validator split; I found no single-agent baseline in it. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- LlamaRestTest: removing the IPD model (a dependency specialist) lowers coverage 6.2-9.2 points; small fine-tuned models match or beat larger cloud LLMs on its task. — [LlamaRestTest HTML](https://arxiv.org/html/2501.08598v2)
- MASTOR versus direct prompting: 69.9% vs 39.8% mutation score on 50 operations; challenger reviewer present in the multi-agent version (abstract only, no isolated ablation of the challenger). — [arXiv abs 2606.10465](https://arxiv.org/abs/2606.10465)
- ACH uses planner-free three-agent chain (fault, equivalence, test) with code checks between agents; the equivalence-detector stage is the one with measured precision/recall. — [ACH HTML](https://arxiv.org/html/2501.12862v1)
- MASTEST mixes LLM and programmed agents, with a human gate between stages; no single-agent comparison. — [MASTEST HTML](https://arxiv.org/html/2511.18038v1)
- Orchestration: in every system read, the orchestrator is code (scheduler, RL loop, staged pipeline), not an LLM Manager. LogiAgent's Scenario Scheduler and MASTEST's staged tasks are the closest analogues to a code Dispatcher. — [LogiAgent HTML](https://arxiv.org/html/2503.15079v1); [MASTEST HTML](https://arxiv.org/html/2511.18038v1)

### Inferences
- Role splits that are backed by evidence: (1) generator separated from a checker with code-verifiable criteria (ACH), (2) a challenger or validator after generation (MASTOR, LogiAgent) though not isolated by ablation, (3) a dependency or memory component (LogiAgent, LlamaRestTest).
- No evidence for a separate LLM planner or LLM manager beating a code scheduler; the department design's LLM Manager is therefore untested territory and should be ablated against a code-only dispatcher in the user's own eval.

### Gaps
- No paper found that runs the same system as single-agent vs multi-agent with matched token budget on REST testing.

## Incremental and regression testing across releases

### Takeaway
I found essentially no LLM REST-testing paper that handles incremental re-runs across API releases (spec diff, change impact, stale-basis tracking). Regression in these papers means replaying generated tests; ACH explicitly produces regression-guarding tests. Evidence for staleness handling must come from outside this literature.

### Cited Findings
- ACH tests are regression oracles that guard against future faults and cannot detect faults already present. — [ACH HTML](https://arxiv.org/html/2501.12862v1)
- RESTifAI is titled "LLM-Based Workflow for Reusable REST API Testing" (Dec 2025), which suggests reuse, but I could not read its body. — [arXiv 2512.08706](https://arxiv.org/pdf/2512.08706v1)
- In the surveyed tools, state is handled by resetting: restart services and restore databases before each run (AutoRestTest, LogiAgent). No cross-run reuse or invalidation of findings is described. — [AutoRestTest HTML](https://arxiv.org/html/2411.07098); [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- Within a run, learned state is kept: SPDG edge weights adapt from 2xx/failure responses and Q-tables are updated (AutoRestTest); LogiAgent keeps BM25-retrievable memory of passing parameter values and reflections. Both are cleared between runs. — [AutoRestTest HTML](https://arxiv.org/html/2411.07098); [LogiAgent HTML](https://arxiv.org/html/2503.15079v1)
- General LLM-regression literature (versioning prompt plus model, finer-grained than aggregate pass rate) is about testing LLM APIs themselves, not using LLMs to test APIs. — [Ma, Yang, Kastner 2023](https://arxiv.org/pdf/2311.11123)
- Google Cloud suggests saving real sessions as permanent golden test cases for regression of agents. — [Google Cloud blog](https://cloud.google.com/blog/topics/developers-practitioners/a-methodical-approach-to-agent-evaluation)

### Inferences
- Per-unit basis and staleness (recording which spec version, code revision and fixture each finding or test was based on, and invalidating on diff) is an unoccupied design point in the literature; the department design would go beyond published practice.
- Cheap analogue from ACH: keep a test only if it passes on the original and fails on a mutant or known-bad version; this is a replayable basis that can be re-checked per release.

### Gaps
- No found work on OpenAPI diff driven regression test selection with LLMs. Suggested follow-up searches: "OpenAPI diff regression test selection", "REST API evolution breaking changes testing", "RESTifAI reuse".
- No cost figures for re-runs.

## Lessons for a department-style design (finding funnel, per-unit basis/staleness, autonomy levels A-D)

### Takeaway
Literature supports a funnel in which deterministic, replayable code checks precede any LLM judgement, because LLM-only judging yields roughly one false report in three on logical issues and needs human review. Orchestration by code, memory of passing values and reflections, and dependency graphs have measured benefit; LLM planner roles do not.

### Cited Findings
(Everything below is inference built on cited findings above; see the other sections for sources.)

### Inferences
- Task gate: bound scenario size and budget up front. LogiAgent uses 8-12 steps per scenario, 3 retries and a 1,000-request budget; budget per system is the common comparison basis. Comparisons at equal request budget versus equal time give different winners (LogiAgent vs RESTler), so state which budget the gate uses.
- Code Verifier: put objective checks first: replay, re-execution, schema validation, 5xx dedup by operation plus message, build/syntax (MASTEST `ast.parse`), fail-to-pass style checks (ACH, BRT). These are the only techniques with unambiguous evidence.
- Dedup: all crash-oriented tools dedup by response message or operation; LLM-reported logical issues have no published dedup method, so it is a design gap (use operation + oracle rule + normalized response).
- Reviewer LLM: evidence is of the challenger/judge kind (MASTOR, ACH equivalence detector). ACH shows a judge can reach 0.95 precision when preprocessing removes misleading cues (comments), so give the Reviewer stripped, evidence-only input. Measure Reviewer precision and recall explicitly; ACH's reporting of both is a good model.
- Human (optional): LogiAgent used two experts with consensus; ACH engineers accepted 73%. Acceptance varied 56-90% by team, so human acceptance is a noisy label; record reviewer identity and use it as calibration, not ground truth.
- Memory: retrieval of previously valid parameter values and past failure reflections gave 5-10% relative branch coverage in LogiAgent; the ledger should expose these to the Tester via retrieval, not full history.
- State and cleanup: the literature resets whole databases per run. A sandbox with snapshot or reset per work unit matches practice; per-unit cleanup within a run is not covered by published systems.
- Basis/staleness: store for each finding or test the spec hash, code revision, and fixture or data state; on release, re-verify by replay only (no LLM) and mark stale if the basis changed. This extends beyond published work.
- Autonomy levels A-D (mapping suggestion, not from literature): MASTEST's human gate between stages is roughly the lowest autonomy; LogiAgent with post-hoc expert review is the middle; ACH acceptance-by-code-review is a final human gate; no surveyed system is fully autonomous on logical bugs, and none claims it should be.
- Measure per-stage false-positive removal in the department's own runs. This would be new evidence, since no surveyed paper provides it.

### Gaps
- No published design for cost accounting per finding; ask the eval to log tokens per finding and per stage because none of the reviewed papers do.
