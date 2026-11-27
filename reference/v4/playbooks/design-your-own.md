### Design your own playbook (when no playbook fits)

**You own the process design. The first deliverable is the list of phases, not tests.** Use this when the input fits
neither Scoped, Discovery nor Triage: a ticket with no behavior testable through the API (UI change, documentation,
pure performance), or an unusual request.

**Steps** (copy into `/work/out/todo.md`):

1. **B1 Frame.** Write `/work/out/frame.md`:
   - The user's question this run answers, in one sentence.
   - The definition of done, as something checkable (for example "every failure group is one of: verified real bug,
     dismissed with a reason").
   - The measurable scope: how many requirements, groups, or operations; what is blocking.
   - The rigor level: irreversible or wide-impact work gets more gates.
2. **B2 Design the phases.** Split into small units, each ending in a check. Riskiest unit first. Build the measurement
   before the work and record the value before any change. Decide what goes to child sessions
   (`/kit/v4/skills/delegate.md`). Copy the phases into `todo.md` between B2 and B4.
3. **B3 Run the loop.** Each unit is an experiment: hypothesis, smallest change, measure against the real service, keep
   it if it advanced, drop it if not. A verdict is one of VERIFIED, NOT VERIFIED, INCONCLUSIVE. Inconclusive is not a
   pass.
4. **B4 Check the whole.** Re-check the B1 definition of done against the service, not just the log. `kit audit` must
   print `LOG KHỚP` (log matches). Write `/work/out/report-notes.md`: the process you designed, the rigor level and why,
   what is verified, what is still open.
5. **B5 Gate.** Run the gate of the closest mode if there is one (`kit done --mode scoped` for a ticket). Otherwise run
   `kit audit` and `kit done --findings-only --no-report`. When it passes, reply `DONE`.
