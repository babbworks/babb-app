# Recording

Everything that arises (decisions, questions, work, findings, ideas, observations)
is recorded the same day in its register. Nothing worth keeping lives only in chat.

The CSVs in `registers/` are the source of truth. `registers/registers.xlsx` is
generated; never edit it. WORK/Tasktivity may also track the work; Linear is
optional and never required.

| Arises | Goes in | Id |
|---|---|---|
| An owner decision, with the owner's words and date | `decisions.csv` | APP-D-001 |
| Something only the owner can settle | `questions.csv` | APP-Q-001 |
| Work to do | `tasks.csv` | APP-T-001 |
| A gap, contradiction or defect | `findings.csv` | APP-F-001 |
| A concept or primitive found in a studied source | `concepts.csv` (cites its `sources.csv` row) | APP-C-001 |
| What "profile" means in a studied project | `profiles.csv` | APP-P-001 |
| A thing in business, for a profile here or to send back to another project | `catalogue.csv` | APP-B-001 |
| Work needed to complete Assemble | `assemble_work.csv` | APP-W-001 |
| A candidate or insight | `ideas.csv` | APP-I-001 |
| What the owner or a user saw in use | `observations.csv` | APP-O-001 |
| A trial: claim, method, evidence, limits | `experiments.csv` | APP-E-001 |
| A build someone ran | `releases.csv` | APP-R-001 |
| A document or repository relied on | `sources.csv` | APP-S-001 |

- Rows are never deleted or renumbered. Retire one by changing its `status` and
  saying why, with the date, in its last text column.
- `standing` says what kind of truth a row is: owner-confirmed, measured, read
  (taken from documents, not run), proposed or explored.
- Unknown is written `unknown`, not guessed.
- After editing: `mach sheets lint registers`, then `mach sheets build registers`.
