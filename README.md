# Vice Custom — Linux save editor
A small local tool that edits **VIctory, VODKA and Whiplash** story saves on Linux:
a Qt window (`vicecustom`, no arguments) and a CLI (`vicecustom <command>`).
> Vice Custom is an independent **modified, unofficial** version of Save Garage,
> not made or supported by NotHGM.
> Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)
Originals are backed up before every write, written atomically as a new version
folder, and read back and verified. Writes are refused while the game is running
(detected via `/proc/*/cmdline`, including Wine/Proton launches).
## Install
```sh
python3 -m venv .venv && .venv/bin/pip install .
.venv/bin/vicecustom            # opens the window; no network or browser involved
```
## Keys (you supply them)
Keys are never bundled or downloaded. Import the file you already have
(published `gta6_save_tool.py`, read as text only, or a `keys.json`):
```sh
vicecustom keys import gta6_save_tool.py
```
Fingerprint-checked, stored mode-600 at `$XDG_CONFIG_HOME/vicecustom/keys.json`
(`~/.config/vicecustom/keys.json`). Old storage was `<data>/xbox/keys.json` —
`%LOCALAPPDATA%\ViceCustom\xbox\keys.json` (Windows),
`~/.local/share/ViceCustom/xbox/keys.json` (Linux desktop), or `data/xbox/keys.json`
(source run); import that file once. Backups moved from `<data>/backups/local-pc/`
to `$XDG_DATA_HOME/vicecustom/backups/`.
## Finding your saves
Searches `VODKA_DATA_DIR` / `VICTORY_DATA_DIR` / `VICTORY_HOME` /
`WHIPLASH_DATA_DIR`, Windows defaults when present, and Linux Wine/Proton prefixes
(`$WINEPREFIX`, `~/.wine`, Steam `compatdata/*/pfx`). A native folder works too,
and a picked folder is remembered:
```sh
VICTORY_DATA_DIR=/path/to/game/data vicecustom detect
vicecustom list --origin /path/to/game/data
```
## CLI
```sh
vicecustom detect [--json]
vicecustom list --origin PATH [--json]
vicecustom show SLOT [--section money|ammo|items|consumables|garage|world|map|stats|completion] [--origin PATH] [--json]
vicecustom set SLOT money.cash.lucia=5000 ammo.pistol.jason=100 [--dry-run]
vicecustom apply SLOT edits.json [--dry-run]   # everything the engine can do; see `vicecustom schema`
vicecustom schema [SECTION]                    # valid keys, ids and limits for edits.json
vicecustom backups
vicecustom restore BACKUP_ID
vicecustom keys import FILE
```
## Known limitation
Restore removes only the version this tool wrote. If the game saved again
afterwards, that newer version still wins on load. Keep your own copies too.
## Credits and licence
See `CREDITS.md`; GNU GPL v3 (`LICENSE`) plus `NOTICE`. This fork is covered by
synthetic tests only — no in-game testing is claimed. `KEEP_REMOVE.md` records
what was kept, removed and extracted.
