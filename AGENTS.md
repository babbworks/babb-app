# Notes for agents working on babb-app

babb-app is the operator tool for Babb: profiles, boards, grants, team records and
deploying setups to devices (babb-pi decision D-38). It is at the planning stage.
`PLAN.md` and the two `LAB` files are proposals, not adopted.

This is a generic codebase and it is public. It holds no real names, crews or
customer data, only invented demo data (APP-D-002).

## Direction

Design wide: selective sync of names, customers, projects and accounts to devices
and people; no single screen owns an entity; services kept separate (APP-D-006 to
APP-D-008). Money and accounting follow STREAM Gen Spec 2 section 8.8.

## Read before acting

| Need | Look in |
|---|---|
| What has been decided | `registers/decisions.csv` |
| What is waiting on the owner | `registers/questions.csv` |
| Work and its state | `registers/tasks.csv` |
| Gaps found in the plan | `registers/findings.csv` |
| Candidates nobody has adopted | `registers/ideas.csv` |
| Concepts from studied repositories | `registers/concepts.csv` |
| What a profile means elsewhere | `registers/profiles.csv` |
| Business things, in and out | `registers/catalogue.csv` |
| Where the sources live | `registers/sources.csv` |
| How to record | `docs/recording.md` |

## Rules

- Proposals stay labelled until the owner adopts them. Only the owner records a
  decision. Silence is not one.
- Decisions made in babb-pi that bind this tool are listed with `origin`
  `babb-pi`; the text there wins if the two differ.
- STREAM is defined in `babbworks/stream`. Check the spec before saying what it
  does. Claim no conformance.
- Work on a branch in a worktree under `~/work`. Commit and push only when asked.

## Checks

    mach sheets lint registers
    mach sheets build registers
