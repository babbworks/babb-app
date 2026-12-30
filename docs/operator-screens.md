# Operator screens (first build)

Status: built under "proceed, review in batches"; the calls below await review.

`babb-app` is a command line and a local web page over the Assemble services
(`babbworks/assemble`). It keeps no records of its own: the Stream log is the
authority. `PLAN.md`'s separate store predates that decision.

| Screen | Command | Shows and does |
|---|---|---|
| Inventory | `inventory`, `add` | every thing by kind; add one |
| Profile types | `profiles`, `include`, `exclude` | things gathered under a name |
| Device | `devices`, `pair`, `unpair` | devices and who holds each |
| Assign | `jobs`, `assign`, `send` | jobs; give one out; preview the device screen |
| Incoming | `incoming`, `accept`, `refuse` | what waits for review |

## Calls made (please review)
1. No store in babb-app; it calls Assemble's provider in the same process.
2. The station holds the owner's signing key in a file (mode 0600) to read
   private boards. Anyone who can read that file can read the board.
3. The web page listens on this computer only, with a token per run.
4. Profile types group things; they grant nothing yet.
5. Demo and test data only in this repository.
