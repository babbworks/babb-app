# Workpads study: what Assemble and babb-app should take

2026-12-30. Read only; nothing committed. Companion: `workpads-architecture.md` (jobs and companies,
Stream as the record, a Workpads "b-1"). Paths are under `babbworks/`. "std/" = `workpads-standard/`,
"kaios/" = `workpadskaios/` (branch v0.1). **[NV]** = not verified.

## Summary
- Workpads has **no company entity and no job entity**. A record's `job` is a title string; customer,
  worker and place are strings. A contact is the same record with the name stored in `job` and the
  organisation in `customer` (`kaios/js/screens/wizard.js` `renderContactIdentity`).
- Worth taking: the field vocabulary, four-part capture order, progressive entry, roles held per record,
  and the agreement ideas (acceptance is a separate record; disputes are separate records).
- Not worth taking: mutable records, name-keyed contacts, local ids, random chain refs, URL frames as sync.
- **Bug:** the default share format `1pv` cannot decode a record that has participants (see Q5).

## Q1. Job fields (`std/record-schema.md`; `kaios/js/RecordService.js` `encodeUrl`)

| Workpads | Ours | Verdict |
|---|---|---|
| `job` (only required field; title) | instruction, short line | adapt |
| `details`, "Work content" group | instruction body, materials | adapt |
| `actions[]` {title, notes} | checklist items, **we lack this** | take, give each an id |
| `story` | return note from the worker, **we lack this** | take, as a later record |
| `customer` (string) | customer id | adapt |
| `customer_phone` | contact detail of the party | leave on the job |
| `location` (string) | place id | adapt |
| `worker` (string) | assignee: person or device id | adapt |
| `date` | due day or period; it blurs work date and due | adapt, split |
| `meeting_time` | appointment inside the due period, **we lack this** | take |
| `start_time`, `end_time` | not job fields: views of punch records | leave |
| `date_end` | end of due period or project | adapt |
| `due_date` | payment due, on money or contract | leave on jobs |
| `ref_number` | outside reference (order or PO number) | take |
| `tag` with `proj:<uid>` | project citations | adapt to citations |
| `draft` | local unsaved state, not logged | adapt |
| `ACK_REQUEST` flag | optional acknowledgement (APP-D-034) | take |
| `RESTRICT_FORWARD` flag | disclosure note; enforces nothing | adapt |
| `activityId` (local only, never shared) | which of our companies or lines of work | take the idea |
| `uid`, `attachment`, `url` | fingerprint id; material digest | leave `uid`, adapt the rest |

Missing from Workpads: assignee id, due period, place id, contract citation, job state per assignee,
who may assign or accept.

## Q2. Agreements (`std/agreements-spec.md`; `chain-protocol.md` §11)

| Offer | Verdict |
|---|---|
| Acceptance is the other party's own record; the offer is never written into (§3) | take; matches APP-D-065 |
| State as a view: proposed, accepted, active, completed, disputed, cancelled (§9) | take; drop "reviewed" (opened-it signal) |
| Dispute and amendment as separate records citing the original (§8) | take |
| Terms as free text in one field (Tier 1) | take as the optional body of the primitive |
| Clauses, each with type and who is bound; milestones with trigger and release (Tier 2) | adapt later, for staged work |
| Subtypes: service, employment, supply, joint venture, NDA (§6) | leave; legal labels, not what is required |
| Ratified when records with `commit_type` come from a different sender (§3) | leave: unsigned, anyone can claim it |
| C-TRIG bytecode, server arbitration, hardware Markers (§3–§5) | leave |

It says little about **what each type requires**, which APP-D-061 asks for. Proposed (ours, not Workpads):

| Type | Required beyond who and what | Assumed |
|---|---|---|
| Plain (the primitive) | nothing | date, state "our claim" |
| Service request | place or the customer's default place | no price yet |
| Order | quantity, unit | due open |
| Commencement of service | start day | standing until ended |
| Offer or quote | amount or "to be priced" | validity open |

## Q3. Codec and names (`std/codec.md`, `naming-convention.md`, `data-sync-bundle.md`)
- Frame = template byte(s), presence bitmask, length-prefixed UTF-8, deflate, base64url. Dates as days since
  2000, times as minutes, money as a 3-byte integer plus decimal position.
- **Not usable for device sync**: it carries one record's state, not a log; no device id, counter,
  signature or gap detection; only `1pv` has a CRC. Ids are local and "must not be transmitted"
  (`record-service.md`). Names are the values themselves.
- Money tops out at 167,772.15 with 2 decimals, and the app passes floats in (`parseFloat`).
- Useful: presence bitmask for compact downlink lists; minor-unit integers; the peer-scoped symbol table
  idea (`kaios/js/lib/symbol-table.js`, a scaffold) for device short codes mapped to names.
- "Data sync bundle" moves dependencies with a record (template, contact, list). Good shape for "push a job
  with only what it needs" (APP-D-035). Verdict: adapt the shape, not the bytes. Built state **[NV]**.

## Q4. Short entry on a keypad (`kaios/`)
| Technique | Where | For two buttons |
|---|---|---|
| Three tiers: title only, then who and when, then full | `js/lib/progressive-form.js` | take |
| Four tabs in work order: Process, Actions, Details, Story | `std/pads-model.md` | adapt: card pages |
| Defaults: today, worker from profile, currency and tax from activity | `js/ActivityService.js` | take |
| Pick a saved contact; offer to save a new one after the record, never during | `std/activity-profile.md` §2.4 | take |
| "⚠ incomplete" flag on a name-only entry, finished later | same, §2.3 | take (fits APP-D-059) |
| Per-template and global renaming of field labels | `js/GlobalSynonymsService.js` | adapt at station |
| Quick note from anywhere | `*` or long press | adapt to a button gesture |
These assume a text keypad. None solves typing a new name with two buttons: create it unnamed or
code-only on the device and name it at the station (D-36, APP-D-059).

## Q5. Built against specified
| Item | State |
|---|---|
| KaiOS app v0.2.0: wizard, list, view, share, finance, chain, contacts | code present; 26 of 27 test files pass. UI and phone **[NV]** |
| `test/flow.test.js` | cannot run: `../workpads-codec` absent here; repo seems now to be `babb-codecs` **[NV]** |
| `1pa` share round trip with participants | works (run 2026-12-30) |
| `1pv` (default in `js/screens/share.js`) with 1 or 2 participants | **decode fails** at library level; no participants works. Through the UI **[NV]** |
| Contact roles (`roles[]`) | stored locally, **not shared** (absent from `encodeUrl` fields) |
| `workpads-cli` | does not start from this checkout (missing `@workpads/codec`) |
| Web app | code on branches `v01`, `v01-exp`; `main` is a README only. Not run |
| Chain ref layout (anchor, participant slot, sequence) | spec only; code uses 3 random bytes (`genChainRef`) |
| Clause blocks and milestones | spec only (no match in app JS or CLI) |
| Location entries in the Block Registry | spec only; `BlockRegistry.js` holds name and phone |
| Project tag `proj:` | built; project record type **[NV]** |
| Agreements, C-TRIG, markers libraries | loaded in `index.html`; behaviour **[NV]** |
Docs disagree with each other and the code (`STATUS.md` 2026-05-04 is older than the app; `FEATURES.md`
says `agreements.js` is not loaded, `index.html` loads it). Trust code over docs.

## Q6. Conflicts with our decisions
| Workpads | Ours | Resolution |
|---|---|---|
| `update` merges, `save` replaces, `delete` is permanent | log is authority (APP-D-009) | updates become new acts; delete becomes hide |
| Random local id, never sent | fingerprint id (APP-D-028) | use ours; drop theirs |
| Contact keyed by lower-cased name | ids survive renaming (APP-D-015) | ids; names are records |
| Received records join your own store | unsigned = report (APP-D-029) | store as reports |
| Anyone holding a link can ACK or "ratify" | delegates and signatures (APP-D-033, 055) | station verifies |
| "Agreement" records double as job or invoice | contract and job are separate (APP-D-063) | separate them |
| "Business Profile" renamed Activity Profile | owner's company named on every job (APP-D-036) | own-company party |
| JavaScript, browser storage | Python standard library (APP-D-047) | keep UI ideas; services in Python |
| "Contract" never used for service interfaces | APP-D-062 | no conflict |

## Recommendations
- **take**: PADS order; actions checklist; story as return note; appointment time; outside reference; ack flag;
  separate acceptance and dispute records; progressive tiers; incomplete flag; roles per relationship.
- **adapt**: activity profile into own-company settings; contact picker over ids; agreement state machine as a
  view; `1pa` link as a shareable export of a job; dependency bundle for device downlink.
- **leave**: storage model, ids, chain refs, name keys, C-TRIG, markers, arbitration, security wrappers
  **[NV: not reviewed]**, `1pv` until fixed.

Not read: `pads-v2-encoding-spec.md`, financial, template, TRIG, security, anonymous and attachment specs;
`original/`; `workpadskaios-cli`, `workpads.org`, `Works-Standard` beyond its opening, pitch repos.
Account-pair codes were not compared with `pairs`.
