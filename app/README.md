# babb-app

Needs a running Stream Writer and checkouts of `stream` and `assemble`.

Settings, from `~/.config/babb-app/config.json` or `BABB_<NAME>` variables:

| Name | Meaning |
|---|---|
| `assemble`, `stream` | paths to the two checkouts |
| `url`, `token_file` | the Writer and the file holding its token |
| `board`, `owner` | the board and its owner's name |
| `key_file` | the owner's 32-byte signing seed, mode 0600 |

    python3 -m babb_app inventory      # from this folder
    python3 -m babb_app serve          # prints the local address

Tests: `ASSEMBLE_REPO=… STREAM_REPO=… python3 -m unittest discover -s tests`
