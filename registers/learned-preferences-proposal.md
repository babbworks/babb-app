# Learned preferences: study and proposal for a design session

Status: proposal, 2026-12-30. Nothing is built. Uncommitted, because the source
studied is not public.

## What was studied
`workwarrior/services/operations/ww_ops/lenses.py` in niagaraassembly: eleven
inventor-named lenses, each a pure function over scoped events with a declared
method. The reduction to fewer primitives done with Muse (APP-I-016) was not
found; please point me to it.

## My reduction (a proposal, not Muse's)
| Primitive | Lenses | Over babb records |
|---|---|---|
| Select events in a window | Burroughs | what happened this day or period |
| Change between states | Baldwin, Frick | job assigned to reported to done |
| Length of intervals | Bundy, Board | time entries, what is open now |
| Count and rate by bucket | Felt, Grant, Dey, Pacioli | usual hour and pace of each kind |
| Cross-table | Hollerith | which customer goes with which place, phrase, hour |

Cooper draws Dey's result; it adds no measure.

Worth keeping from the lens code: a result names its method and a digest of its
input, counts are not read as productivity, and no lens writes.

## Proposed first build
1. A suggestion is a view over the log, never stored as fact.
2. It may fill in a field by itself: the place last used with a customer, the
   account phrase usual for a party, the job that fits the hour.
3. It never creates a record. A predicted day is a list you confirm line by line.
4. Every suggestion says why ("7 of your last 8 visits").
5. "Stop suggesting this" is a record, so it holds on every device.
6. Nothing is suggested from fewer than three occurrences.

`kind: teach` and device-side hints come after the station version is useful.

## Questions for the session
1. Is filling a field "small and harmless" for money, or only for time and jobs?
2. Which would help first: entering money, entering time, or assigning jobs?
3. May suggestions use what another person did, or only your own records?
4. Where is the Muse reduction?
