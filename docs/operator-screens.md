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
| Participants | `participants`, `enroll`, `unenroll` | who and what takes part in routing, each with a code; where, how much detail, how many |
| Routing | `rules`, `rule-add`, `rule-clear`, `route`, `route-all`, `routing`, `deliver`, `answer`, `cancel` | what goes where, and whether it arrived |
| Assign | `jobs`, `assign`, `send`, `screen`, `preview` | jobs; give one out; set up and preview the device screen |
| Time | `time`, `hours`, `period` | time entered and totalled by week or pay period |
| Money | `currency`, `phrases`, `enter`, `reverse`, `journal` | entries, journal, balances |
| Incoming | `incoming`, `accept`, `refuse` | what waits for review |

`backup` and `status` copy the records and say when the copy is older than your limit;
`timer` writes a systemd timer for them and leaves it off.

## Calls made (please review)
1. No store in babb-app; it calls Assemble's provider in the same process.
2. The station holds the owner's signing key in a file (mode 0600) to read
   private boards. Anyone who can read that file can read the board.
3. The web page listens on this computer only, with a token per run.
4. Profile types group things; they grant nothing yet.
5. Demo and test data only in this repository.
6. Money and time are entered at the station only; not yet from a device.
7. A week starts Monday until set otherwise. Time counts on the day it began.
8. One currency per board, two decimal places, fixed once money is entered.
9. Backups hold no keys or tokens, and the timer is not switched on.
10. Screen size for the device preview is assumed to be 16 by 8 until you save
    another; it is not measured.
11. Every write carries the operator's signed claim. Because a claim differs each
    time, the station leaves the judging of retries to the Writer.

## Routing

Assemble's router, Genero, decides where things go (`docs/agreements/genero.md`
there). Name a thing in Inventory (`person`, `device`, `agent` or `outside`),
include it in Participants, then route to it, to a batch (a profile type) or by
rule. Calls made: detail is full unless chosen; `answer` records the answer as
given on the participant's behalf; rules added from the page match by kind
only, the command line also by assignee, customer, place, project or profile.
