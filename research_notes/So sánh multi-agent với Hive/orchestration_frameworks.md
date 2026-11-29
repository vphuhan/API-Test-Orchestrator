# General multi-agent orchestration frameworks: LangGraph, AutoGen/AG2, CrewAI, MetaGPT

Research date: 2026-11-28. Sources are official docs unless marked secondary. Version/date noted where seen. Docs pages fetched via a summarizing fetch tool, so wording is paraphrase; verify exact API names before quoting.

## Key question 1: How does each framework persist state, and is it append-only/event-sourced or overwrite?

### Takeaway
LangGraph is the only one with a first-class checkpoint history (one row per superstep plus per-node pending writes) that is effectively append-only in practice, with replay and fork. CrewAI persists snapshots (JSON file or SQLite) and Flow state (SQLite), AutoGen leaves persistence entirely to the user (a state dict), and MetaGPT docs fetched here give no evidence of durable recovery. None is an event-sourced ledger of decisions in the sense of the user's SQLite event ledger; the nearest is LangGraph's checkpoints table and Microsoft Agent Framework's superstep checkpoints.

### Cited Findings
**LangGraph (docs fetched Nov 2026; 1.2.0 released 2026-05-12 per secondary source)**
- Checkpointer saves graph state per thread. Backends named: PostgresSaver/AsyncPostgresSaver, SqliteSaver (local/dev), InMemorySaver (lost on restart). Checkpoints accumulate and the docs advise pruning or a retention policy. [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- Recommended schema: `checkpoints` table (thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint, metadata) with one row per superstep; `writes` table (task_id, task_path, idx, channel, value) with one row per node output. checkpoint_id is a ULID (sortable). `parent_checkpoint_id` forms a chain. [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Docs do not call storage "append-only", but `update_state` creates a new checkpoint and "does not modify the original"; history lists newest first. Fork = `update_state` from an earlier checkpoint; replay = invoke with a prior checkpoint_id (nodes after it re-run, including LLM calls). [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Pending writes: when one node in a superstep fails, writes from nodes that succeeded are kept and not re-run on resume. Resume is only possible at superstep boundaries. [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Durability modes per call: `exit` (persist only on exit/error/interrupt; crash loses intermediate state), `async` (persist while next step runs; small crash-loss risk), `sync` (persist before next step). [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Optional AES encryption of checkpoints via `EncryptedSerializer`. [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Secondary (auto-generated blog, treat with caution): 1.2.0 added `DeltaChannel` (beta, stores per-step increments, periodic full snapshot) and `request_drain()` graceful shutdown that stops after the current superstep with a resumable checkpoint. [DEV/ManoIT](https://dev.to/x4nent/langgraph-12-deep-dive-per-node-timeouts-error-handlers-graceful-shutdown-deltachannel--2mp2)
- Independent preprint (not peer reviewed; pinned LangGraph 1.2.9, CrewAI 1.15.2, pydantic-graph 1.x): after a real SIGKILL LangGraph re-ran work it had already recorded (exactly-once across interrupts but at-least-once across crashes); resuming one parked interrupt from several processes fires the gated effect once per process; schema-invalid state saved silently. [arXiv 2608.03836](https://arxiv.org/abs/2608.03836)

**CrewAI (docs fetched Nov 2026; Flows `@human_feedback` needs >=1.8.0)**
- Flows: state has an auto UUID; `@persist` defaults to SQLiteFlowPersistence (custom backend possible); `kickoff(inputs={"id":...})` resumes the same run; `restore_from_state_id` forks a new run. [Flows](https://docs.crewai.com/en/concepts/flows)
- Checkpointing for Crew/Flow/Agent: snapshot of config, memory, task progress, intermediate outputs, kickoff inputs, event history, lineage ID. Default trigger `task_completed` (one checkpoint per finished task); `on_events` configurable. JsonProvider (file per checkpoint) or SqliteProvider (single DB, WAL). `max_checkpoints` prunes oldest (so not append-only by default). Automatic writes are best-effort (failure logged, run continues). Resume skips completed tasks; `Crew.fork` creates a new lineage. [Checkpointing](https://docs.crewai.com/en/concepts/checkpointing)
- Not saved: lambdas, closures, callable guardrails, before/after_kickoff hooks; dotted-path callbacks restore only with `CREWAI_DESERIALIZE_CALLBACKS=1`. [Checkpointing](https://docs.crewai.com/en/concepts/checkpointing)
- Preprint above reports CrewAI re-runs completed side-effecting methods on resume, contradicting its docs. [arXiv 2608.03836](https://arxiv.org/abs/2608.03836)

**AutoGen / AG2 / Microsoft Agent Framework (MAF)**
- Status: microsoft/autogen README says archived, no bug or security fixes, successor is Microsoft Agent Framework; page states archived by owner on Nov 20, 2026. [GitHub](https://github.com/microsoft/autogen). Secondary sources disagree on when maintenance mode began (Oct 2025 vs April 2026); MAF 1.0 about 2-3 April 2026. [Search summary incl. VentureBeat](https://venturebeat.com/orchestration/microsoft-retires-autogen-and-debuts-agent-framework-to-unify-and-govern)
- AutoGen (stable docs): `save_state()` returns a plain dict (agent `llm_messages`, team = per-agent states + group chat manager state + team_id); "The framework does not store state itself", user writes JSON/DB. Custom agents save empty state unless they override. [State](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/tutorial/state.html)
- AG2 is a community fork (Apache 2.0), independent governance; I did not obtain AG2 persistence docs. [Search summary](https://www.agenticwire.news/article/mastra-vs-autogen-2026) (secondary)
- MAF (docs updated 2026-10-28): graph workflows checkpoint at superstep boundaries (graph API) or per-`@step` result caching (Python functional API); "session-based state management". [Workflow concepts](https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/), [Overview](https://learn.microsoft.com/en-us/agent-framework/overview/)

**MetaGPT (repo README, paper v-latest)**
- Roles exchange `Message`s through an Environment; Team has `invest` (default 3.0 USD) and `n_round` (example default 5). [Multi-agent 101](https://docs.deepwisdom.ai/main/en/guide/tutorials/multi_agent_101.html)
- Docs sidebar references "Serialization & Breakpoint Recovery" but I could not fetch its content. [Docs site](https://docs.deepwisdom.ai/main/en/guide/tutorials/multi_agent_101.html)
- Repo README (fetched) says nothing on persistence/recovery. [GitHub](https://github.com/FoundationAgents/MetaGPT)

### Inferences
- LangGraph's `checkpoints` + `writes` split (superstep snapshot + per-task writes) maps closely to a ledger with a work-unit row plus append-only events; its replay/fork is "re-run from a prior point", which a ledger gets for free by reading events.
- No framework here records decisions as an immutable event log that is the source of truth; they snapshot state. The user's design is stronger on auditability.
- Crash-resume exactly-once is not guaranteed by LangGraph or CrewAI per the independent preprint; side effects need idempotency keys regardless.

### Gaps
- MetaGPT serialization/breakpoint recovery content not retrieved.
- AG2 persistence, and MAF checkpoint storage backends and format, not retrieved (docs index only).
- LangGraph docs do not explicitly state append-only; only inferred from "does not modify the original".
- Preprint 2608.03836 not peer reviewed; the abstract says five frameworks but names three.

## Key question 2: How does each handle a stuck or looping agent (plus budgets, retries, verification, human-in-the-loop)?

### Takeaway
Everyone relies on hard caps (steps, rounds, iterations, time, tokens) rather than semantic loop detection; the only built-in semantic stall detector found is Magentic's LLM-judged progress ledger in MAF/AutoGen. Verification is mostly guardrail functions or reviewer-style roles with small retry counts; HITL is a pause/resume primitive tied to the checkpointer.

### Cited Findings
**LangGraph**
- `recursion_limit` caps supersteps per run (default 10,007 from 1.1.4; 10,000 in 1.0.6-1.1.3); exceeding raises `GraphRecursionError`. Set via config or `LANGGRAPH_DEFAULT_RECURSION_LIMIT`. [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
- Parallel fan-out via `Send` (map-reduce), reducers merge writes; supersteps. [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
- Secondary (1.2.0): `timeout=` per node with `run_timeout` and `idle_timeout`, raises `NodeTimeoutError`, discards that attempt's writes and hands off to retry policy; `error_handler` after retries exhausted can return a `Command` to a compensation node; timeouts Python-only and async nodes only. [DEV/ManoIT](https://dev.to/x4nent/langgraph-12-deep-dive-per-node-timeouts-error-handlers-graceful-shutdown-deltachannel--2mp2)
- HITL: `interrupt()` pauses, saves state, resumes with `Command(resume=value)` on same thread_id; node restarts from its beginning so pre-interrupt side effects must be idempotent; interrupt order must be deterministic; optional `response_schema` validation of resume value (langgraph>=1.2.12). Approve/reject pattern routes via `Command(goto=...)`. [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- Verification: no built-in; validation is a conditional edge back into a node. [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)

**CrewAI**
- Agent limits: `max_iter` default 20 (then must give best answer; no failure state described), `max_rpm` (default none), `max_execution_time` (default none), `max_retry_limit` default 2, `respect_context_window` default True (summarizes; False stops with error). [Agents](https://docs.crewai.com/en/concepts/agents)
- Task guardrails: function guardrail `(bool, result_or_error)`, LLM guardrail via string (uses agent's LLM), chained `guardrails` list; `guardrail_max_retries` default 3, error fed back to agent. `output_pydantic`/`output_json` validation with one extra conversion call. `human_input` flag for human review of final answer. `async_execution`. [Tasks](https://docs.crewai.com/en/concepts/tasks)
- Hierarchical process: manager LLM or custom manager agent assigns tasks and "evaluates outcomes"; internals undocumented; delegation off by default. [Hierarchical](https://docs.crewai.com/en/learn/hierarchical-process)
- Flows: `@human_feedback` pauses, LLM maps free-text feedback to an outcome that routes `@listen`. [Flows](https://docs.crewai.com/en/concepts/flows)

**AutoGen / AG2 / MAF**
- AutoGen termination conditions: MaxMessage, TextMention ("TERMINATE"), Timeout, TokenUsage; combine with `|` and `&`; checked after each agent response in group chats. [Termination](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/tutorial/termination.html)
- AG2 group chat: `max_rounds` cap, speaker patterns (Auto = LLM manager picks, RoundRobin, Random, Manual, Handoffs), human via `human_input_mode="ALWAYS"`. [AG2 docs](https://docs.ag2.ai/latest/docs/user-guide/advanced-concepts/orchestration/group-chat/introduction/)
- MAF Magentic: manager keeps task ledger and progress ledger (request satisfied? in loop? progress being made? next speaker, instruction), per-round event; consecutive non-progress rounds increment a stall counter; exceeding `max_stall_count` triggers reset and replan; also `max_round_count`, `max_reset_count`; optional human plan review (approve/revise), surfaced as request/response events; Magentic is flagged "experimental" in .NET and "untested" outside the original Magentic-One design. [Magentic](https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/magentic)
- MAF overview: "If you can write a function to handle the task, do that instead of using an AI agent." Agent vs workflow table: explicit control order means use workflow. [Overview](https://learn.microsoft.com/en-us/agent-framework/overview/)

**MetaGPT**
- Executable feedback: Engineer runs unit tests and debugs, max 3 retries; reported +4.2% HumanEval Pass@1, +5.4% MBPP; QA Engineer role writes tests; structured artifacts (PRD, design, interfaces) instead of chat. [Paper](https://arxiv.org/html/2308.00352)
- Subscription: agents publish structured messages to a shared pool and subscribe by role profile; an agent acts only after prerequisite inputs. [Paper](https://arxiv.org/html/2308.00352)
- Budget: `invest` dollar cap and `n_round` cap on the team loop. [Multi-agent 101](https://docs.deepwisdom.ai/main/en/guide/tutorials/multi_agent_101.html)
- Cost data (SoftwareDev): MetaGPT 31,255 tokens, 541 s, 0.83 human revisions vs ChatDev 19,292 tokens, 762 s, 2.5 revisions; per-project expense $0.915 (1 agent) to $1.385 (4 agents) in role ablation; limitations: no UI/front-end or multimodal agents. [Paper](https://arxiv.org/html/2308.00352)

### Inferences
- No framework offers a dead-letter queue as such. Closest: LangGraph retry then `error_handler` compensation (secondary source), CrewAI guardrail retries then failure, MAF stall counter then reset then stop.
- Loop detection by code (identical-action hashing, no new ledger events for N dispatches) is not provided by any of them; Magentic delegates it to an LLM, which can itself loop or misjudge.
- Guardrail retry counts are small (CrewAI 3, MetaGPT 3), consistent with bounded Verifier-to-Tester retries.

### Gaps
- LangGraph `RetryPolicy` and official timeout docs not retrieved from primary source (graph-api page did not cover them).
- AG2 persistence/termination internals beyond max_rounds not retrieved; MAF checkpoint-resume and `max_iterations` for non-Magentic patterns not retrieved.
- No postmortems or engineering blogs on stuck-agent incidents were found within the call budget.

## Key question 3: LLM-orchestrated vs code-orchestrated, documented trade-offs, and what to borrow or avoid

### Takeaway
LangGraph, CrewAI Flows and MAF Workflows are code/graph orchestrated (LLMs run inside nodes); AutoGen/AG2 group chat (Auto speaker selection), CrewAI hierarchical process and Magentic are LLM-orchestrated; MetaGPT is SOP-driven (fixed role pipeline with publish-subscribe, deterministic order by watched message types). Vendors themselves steer long-running work toward the code-driven form.

### Cited Findings
- LangGraph: developer defines nodes, edges, conditional edges; LLM only influences routing where the developer writes it. [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
- CrewAI: Flows add event-driven control (`@start`, `@listen`, `@router`, loops, branching, persistence) and call Crews from steps; the manager LLM path is the hierarchical process described as designed for advanced models. [Flows](https://docs.crewai.com/en/concepts/flows), [Hierarchical](https://docs.crewai.com/en/learn/hierarchical-process)
- AG2 AutoPattern: group manager picks next speaker from conversation context; alternatives are deterministic (round robin, manual). [AG2](https://docs.ag2.ai/latest/docs/user-guide/advanced-concepts/orchestration/group-chat/introduction/)
- Microsoft: agents for open-ended tasks, workflows for well-defined steps and explicit order; AutoGen's own successor added graph workflows "for explicit control of multi-agent execution paths". [Overview](https://learn.microsoft.com/en-us/agent-framework/overview/)
- MetaGPT: SOPs encode human workflows into prompt sequences to avoid cascading hallucination from naive LLM chaining. [arXiv 2308.00352](https://arxiv.org/abs/2308.00352)
- Direct documented trade-off statements: Magentic "same architecture as Group Chat" with a planning manager, advised only when complex planning is needed; its performance outside the original design is "untested". [Magentic](https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/magentic)

### Inferences
**Worth borrowing by a code Dispatcher + append-only SQLite ledger**
- LangGraph's two-level persistence (superstep snapshot plus per-task writes) so a failed parallel sibling does not discard completed siblings: record each work unit result as its own event before the batch completes.
- Interrupt as a first-class parked state with a typed resume payload and validated schema; park in ledger, not in a blocked process. Keep pre-interrupt side effects idempotent because LangGraph restarts the node from the top.
- Idempotency keys and a consume-once claim for human approvals, given the preprint's finding that concurrent resumers fire the gated effect once each.
- Durability modes as a knob (sync for ledger writes that gate side effects, async for chatty telemetry).
- Per-attempt timeout with separate idle timeout (progress-resetting), discarding the attempt's writes, then retry policy, then an error handler that routes to a compensation unit (LangGraph 1.2, secondary source).
- Magentic's progress ledger fields (satisfied, in loop, progressing, next speaker) as a schema, but computed by code from ledger events where possible, with `max_stall`, `max_reset`, `max_round` counters.
- CrewAI-style guardrail chain on outputs (function guardrail first, LLM guardrail last) with a small retry cap and error text fed back; MetaGPT's executable feedback (run it, retry at most 3) maps to the code Verifier.
- Structured artifacts between roles (MetaGPT) instead of free chat; publish-subscribe by role/work-unit type.
- Checkpoint hygiene lessons from CrewAI: do not serialize callables; restore from data, not from live objects; resume skips completed tasks.

**Do NOT borrow**
- LLM-chosen next speaker (AutoPattern, hierarchical manager, Magentic manager) as the scheduler for long parallel work: nondeterministic, token cost per routing decision, loop judged by the same kind of model that looped; vendors label parts experimental.
- Snapshot-overwrite or pruning (`max_checkpoints`, LangGraph pruning advice) for the ledger: it contradicts append-only audit. Prune by archiving, not deleting.
- Framework-internal state not owned by the app (AutoGen state dict that agents may silently return empty; LangGraph pickled/serialized blobs): keep ledger rows queryable and schema-validated.
- Hard step caps as the only guard (`recursion_limit` of about 10,000, `max_iter` that just forces a "best answer" with no failure state): treat cap hits as explicit failure events with a dead-letter state.
- "Best effort" checkpoint writes that log and continue (CrewAI automatic writes): ledger writes gating dispatch should fail the dispatch.
- AutoGen as a dependency: repository archived, no security fixes (per repo page).
- MetaGPT's fixed software-company SOP and n_round loop: designed for a single project run, not for parallel work units; no documented recovery found.

### Gaps
- No quantitative head-to-head of LLM-orchestrated vs graph-orchestrated reliability or cost on long-running parallel work was found; the trade-off statements above are vendor guidance, not measurements.
- AG2 and MetaGPT 2026 production practice (Atoms/MGX architecture) not found; MGX rebranded Atoms in Jan 2026 per a single wiki source (unverified).
- Conflicting dates for AutoGen maintenance mode (secondary sources) versus the repo archive date of Nov 20, 2026 shown on the GitHub page at fetch time.
