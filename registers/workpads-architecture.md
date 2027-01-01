# Jobs, companies, Stream as the record, and Workpads b-1

2026-12-30. **Proposals only, none adopted.** Companion to `workpads-study.md`. Verb names and shapes are
from gen-spec-2 Appendix B (stream `e3bdc6e`); **no act below was run through a kernel**.

## 1. How Workpads holds jobs and companies today
| Idea | What it is | Weakness for us |
|---|---|---|
| Activity Profile (`js/ActivityService.js`) | who I am when working: name, currency, tax; several allowed | local only |
| Work activity (`js/WorkActivityService.js`) | grouping bucket: own/other; field/base/remote | not a party, never shared |
| Contact record | a workpad with a name in `job`; role chips (several at once) | roles not shared |
| Block Registry | name and phone, keyed by name | renames and namesakes break it |
| Participants | inline name, phone, role, `is_org`, `is_sender` per record | copies, no identity |
| Project | a record others point to with `proj:`; money records may name only one | tag text |
| Chain | records sharing 3 random bytes | no order or integrity |

The sound idea underneath: **a role belongs to a relationship, not to a party**. The same firm can be
customer on one record and supplier on another. Keep that; replace every string with an id.

## 2. Proposed shape
| Thing | Has an id | Notes |
|---|---|---|
| Party | yes | person or organisation; "company" is a party that is an organisation |
| Own company | a party the owner designates | carries currency, tax, work week (the Activity Profile) |
| Membership | records | person in organisation, for a period |
| Place | yes | belongs to or is used by a party |
| Device | yes | assigned to a person for a period (APP-D-031) |
| Contract | yes | why work is owed: who, what, type |
| Job | yes | instruction, assignee, due, customer, place; may cite a contract and projects |
| Checklist item | yes | from `actions[]` |
| Project | yes | groups jobs and money; one project per money entry |

Customer, supplier, worker, subcontractor are never party types. They are read from contracts and jobs.
A company is **not** a board: boards are log scopes (APP-D-025, 026). How ids are cited across boards is open.

## 3. Can the Stream log be the only record of a workpad?
**Yes, if a workpad is defined as a view**: the current fold of one job (or money entry), filtered for one
recipient. Nothing called a workpad is stored. Sharing renders the view; receiving a link creates reports.

| Workpads operation | Stream form (candidate verb) |
|---|---|
| create | CREATE (2, typed value); its digest is the id |
| edit a field, `update`, amendment | SUPERSEDE (3) citing the earlier act, or a later field record |
| autosave between wizard screens | not logged: draft stays in the screen until Save |
| delete, archive | a view setting; the act stays |
| assign | ASSIGN (124, `may`), grants nothing by itself (APP-C-019) |
| ack requested, ack | facet on the job; AGREE (122, void) or ATTEST (10) |
| start, stop | RESUME/SUSPEND as babb-pi does now |
| checklist done, story | ATTEST on the item; NOTE (74) text |
| offer or quote | OFFER (60). **QUOTE (127) is secondary-only, so it cannot start a quote** |
| accept terms | AGREE citing the offer (their `commit_type` 10) |
| order, invoice, payment, expense | ORDER (54), INVOICE (126), PAY (111), EXPENSE (103): all `to`, **they post to books** |
| dispute | DISPUTE (11) citing the act |
| chain `&c=` | citations; a "chain" is what a view finds by following them |
| received URL | reported stratum; promoted when the owner accepts |

Where Stream pushes back, and what it asks of the design:
1. **Immutability.** Workpads assumes one editable object. Every "current value" rule must be stated: which
   later record wins, and what shows when two rival records exist (Stream shows rivalry, picks no winner).
2. **Duplicate law.** Identical content is one act. Re-opening the same link is harmless; two real identical
   entries need the device counter (already in the foundation design §3).
3. **Names.** Stream names are 1–32 characters of a narrow grammar (§2.4). A 64-hex fingerprint does not fit,
   and customer names are not legal names. Human names must be typed text values; ids used where a name is
   required need a short form starting with a letter. **Check this against ADR-015 before coding ids.**
4. **Money.** `to` acts need whole quantities in a declared unit and a grant; books are born on first use.
   So a casual "amount" on a job must not become PAY or INVOICE. A price on a quote stays a value or a `may`
   limit until something is really owed or paid.
5. **Kinds.** Each kind must be declared or the act refuses (712). Assemble's provider today folds only
   capture, assign, return, review and join (`provider/fold.py`); parties, jobs and contracts are new.
6. **Authority.** Fail-closed. Workpads lets the holder of a record do anything with it.
7. **Privacy.** Nothing can be deleted from a log. Contact details of real people may need to sit outside it,
   cited by digest. Undecided.

## 4. Workpads b-1 inside babb-app
Meaning proposed: **same vocabulary and capture flow, no storage of its own**.

| Layer | b-1 |
|---|---|
| Field names, PADS order, labels | keep |
| Screens | keep the ideas; babb-app pages are local web (APP-D-050) |
| RecordService | replaced: calls Assemble over HTTP; reads are views |
| Activity, contact, work-activity services | replaced by the records service |
| Ids, chain, sync | Assemble's |
| Codec | export only: `1pa` link for someone without babb-app |
| C-TRIG, markers, wrappers, finance screens | not in b-1 |

The seam helps: `record-service.md` says nothing else touches record data. In the app it is mostly true:
only 3 screens use browser storage directly (`country`, `list`, `sale-tally`).

How to depend on it. Assemble is used as the real code base with its updates. For Workpads, do **not** vendor
the whole app: `wizard.js`, `view.js` and `list.js` are large (1,800 to 2,800 lines) and built for a 240×320
phone with fields babb-app will not have. Recommend: b-1 starts as a short **written profile** (field set,
mapping to acts, export format) plus new small screens; reuse the codec file only for export. Upstream
Workpads stays as it is, apart from fixing `1pv`. The alternative, forking the app and swapping its services,
gets screens sooner and carries its storage assumptions with it.

Python: decoding links on the station needs a Python port of `1pa` (zlib raw deflate should suit **[NV]**),
or export-only, which needs just the encoder. Start export-only.

## 5. The test device
The device should **never hold or encode a workpad**. It holds job cards and records acts; the station's view
of them is the workpad. In order of effort:
| Step | Device does | Needs |
|---|---|---|
| 1 | station exports a demo job and its punches as a `1pa` link to open in a browser | exporter only |
| 2 | device shows job cards (instruction, customer, place) and punches against one | downlink (not built) |
| 3 | ticks checklist items; "done"; acknowledge | item codes |
| 4 | creates a job: pick customer and place, instruction from a list, or "unnamed, name later" | codes mapped at station |
Step 1 needs no device change and tests the mapping soonest. Creation with free text waits.

## 6. Decisions needed from the owner
1. Is a workpad a view of the log (recommended), or a record kind of its own?
2. b-1 as a profile with new screens (recommended), or a fork of the app?
3. May real people's contact details sit in an undeletable log, or only digests?
4. Do money figures on quotes and jobs stay values until invoiced (recommended)?

## 7. Suggested order
1. Settle names against ids (§3 point 3). 2. Records service: party, place, own company. 3. Contract
primitive and job as acts, run through the reference kernel with refusal cases. 4. Workpad view plus `1pa`
export. 5. Device steps 2 to 4.
