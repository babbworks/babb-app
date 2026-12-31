# babb-app

A station is one folder holding the records, one Stream Writer, the Assemble
services and this command line and page.

## Start a station

    python3 app/install.py --assemble <checkout> --stream <checkout>
    babb-app init --board home --owner me     # makes ~/babb-station
    babb-app up                               # Writer and page; prints the address

`init` never overwrites. `up` runs until stopped; use other commands in a second
terminal. Backups leave out `secrets/`, so keep a copy of `owner.key` yourself.

Settings, from `~/.config/babb-app/config.json` or `BABB_<NAME>` variables:

| Name | Meaning |
|---|---|
| `assemble`, `stream` | paths to the two checkouts |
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
and writes `~/.local/bin/babb-app`. Changing a checkout afterwards changes
nothing installed.

## Screens

`babb-app screen 20 4 --device tqt --show customer,instruction,due` saves how
jobs read on a device; without `--device` it is the board's setup. `preview`
shows the result, or tries other sizes, and records nothing.
