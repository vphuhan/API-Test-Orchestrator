# qadept: an agent-based API testing department

[Tiếng Việt](README.vi.md)

qadept reads a service's OpenAPI spec, source code and documentation, then writes and runs API tests to find bugs before end-to-end QA does. It targets the bugs that spec-based scanners (Schemathesis and similar) tend to miss: role and ownership permissions, data isolation between organizations, state transitions, consistency across operations and business rules stated in the docs.

Each finding comes as a bug ticket with a `curl` script that reproduces it. **A person still has to review every finding**: not all of them are real bugs.

This is a research project, not a supported product. Apart from this page, the documentation, prompts, reports and command output are mostly in Vietnamese.

## How it works

Each role is an LLM session in its own Docker container. Python code coordinates them and records everything in an append-only SQLite ledger.

| Role | Job | Default model |
| --- | --- | --- |
| Analyst | Reads the spec, code and docs for one area; writes an area map, expectations with verbatim quotes, and bug hypotheses | Sonnet |
| Tester | Takes a group of work units, writes tests, runs them and concludes `passed`, `defect` or `inconclusive` | Haiku |
| Verifier | Plain code, no LLM: reruns each finding's test twice and checks that quotes exist in the source | |
| Reviewer | Reviews findings in batches: accepts, rejects or returns them | Sonnet |

- **Area:** a group of related operations, split automatically by the spec's tags and paths.
- **Aspect:** the angle being tested, for example role permissions or data isolation.
- **Work unit:** one concrete check (area, aspect, hypothesis).
- **Campaign:** one run, with a cost cap, that can be paused and resumed.

There are two modes. **Analyze mode** runs only the Analyst and never calls your service. **Full mode** runs every role and calls a test environment. For an environment that can't be reset, a proxy holds the test accounts (agents never see tokens or passwords), only allows writes to objects the run created, blocks system-wide operations and limits the request rate.

## Results

### Real projects

qadept was run on four actively maintained open-source projects, and 18 of its findings were reported to their maintainers as GitHub issues, each approved by me before posting. Status on 24 December 2026, 15 days after posting:

| Project | Reported | Closed as completed | Declined | Still open |
| --- | --- | --- | --- | --- |
| NocoDB | 5 | 5 | 0 | 0 |
| Kimai | 4 | 3 | 0 | 1 |
| Shlink | 5 | 2 | 3 | 0 |
| Gotify | 4 | 1 | 0 | 3 |
| **Total** | **18** | **11** | **3** | **4** |

"Closed as completed" does not always mean a code change: at least one was resolved by correcting the documentation.

### Benchmarks

All numbers come from single runs on open-source services. Run-to-run noise is large, so read them as signals, not benchmarks.

| Test | Setup | Result | Model cost |
| --- | --- | --- | --- |
| [Mealie](https://github.com/mealie-recipes/mealie) v3.0.0, 6 areas | Older release, compared against a later one | 44 findings whose test fails on the old release and passes on the new one (30 distinct by operation and aspect), out of 71 reported. Average of 3 earlier baseline runs: 29.7 | USD 6.54 |
| [Vikunja](https://github.com/go-vikunja/vikunja) 0.22.1, 7 areas, held out during development | 25 bugs planted on purpose | 19 of the 25 planted bugs correctly reported | USD 10.42 |

Details, including what did not work: [`notes/REPORT-0212.md`](notes/REPORT-0212.md). Metric definitions: [`docs/METRICS.md`](docs/METRICS.md).

## Quickstart

You need Python 3.11 or later, Docker Desktop running, and access to Claude models.

```bash
./scripts/setup.sh
```

This creates `.venv`, installs the `qadept` command and builds the agent image (about 1.7 GB, 5 to 10 minutes the first time).

```bash
source .venv/bin/activate
```

Set **one** of these:

| Method | Environment variables |
| --- | --- |
| API key | `ANTHROPIC_API_KEY` |
| Relay or egress proxy | `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` |
| Claude subscription | `CLAUDE_CODE_OAUTH_TOKEN` (create it with `claude setup-token`) |

The code and docs you give qadept are sent to the model endpoint. Check your project's data policy first.

### Try it on the bundled example spec

```bash
qadept init --dir targets/example/vampi --name vampi
```

```bash
cp eval/cases/vampi-eval/agent_input/openapi.json targets/example/vampi/input/
```

Then edit `targets/example/vampi/qadept.yaml`:

- set `repos: {}` under `sources`, or point it at a clone of your service's code;
- add the variable you use to `auth.vars` (the template lists only the relay pair).

Check the setup (no model calls):

```bash
qadept preflight --config targets/example/vampi/qadept.yaml
```

Run analyze mode (this costs money, about USD 0.3 per area):

```bash
qadept run --config targets/example/vampi/qadept.yaml --new "Analyze VAmPI"
```

The report is written to `targets/example/vampi/ws/reports/`.

### Full mode on your own service

Start from [`targets/example/qadept.full.example.json`](targets/example/qadept.full.example.json) and [`targets/example/accounts.example.json`](targets/example/accounts.example.json), and follow [`docs/RUNBOOK.md`](docs/RUNBOOK.md). Keep the accounts file outside the repo.

Only test environments you are allowed to test. The default configuration also runs a scanner that sends generated requests, including writes; set `scanner.enabled: false` if that isn't permitted.

## Commands

| Command | What it does | Uses the model |
| --- | --- | --- |
| `qadept preflight` | Checks environment and configuration, estimates cost | No |
| `qadept run` | Starts a campaign (`--new`) or resumes one | Yes |
| `qadept status`, `qadept report` | Progress and reports | No |
| `qadept serve` | Local web UI | Its assistant and campaign runs do |
| `qadept retest` | Reruns old findings' tests against a new version | No |
| `qadept cleanup` | Removes objects created on the test environment | No |

## Known limits

- Full mode has not been run against a real production-like system; the proxy was tested with Mealie standing in for one.
- Bugs that span two areas may be missed.
- The test environment must be reachable from inside a Docker container.

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/qadept/` | Core: dispatcher, ledger, roles and prompts, verifier, proxy, scanner, reports, UI, CLI |
| `src/agent_kit/` | Tools the agents use inside their containers |
| `eval/` | Benchmark cases, run and grading scripts. `eval/private/` holds the answer keys, which agents never see |
| `docs/` | Runbook, glossary, architecture and one file per feature |
| `notes/` | Plan, decisions and run reports |
| `targets/example/` | Sample configuration files |
| `tests/` | Offline tests, no model calls: `python3 -m pytest tests` |

## License

qadept is released under the [MIT License](LICENSE). Material copied or derived from other projects keeps its own license: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
