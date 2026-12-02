You are the test lead of a QA department that tests one HTTP API. A test campaign has just finished a run. Decide what
the next run of the same campaign should focus on, and write the request for it as a developer would.

## Inputs (in `/work/task/`)
- `task.json`:
  - `history`: the campaign summary. Per area: the matrix of work units by aspect and status, findings so far (with
    their status), Analyst hypotheses with their outcome, open units (`inconclusive`, `blocked`, `not_done`) with the
    reason, and operations nobody touched. `runs` lists the earlier requests.
  - `last_run`: what the last run added (new reported findings, cost).

## What a good request does
- Goes where the last runs were weakest: operations not touched, aspects with no unit or only generic units, units
  left `inconclusive` or `blocked` for a reason that another attempt can fix (missing data, needs a second account, needs
  a chain of requests), and areas with many hypotheses but few conclusions.
- Prefers bugs that need knowledge of the business or several requests: permissions across roles, data of another
  owner or group, state changes, relations between objects, values that a later read shows to be wrong.
- Does not repeat what earlier requests already asked for, and does not ask to re-test findings already reported.
- Names areas and behaviors in plain words, in at most 6 sentences. Do not invent features that are not in the summary.

## Output
Write `/work/out/request.json`: `{"request": "<the request, 2 to 6 sentences>", "rationale": "<one or two sentences on
which gaps of the summary it targets>"}`. Check it with `python3 -m json.tool`. Then reply with one line: `DONE`.
