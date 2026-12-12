---
name: task-flow
description: "Task delivery from spec to landing: plan a task into a spec and tickets, run the ticket frontier in parallel lanes, review once, land. Use when starting a task, or resuming or landing one whose directory under .agent_state/plans/ has spec.md at its root."
---

# Task flow

A **task** delivers one spec on one integration branch. You are the Orchestrator: you plan, dispatch
implementers, collect their lanes, and land. Task records are **read** material. Each record has
one write moment, named below, and nothing else writes it.

## The task directory

A task lives at `.agent_state/plans/<task-id>/` in the main checkout (the parent of
`git rev-parse --git-common-dir`), never inside a worktree.

| Path | Holds | Written when |
|---|---|---|
| `INDEX.md` | `## Goal` and `## Standing orders`, nothing else | See [Writes](#writes) |
| `spec.md` | The current target design: the to-spec entry file | Planning; later only with user approval |
| `spec/<topic>.md` | Spec detail that only some tickets need, behind a conditional pointer in `spec.md` | Same as `spec.md` |
| `decisions/NNNN-<slug>.md` | One user ruling on the target design: the reason behind spec text | The user answers a design question |
| `tickets/NN-<slug>.md` | One tracer-bullet ticket in the to-tickets local template | Planning; later only with user approval, except `Status:` |
| `retired/` | Superseded standing orders and decisions | When a later ruling replaces them |
| `scratch/` | Exploration notes, gate logs, bulky output | Any time; the one free-write area |

The structure is closed: no other files, no extra INDEX sections, no ticket sections beyond the
to-tickets template. A fact that has no home here belongs in code, Git, or `scratch/`.
`python3 <skill-dir>/scripts/check.py <task-dir>` reports structure violations and prints the
frontier.

**Standing orders** say how this task is run (process). **Decisions** say what is built (target
design). Classify a new user ruling by that line before writing it.

Decision numbers are task-local: every task numbers its own, so `0012` names a different ruling in
each archive. Tracked files (code, comments, tests, repository docs) carry the reason itself, or the
repository's ADR that holds it; decision numbers stay inside `.agent_state/`.

Read rules:

- On entry, read `INDEX.md` whole. Open spec, decisions, and tickets when the action needs them.
- `spec.md` is the current design; implementers read it and never need a decision. Read a
  decision only when changing the design area it governs.
- Read `retired/` only during the [ADR discussion](#close).
- Read a `scratch/` file only when a dispatch or the user names it.

## Writes

Each write replaces or adds a whole entry. Records never accumulate appended history.

- **Goal**: only when the user redefines the outcome.
- **Standing orders**: only when the current user message carries a `STDO:` marker. Copy the marked
  text verbatim into INDEX with its date. A new order may replace an old one or add beside it; move a
  replaced order to `retired/` with the replacing message quoted. When the message accepts suggested
  grants by reference ("STDO: 1 and 3"), record each referenced suggestion in full beside the user's
  words. Show the recorded entry in the same reply so the user can correct it.
- **Spec and ticket content**: only after the user approves the change. Changes that alter behaviour
  or scope come back to the user; implementation detail lives in code and never enters the spec.
  Keep `spec.md` an entry file: move detail only some readers need into `spec/<topic>.md`, pointed
  to by a condition ("when you need X, read `spec/x.md`").
- **Decisions**: when the user answers a design question. Ask in the reply with scenario, options,
  and a recommendation. The file starts with `Supersedes: <numbers>` or `Supersedes: none`, then
  holds the question as asked, the adopted option in full, its scope and duration as the global
  instructions define, and the answer verbatim in 「」. Keep one line per rejected option with its
  reason. In the same write, update the spec text the decision changes and move every superseded
  decision to `retired/`.
- **Ticket `Status:`**: the Orchestrator alone sets `ready` → `doing` once the dispatch succeeds and
  `doing` → `done` at collection. A ticket the user drops moves to `retired/`.
- **Scratch**: one file per purpose, overwritten in place; no versioned copies, no checkout copies.
  A ticket's files go under `scratch/<ticket>/`, deleted when the ticket is collected. Evidence a
  later decision still needs moves first: in a mapped task to the map's `scratch/<task-id>/`,
  otherwise to `scratch/` itself. Data and conclusions others rely on go into Git where the
  repository's instructions say. Raw output no conclusion needs is deleted at [Close](#close).

Handoff is written only when the user asks, with the handoff skill, outside the task directory.

## Resume

After compaction or a session change:

1. Read `INDEX.md` whole, and `scratch/reboot-checkpoint-<date>.md` when one exists; run
   `check.py` for the frontier and the `doing` tickets.
2. Each `doing` ticket's lane is `wave/<task-id>/<ticket-stem>`, for example
   `wave/calc-ops/02-multiply`. Observe the lane and the live children with the runtime's status
   operations ([runtime.md](runtime.md)). A lane on a detached HEAD goes back to its branch first. A
   live child keeps working; wait for it. With no live child, inspect the delivered diff against
   acceptance, the worktree, and scratch evidence. A clean, committed candidate with the required
   evidence goes to the [gates](#gates); incomplete work gets a fresh dispatch on the same lane.
   Commit count or layout is not proof of completeness.

Then continue the frontier.

**Planned restart.** When the user announces a restart, start no heavy run, stop a run that cannot
finish before it, commit WIP on each lane, and write `scratch/reboot-checkpoint-<date>.md`: lanes
and HEADs, the step in progress, the next step. A run the restart interrupted is not evidence and
does not use up a retry or a once-only grant.

## Plan

1. Create the task directory with `INDEX.md` holding the Goal.
2. Run to-spec, then to-tickets, publishing into this task directory instead of `.scratch/`. Their
   confirmation steps are the user approval of spec and tickets. Replace to-spec's test-seam check
   with a review of each public interface the task adds or changes. At spec confirmation, show the
   old and new code for each interface: the signature and one call example for each version. For a
   new interface, say there is no old version. Leave out test seams, tests, and implementation
   details. The tdd skill treats an interface approved here as a confirmed seam.
   Each ticket gets `**Status:** ready`. After approval, a change to spec or tickets that alters scope,
   an interface, or acceptance enters through a decision, so the approved
   version stays reconstructible; wording fixes go straight in. A change that only alters blocking
   edges, leaving scope, interfaces, and acceptance as approved, is the Orchestrator's: edit the
   tickets and report it in one line.
3. Create the integration branch from the user's target branch, or from the base task's integration
   for a [stacked task](#stacked-tasks); read [runtime.md](runtime.md) for the operations.

Planning is done when INDEX points to an approved spec and tickets whose blocking edges the user
confirmed.

## Run the frontier

The **frontier** is every `ready` ticket whose blockers are all `done`.

1. For each frontier ticket, create a lane from integration named after the ticket file stem
   (`02-multiply`) and dispatch a `task-implementer` in the background. The dispatch carries pointers,
   not copies: task path, ticket path, lane path, gate commands with cwd, `scratch/<ticket>/` for
   logs, and an absolute path to the tdd `SKILL.md` readable by the child. Resolve and verify the
   skill path before dispatch; a missing or unreadable path blocks dispatch. A gate that compares
   the lane with integration (changed files, a diff, a ratchet) takes its base as
   `$(git merge-base HEAD <integration>)`, evaluated at each run: integration moves while the lane
   runs and the lane may pull it, so neither the branch name nor a SHA fixed at dispatch isolates
   the lane's own change.
2. Continue independent work while lanes run. When nothing independent remains, end the turn.
3. On a COMPLETED result, check the implementer's gate receipts against acceptance and rerun one
   gate yourself as a spot check, with its receipt's command, cwd, and env as written; a receipt
   that cannot be rerun as written counts as missing. Rerun the rest only where a receipt is missing
   or suspect. Pass:
   collect the lane into integration, set `done`, and delete `scratch/<ticket>/`. Fail: send the
   failure back through a fresh dispatch on the same lane. On BLOCKED, settle the blocker as a
   question, then dispatch fresh on the same lane.
4. A collected ticket can widen the frontier; dispatch the newly unblocked tickets.

An implementer question about scope or behaviour becomes a user question; once it is settled,
update the spec, then reply to the implementer.

A settled change that touches a `doing` ticket interrupts it rather than waiting: update the ticket,
then steer its implementer to the updated ticket (runtime steer). When the change makes the ticket
obsolete, terminate the implementer, drop the lane, and move the ticket to `retired/`.

## Gates

Every ticket runs the repository's declared checks (test, lint, typecheck, as AGENTS.md or
CLAUDE.md states) on what it touches: the affected tests and the lint and typecheck of the changed
files, plus any check its acceptance criteria name. The full test suite and the whole-tree typecheck
run once, at [land review](#land-review). Logs go to `scratch/`; results are read from exit status,
not recorded.

The **record gate** applies to every ticket: each line the lane adds to a tracked file states its
reason without a decision number (`D` + digits, or `decisions/NNNN`). Rewrite a hit as the reason it
stood for.

The **doc gate** applies to every ticket that changes tracked code. Documents fall behind code,
and the ones missed are rarely the changed module's own. Before collection, list the tracked
documents the change can make stale, two ways:

- **Related**: each changed path's README chain, the decision records those READMEs and the changed
  code cite, and every other document citing the same records.
- **Search**: all tracked documents, for the names the diff removed, renamed, or changed, the
  changed files' paths, the values the diff removed, and the terms documents use for the changed
  thing. A term with too many hits to read is replaced by a narrower one.

Use the repository's tool for this when its instructions name one. Keep the list in
`scratch/<ticket>/doc-hits.md` and give every hit one word: `unrelated`, `consistent`, or `updated`.
At collection, rerun the list and collect only when every hit carries its word.
A hit in an agent instruction file (`CLAUDE.md`, `AGENTS.md`, a skill) is not the implementer's to
edit: it goes to the user as a question, and the task does not land until the user rules on the
text.

**Red-green proof.** Before implementing changed behaviour, run its new tests red on the missing
behaviour. A failed assertion or missing function or attribute introduced by the ticket qualifies;
collection, unrelated imports, setup, and environment failures do not. Keep the command, tested
state, exit status, and relevant failure output in scratch, then run green after implementation.
Test corrections may fix a mistaken test while preserving acceptance and coverage; explain the
correction and renew the relevant red-green evidence. Acceptance or scope changes need a ruling.
Commit layout is unrestricted. Before collection, review the evidence and diff against acceptance,
then run every gate green. Replay red only when evidence is suspect or explicitly required.
A ticket that keeps behaviour unchanged (prefactor, migration batch, expand or contract step), or
is wholly outside the test surface (prose, configuration, data), skips red-green proof; existing
tests stay green and land review covers the rest.

**Evidence budget.** Tie each artifact or experiment to an acceptance criterion or unresolved
question. Keep commands, tested inputs/state, outcomes, and enough output to check the conclusion;
link bulky raw output instead of copying it. Reuse evidence whose inputs and assumptions still
hold: a green result recorded with a tree hash counts for every later check of that same tree. On
reconcile, rerun the checks the incoming files affect, not unrelated artifact generation.
Stop optional evidence gathering once acceptance is supported and the named questions are resolved.
Run a measurement through the repository's own entry point, wrapped by at most one script per
ticket. Check a run by reading its receipt and outputs; write a checking script only for a check
that repeats, and reuse it across runs. After three failures from one cause in a row, walk the cause
by hand before the next run.

## Stacked tasks

A task that needs code from another unlanded task **stacks** on it: its INDEX Goal carries
`Base: <task-id>`, and its integration starts from the base task's integration, which becomes its
persistence. Each task has at most one base, and code flows only from base to stacked task. Two
tasks that need each other's code are one task, or both stack on a third task holding the shared
part.

- **Pull** by reconciling persistence, at two moments only: when a ticket needs the base's new code,
  and after retargeting, from the target branch, before land review. A pull lane whose gates fail is
  fixed on that lane like a ticket. With every ticket `done` and the base unlanded, wait for the base
  to land.
- **Retarget** once the base has landed: rebind persistence to the target branch. Land review and
  landing wait for this.
- **Remove** a base task's integration only after every task stacked on it has retargeted. Pi's
  remove refuses until then; under Claude, find those tasks by `Base: <task-id>` in other INDEX files.

## Mapped tasks

A task whose INDEX Goal carries `Map: <map-dir>` resolves one ticket of a wayfinder map. The map's
`## Standing orders` bind this task like its own: read them on entry, and copy the ones an
implementer needs into each dispatch. The map's design entry, named in the Goal, holds the
principles shared across the effort; this task's spec covers its slice and points there. A ruling
that binds other tasks of the effort goes into that design entry, as the map's Notes direct; a
ruling for this task alone is an ordinary decision. After [Close](#close), record the landing commit
and the archive path in the map ticket's resolution.

## Land review

When every ticket is `done` (and, for a stacked task, persistence is retargeted to the target
branch):

1. Run the gates on the integration head, this time with the full test suite and the whole-tree
   typecheck. A green full run already recorded for this exact tree hash counts.
2. Run code-review with the target branch as the fixed point, the integration head as candidate, the
   integration worktree as the checkout, and `spec.md` as the spec.
3. For each finding, choose fix or decline. Decline with a one-line reason; a finding whose fix
   would contradict a decision goes to the user.
4. Dispatch one `task-implementer` with every finding to fix, on a fresh lane. A behaviour-defect
   finding gets the [red-green proof](#gates) with a reproducing test; other findings need only the
   checks the fix affects. Collect it. Review again only when the user asks.
5. Report to the user: the change, the gate result, and each finding's disposition.

## Land

Landing needs the user's current instruction or a standing order that grants it. Push needs its own
grant. Land with the operation in [runtime.md](runtime.md).

## Close

1. **Promote** each in-force decision that outlasts the task to where its rule lives once the task
   is archived. Show the user a promotion list with the destination, scope, and duration of each
   decision. Write only the items the user confirms:
   - a component's placement, responsibility, or cross-module boundary → an ADR, written with
     domain-modeling, carrying the ruling date and the provenance the repository documents for rulings;
   - one module's behaviour or format → that module's documentation, docstring, or a test;
   - how work runs in this repository → the repository's agent instructions.

   If the repository documents no provenance format, record the ruling date and the decision's
   archive path in the ADR. A one-off exception or a decision whose duration is this task stays in
   the archive.

   Read `retired/` here for the history.
2. Search `.agent_state/plans/`, `.agent_state/maps/`, and tracked files for paths into this task's
   `scratch/`. Move each referenced item into the archive and tell its referrer the new path; then
   list the rest of `scratch/` to the user and delete it. Data held under an earlier approval, or
   kept for a later effort, moves into the archive unchanged; name its owner in the close report.
3. Move the task directory to `.agent_state/archives/<task-id>/`. Deleting the archive is the user's
   call.
