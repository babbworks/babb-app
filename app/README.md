# babb-app

A station is one folder holding the records, one Stream Writer, the Assemble
services and this command line and page.

## Start a station

    python3 app/install.py --assemble <checkout> --stream <checkout>
    babb-app init --board home --owner me     # makes ~/babb-station
    babb-app up                               # Writer and page; prints the address

`init` never overwrites. `up` runs until stopped; use other commands in a second
terminal. Backups leave out `secrets/`, so keep a copy of `owner.key` yourself.

## Commands

`babb-app --help` lists them all; `--json` before a command prints what is read
as JSON. Things can be named by name, short code or id.

| For | Commands |
|---|---|
| things | `add`, `show`, `rename`, `alias`, `same`, `unsame`, `inventory`, `include`, `pair` |
| work | `assign`, `jobs`, `ack`, `incoming`, `accept`, `refuse`, `schedule`, `generate`, `delegate`, `review-rule`, `report` |
| routing | `enroll`, `rules`, `route`, `routing`, `mine`, `deliver`, `answer`, `cancel` |
| anything else | `op <service>/<operation> name=text name:=json` |

Exit status: 0 done, 1 refused, 2 partial or unknown (look before retrying).

A participant works its own list with `mine <name>` and
`answer <route> accepted --as <name>`.

## Questions, and calling from scripts

    babb-app question add "Who is the customer?"
    babb-app question answer <code> thing --thing-kind customer
    babb-app question group "The basics" <code> <code>

For agents and scripts: `babb-app --json ops` lists every operation with its
inputs; `babb-app op <service>/<operation> name=text name:=json` calls one and
prints its result. `--json` before a `question` command prints the result as is.
Exit status 0 done, 1 refused, 2 partial or unknown. A write given the same
`request_key` again does not happen twice.

## Boards

    babb-app board add western              # a child of the current board
    babb-app board add depot --under western --own-log
    babb-app board list                     # the tree; * marks where you are
    babb-app board use western              # commands now act there
    babb-app --at depot question list       # another board, this once

A board in its parent's log can be read by anyone who can read that log; use
`--own-log` for one to be kept apart. Once you have switched, each write says
which board it went to. Scripts and agents should set `BABB_BOARD` so your
switching does not move them. Needs a Stream with child boards.

## The small device

Plug it in by USB. `send` gives it the open jobs assigned to that device, or to
the person it is paired with (`pair <device> <person> <public key>`); name a
person instead to send theirs without pairing.

    babb-app device send <device>                    # clock and open jobs
    babb-pi pull && babb-pi records | babb-app device time <device>

Sending restarts the device and adds its clock entry to its log. It holds 16
jobs of 40 characters a field, kept until it loses power. Records of a minute or
more become time reports, once each. The device does not sign them, so they wait
in `incoming` until you `accept` them.

## Bonjour

`init --bonjour <checkout>` puts Bonjour under the station, with the station's
key, board and owner, so both know a thing by one id. Everything added is made
in Bonjour and sent to the board. `babb-app bonjour <words>` runs its own
commands; those that make or name things work while the station is down, and
`babb-app bonjour send` passes them on. A thing made only through Assemble
(`op records/create` without Bonjour) is not known to Bonjour.

## Running as a service

`babb-app service` writes a systemd user unit and leaves it off. The service
keeps the page's address out of the log: `babb-app url` prints it.
`ASSEMBLE_OUTSIDE_DIR` is `<station>/outbox`: what is routed to an outside
participant is left there as a file.

Settings, from `~/.config/babb-app/config.json` or `BABB_<NAME>` variables:

| Name | Meaning |
|---|---|
| `assemble`, `stream` | paths to the two checkouts |
| `bonjour` | path to the Bonjour checkout, if used |
| `url`, `token_file` | the Writer and the file holding its token |
| `board`, `owner` | the board and its owner's name |
| `key_file` | the owner's 32-byte signing seed, mode 0600 |
| `workspace` | the Writer's workspace folder (for backup) |
| `backup_dir` | where copies go; best on another disk or machine |
| `max_loss_hours` | how much work you can afford to lose; 24 if unset |
| `keep` | how many copies to keep; 30 if unset |

    python3 -m babb_app inventory      # from this folder
    python3 -m babb_app serve          # prints the local address

Tests: `ASSEMBLE_REPO=… STREAM_REPO=… python3 -m unittest discover -s tests`

Every write carries your signed claim, so the Writer must trust your key: start
it with `STREAM_BONJOUR_TRUSTED_KEYS=<owner>=<public key in hex>`. Without that it
refuses the write and says so.

`babb-app backup` copies the records, without keys or tokens. `babb-app status`
says OVERDUE when the newest copy is older than `max_loss_hours`. To restore,
copy a backup's `.writer` folder into an empty workspace and start the Writer
there. `babb-app timer` writes a systemd timer that runs the backup at least as
often as `max_loss_hours`, and leaves it switched off. Take copies while nothing is being written (a nightly time), so that
receipts and logs agree. Nothing runs these on a schedule until you set one up.

## Install

    python3 app/install.py --assemble <checkout> --stream <checkout>

Copies the three codebases at their current commits to `~/.local/opt/babb-app`
and writes `~/.local/bin/babb-app`. `--bonjour <checkout>` copies Bonjour too. Changing a checkout afterwards changes
nothing installed.

## The small device, joined

    babb-app device join tqt Ada      # once: pairs its key, gives it the station's
    babb-app device sync tqt          # its signed records in, its jobs out

Sync needs no review for the holder's own time on an `auto` board. The device
marks only records the station's receipt proves, and erases nothing. A joined
device refuses the unsigned `device send`.

## Time for another, and two entries for one time

    babb-app delegate Lead enter correct --group "Crew A"
    babb-app time 2026-12-30T07:00 2026-12-30T12:00 beds --person Ada --by Lead
    babb-app clashes                  # A entered for them, B their own
    babb-app choose 1 a

It counts at once. Where it meets the person's own entry, theirs counts until
someone chooses; both are kept and never added together.

## Screens

`babb-app screen 20 4 --device tqt --show customer,instruction,due` saves how
jobs read on a device; without `--device` it is the board's setup. `preview`
shows the result, or tries other sizes, and records nothing.

## The Stream app

`babb-app up --app` serves the Stream app in place of the operator page: top
navigation, a board switcher shared with `babb-app board use`, Home, and
Dispatch as a form. It needs a Stream checkout with child boards and
`app/screens/`. The address is printed, and kept in `secrets/app.url`.
