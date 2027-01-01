# Identity for people and devices: proposal (step 6)

Status: proposal, 2026-12-30. Nothing built. Uncommitted (APP-D-019).

## Today
- A device signs each record; the station checks it against the paired key and
  keeps the signature inside the act.
- The station signs every write as the owner; the Writer checks that claim
  (babb-app, unpublished).
- A claim has a fixed set of fields. The named agent is claude, codex, muse or
  none. The Writer trusts one public key per operator name, from its
  environment (`bonjour_identity.py`).

So the Writer knows the station's operator signed. Which device or person the
record came from rests on the station, though the device signature is in the
log for anyone to check against the pairing record.

## Choices
| | What changes in Stream | Gives | Costs |
|---|---|---|---|
| A. Leave it | nothing | device origin checkable from the log | the Writer itself does not judge it |
| B. Claim names the device | one optional claim field, signed by the station | receipts say which device | the Writer takes the station's word |
| C. Writer holds device keys | key registry and revocation in the Writer | the Writer verifies the device | a second place for pairing; largest change to who is trusted |

People who submit their own acts may need no change: each could be an operator
with a trusted key and a board membership. I have not tested that.

## Recommendation
A for now, since you are the only person and the station is yours. Revisit B
when a second person or a second station exists.

## Decide
1. A, B or C?
2. If A: may step 6 close apart from the T-QT signing trial?
