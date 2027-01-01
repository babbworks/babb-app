# Workpads study for Assemble and babb-app (second, independent pass)

2026-12-30. Read only; uncommitted. Paths are under `babbworks/`; std/ = `workpads-standard/`, kaios/ =
`workpadskaios/` (branch v0.1, b4b2210). **[NV]** = not verified. A separate study, `workpads-study.md` (with
`workpads-architecture.md`), was written the same day by another session and is left untouched; differences in §7.

## 1. Job record against ours
Sources: std/record-schema.md, std/codec.md, kaios/js/RecordService.js. Only `job` (a title string) is
required. There is no job or party entity; customer, worker and place are copied strings.

| Workpads field | Ours | Verdict |
|---|---|---|
| `job` | instruction, short line | adapt |
| `details` | instruction body | adapt |
| `actions[]` {title, notes} | **missing**: checklist | take; give each item an id |
| `story` | **missing**: account of what happened | take, as a later record by the doer |
| `customer` | customer id (records service) | adapt |
| `location` | place id | adapt |
| `worker` | person or device id | adapt |
| `date`, `date_end` | due day or period (`date` blurs done-on and due) | adapt, split |
| `meeting_time` | **missing**: appointment inside the period | take |
| `start_time`, `end_time` | derived from punches, not job fields | leave |
| `customer_phone` | contact detail of the customer record | leave off the job |
| `ref_number` | **missing**: their order or PO number | take, on contract or job |
| `tag` = `proj:<id>` | project citation | adapt to an id |
| `due_date`, amounts, tax | money records | leave off the job |
| ack-request flag; `restrict_forward` | APP-D-034; disclosure note | take; leave (enforces nothing) |
| `draft` | unsaved screen state | leave out of the log |
Also in an early prototype, `workpadsdotapp/kaios/edit.js`: **things to bring** and **things to purchase** lists,
and several workers. Take the two lists as checklist kinds; keep one assignee per job.
Missing from Workpads, keep ours: assignee id, due period, place id, contract citation, delegation, state.

## 2. Contracts (std/agreements-spec.md)
- Offers one idea that fits: the offer is never edited; acceptance and dispute are the other side's own
  records (§3, §7, §8). **take** (APP-D-065).
- Free-text terms in one field (Tier 1) as the optional body of "who and what". **take**
- Clauses with "who is bound"; milestones with trigger and release (Tier 2). **adapt later**
- State as a derived view (proposed, accepted, active, completed, disputed, cancelled). **adapt**; drop
  "reviewed" (opened it) and ratification by "a different sender" (unsigned, forgeable).
- Types are legal labels (service, employment, supply, joint venture, NDA) with **no required-field rules**, so
  it does not answer APP-D-061. Define ours per type: plain (who, what); order (+ quantity, unit); service
  request (+ place); commencement (+ start day); offer (+ price or "to be priced"). Ours, not Workpads.
- C-TRIG, arbitration, write-once markers: **leave**.

## 3. Codec, names, ids
- Frame: flag bytes, presence bitmask, length-prefixed UTF-8, deflate, base64url; dates as days since 2000,
  times as minutes (std/codec.md). It carries **one record's current state, not a log**: no device id, counter,
  signature or gap detection; CRC only in `1pv`. **leave for sync and ids.**
- Local ids are time plus `Math.random`, "must not be transmitted" (std/record-service.md). A contact is keyed
  by lower-cased name (kaios/js/BlockRegistry.js). Chain refs are 3 bytes; std/chain-protocol.md §2 itself
  records the collision limit. **leave**: fingerprint ids (APP-D-028) are better on every count.
- **adapt**: presence bitmask and minute/day integers for compact downlink job cards.
- **adapt**: per-peer code-to-label table (kaios/js/lib/symbol-table.js, scaffold) for device short codes.
- **adapt**: bundle that sends dependencies before the record (std/data-sync-bundle.md) = "a job plus only
  what it needs" (APP-D-035). Spec; build **[NV]**.
- Money is a 3-byte integer (max 167,772.15 at 2 places); the app feeds it `parseFloat`. Keep our own integers.
- **adapt**: money classification as three yes/no choices, in or out, done or owed, up or down
  (std/transaction-classification.md §2): eight plain-worded states, well suited to two buttons as the second
  way in APP-D-052. The optional account-pair byte suits APP-D-051; codes not compared with `pairs` **[NV]**.

## 4. Short entry on a keypad (kaios/)
| Technique | Where | For two buttons |
|---|---|---|
| Title only, then who and when, then the rest | js/lib/progressive-form.js | take |
| Capture in work order: process, actions, details, story | std/pads-model.md | adapt: card pages |
| Today, worker, currency filled in | js/RecordService.js `create` | take |
| Save offered from the first screens; save on screen change | softkeys.yaml, wizard.js | take; drafts stay local |
| Each key position keeps one meaning (back, next, save) | softkeys.yaml | take: short/long press |
| Saved-customer picker instead of typing | std/activity-profile.md §2.5 | take, over ids |
| Name-only entry flagged incomplete, finished later | same, §2.3 (spec) | take (APP-D-059) |
| "Save this customer?" asked after, never mid-entry | same, §2.4 (spec) | take; the app saves silently |
| `0` quick note from anywhere, linked to the open record | js/app.js | adapt: a button gesture |
| Rename field labels per template | js/GlobalSynonymsService.js | adapt, at the station |
All of this assumes a D-pad and text keys. **Nothing in Workpads solves typing a new name with two buttons**;
create it code-only on the device and name it at the station (D-36, APP-D-059). No punch or timer log was
seen in the job model **[NV]**.

## 5. Built against specified
Run here: every `kaios/test/*.test.js` with Node 20, codec harness for participants. No UI or phone test.

| Item | State |
|---|---|
| KaiOS app 0.2.0 screens, storage, `1pa` share | code present; **26 of 29 test files pass** |
| 3 failures | `flow` needs absent `../workpads-codec`; `boot-load` needs a server on :3000; `codec-c` TypeError, cause **[NV]** |
| `1pv`, the default on the share screen, with 1 or 2 participants | **encodes, then fails to decode** (run); `1pa` round-trips. Passing tests do not cover it. Through UI **[NV]** |
| Share of `ref_number`, `due_date`, `date_end`, `tag` | codec has slots; `encodeUrl` does not copy them (read, not run) |
| `worker_amount` (internal cost) | spec: never in customer links; `encodeUrl` adds it unconditionally (read, not run) |
| Contact roles | stored locally, not in the share field list |
| `workpads-cli` | does not start here (`@workpads/codec` missing); REPOS.md and its README disagree on encoding |
| `workpadsdotme` web app | `main` is a README; code on `v01`, `v01-exp`, not examined |
| Clauses, milestones, 24-bit chain layout | spec only (code makes 3 random bytes) |
| Ratification helper `js/lib/agreements.js` | built and loaded; its header says it is not; behaviour in UI **[NV]** |
| Sync, conflict handling | **none**: deferred to v0.2 (Workpads/STATUS.md); v0.1 is offline only |
Status files (2026-05) trail the code. Trust code over documents.

## 6. Conflicts with the aims
| Workpads | Ours | Take instead |
|---|---|---|
| Records edited in place; permanent delete | Stream log is authority | later records; hide in views |
| Random local ids, name keys | fingerprint of the creating record | ours |
| One flat record is job, invoice, contract and contact | job and contract separate (APP-D-063) | separate kinds |
| Money and payment roles on the job | money is its own records | cite the job |
| Holder of a link can edit, acknowledge, "ratify" | delegates and signatures | reports until accepted |
| Sharing is one URL per record; no log, no clear | station confirms, then device clears (APP-D-030) | design our own |
| JavaScript, browser storage | Python standard library | ideas, not code |
| Service documents describe in-process functions | written service agreement per service | see below |
**Service agreements:** std/record-service.md has a useful skeleton (operations, errors, "not responsible
for"), and Workpads/conformance-tests/degraded-mode-matrix.md lists failure, behaviour, rule. **take** both
shapes: add retry rule, and a failure table (station absent, storage full, power lost).

## 7. Recommendations
- **take**: checklist, bring and purchase lists; account of work as its own record; appointment time; outside
  reference; acknowledgement flag; separate acceptance and dispute records; title-first entry; incomplete
  flag; failure table in each service agreement.
- **adapt**: activity profile (name, currency, tax) into own-company settings; dependency bundle for downlink;
  code-to-label table; in/out, done/owed money entry; agreement states as a view.
- **leave**: codec as sync, ids, chain refs, name keys, storage model, C-TRIG, markers, arbitration.

Against `workpads-study.md`: its main findings and the `1pv` failure agree. Corrections: tests are 26 of 29,
not 26 of 27; quick note is key `0`, not `*` or long press.
New here: fields dropped on share, internal cost in links, money entry choices, bring/purchase lists,
service-agreement shapes.

Not read: pads-v2-encoding, financial block (beyond searches), template, TRIG, security, anonymous and
attachment specs; `original/`; most of `workpads.org`, `Works-Standard`, pitch repos. `workpadskaios-cli` is
build tooling (README only). Fetch was run on the seven main Workpads and codec repos; nothing checked out.
