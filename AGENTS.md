# Notes for agents working on babb-app

babb-app is the operator tool for Babb: profiles, boards, grants, team records and
deploying setups to devices (babb-pi decision D-38). It is at the planning stage.
`PLAN.md` and the two `LAB` files are proposals, not adopted.

This is a generic codebase and it is public. It holds no real names, crews or
customer data, only invented demo data (APP-D-002).

## Read before acting

| Need | Look in |
|---|---|
| What has been decided | `registers/decisions.csv` |
| What is waiting on the owner | `registers/questions.csv` |
| Work and its state | `registers/tasks.csv` |
| Gaps found in the plan | `registers/findings.csv` |
| Candidates nobody has adopted | `registers/ideas.csv` |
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
