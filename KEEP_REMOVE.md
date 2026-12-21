# Vice Custom → small Linux save editor: keep / remove plan

Baseline commit `b21d3e2c` (v1.1.81). Work on branch `linux-save-editor`.
Final tree: `vicecustom/` (`core/`, `api.py`, `cli.py`, `gui.py`), `tests/`,
`pyproject.toml` (one command: `vicecustom`), `README.md` (<60 lines),
`LICENSE`, `NOTICE`, `CREDITS.md`, `KEEP_REMOVE.md` (this file, kept as the record).

## Baseline (step 1)

Run before any change, system Python 3.14 / pytest 9.1.1 (the repo `.venv` has no
pytest; `cryptography` 44.0.3 in the venv pin range, newer in system Python):

- (filled in when the run completes — see the commit that adds this file)

Known from the task brief, untouched repo with newer `cryptography` than pinned:
119 failed, 23 errors, 2750 passed, 266 skipped.

## Keep (moved to `vicecustom/core/`, logic unchanged)

The import closure of `savedit` + `money` + `localorigin` + `platforms` +
`xboxsave` + `savekeys` + `checklist` (123 modules; traced with AST incl. lazy
imports inside functions — `savedit.apply` reaches most of them):

- Save format/crypto: `xboxsave.py` (Xbox-format ASAV — VIctory/VODKA/Whiplash use
  it too; MIT notice kept), `platforms.py` (NOT Xbox-only: container folders,
  manifests, `make_asav`/`newest`; its zip/profile/cloud helpers become unused but
  the file is kept whole so written bytes cannot drift), `savekeys.py` (readable
  stat/field names, not encryption keys), `encsave` NOT kept (PS5-only).
- Origins/write safety: `localorigin.py` (backup first, temp folder + `os.replace`,
  read-back verification — unchanged except Linux game-process guard and Linux
  folder candidates).
- Edit engine: `savedit.py`, `money.py`, and every module `savedit.apply` lazily
  imports (`garage*`, `guns`, `items`, `consumables`, `ammo`, `outfits`,
  `outfiteditor`, `equip`, `barber`, `tattoos`, `charlooks*`, `npc*`, `world`,
  `player`, `levels`, `growth`, `fog`, `radio`, `phonecontacts`, `charstate`,
  `worldstate`, `phonecustom`, `teleport`, `npcswap`, completion parts:
  `compendium`, `discovery`, `challenges`, `gyms`, `activities`, `activities2`,
  `robberies`, `fencing`, `hoops`, `vehicles_compendium`, `gangs`,
  `collectibles2`, `tasks`, `sidemissions`, `socialposts`, `storyfixes`,
  `hideoutwatches`, `heistprep`, `checklist`, `savebrowse` (raw edits), plus all
  data tables they import (`*data.py`, `charlookscache.py`, `gamenames.py`, … —
  generated, not hand-edited).
- Data files the engine reads by path: `engine/bodysliders.json` →
  `vicecustom/core/bodysliders.json`; `ui/map/ground.bin.gz` →
  `vicecustom/core/ground.bin.gz` (teleport grid; `teleport.GRID_FILE` path-only
  change). `standout.ART` pictures are UI-only; `picture()` then returns `None`.
- `LICENSE`, `NOTICE`, `CREDITS.md`, all copyright headers, observed-save comments.

## Extracted from `app.py` / `ui/app.js` before deletion (step 3, into `core/patch.py`)

From `app.py`:
- `patch_edits` validation/normalisation: money `stacks`/`repair` must be bool,
  money `from` ∈ `money.PENDING_SENDERS`; `completion` filtered to
  `savedit.COMPLETION_KEYS`; `world` filtered to `WORLD_KEYS` (moved with the
  constant); per-part object checks; `fixVariants`/`magazineStyles` bool-or-object.
- `patch_prepare` effects that change written bytes / whether anything is written:
  empty log → `no_change`; Autosave edited JSAV longer than `savedit.AUTOSAVE_MAX`
  → refused; `money.repad` of the edited JSAV before writing (local-origin path).
- `platform_percent` (checklist overall %, header fallback) — used by the old
  local-origin send-back call.
- `xbox_keys` / `xbox_install_keys`: parse + fingerprint-verify the user-supplied
  key file. Downloading (`xbox_fetch_keys`) is dropped.
- `local_origin_custom_paths`/`local_origin_remember` semantics: remembered manual
  folders (max 8) in config.

From `ui/app.js`: no numeric limit lives only in JS — caps come from server/engine
reads (`money.scan` item `max`, `consumables.read` per-item `max`,
`world.HEALTH_MAX`, `savedit.AMMO_FULL`/`AMMO_MAX`, stat `TYPE_RANGE`). The JS-side
compositions that affect bytes are the presets/quick actions, reimplemented in
`api.py` as named edit builders: garage fleet (`repairAll`/`refuelAll`/`cleanAll`),
consumables `all`, ammo full loads. Anything else found during extraction is listed
in the extraction commit message.

## Linux changes (behaviour additions, no byte changes to saves)

- `localorigin.running_game_processes()`: was Windows-only (returned `[]` on Linux,
  so the write-while-running guard was OFF). Now also reads `/proc/*/cmdline`
  (not `comm`, which truncates), matching the existing `GAME_PROCESSES` basenames
  in any argv token — covers Wine/Proton launches (`Z:\…\vodka.exe`). Tested
  against a fake `/proc` tree.
- `localorigin.default_candidates()`: keeps `*_DATA_DIR` overrides and Windows
  `APPDATA`/`LOCALAPPDATA` when present; adds `$WINEPREFIX`, `~/.wine`, and Steam
  `compatdata/*/pfx` (+ `$STEAM_COMPAT_DATA_PATH`) prefixes, mapping
  `drive_c/users/*/AppData/{Roaming,Local}` to the same Windows defaults.
  Manual folder (picker / `--origin`) always allowed and remembered.
  Your saves (told 2026-12-22): `/home/tsuchinoko/games/Larp/data/7952987A` —
  use folder picker, `--origin /home/tsuchinoko/games/Larp/data`, or
  `VICTORY_DATA_DIR=/home/tsuchinoko/games/Larp/data`.
- Paths: old Windows defaults were `APPDATA`/`LOCALAPPDATA`-built; on Linux all
  paths are case-sensitive (no `normcase` folding beyond what the code already did
  for dedup keys — `_norm_key` still applies `os.path.normcase`, a no-op on Linux).
- XDG storage: config + keys → `$XDG_CONFIG_HOME/vicecustom/` (`~/.config/vicecustom/`),
  backups → `$XDG_DATA_HOME/vicecustom/backups/` (`~/.local/share/vicecustom/backups/`).
  Old storage: `<data>/xbox/keys.json`, `<data>/backups/local-pc/`,
  `<data>/config.json` (`localOriginPaths`), where `<data>` was
  `%LOCALAPPDATA%\ViceCustom` (Windows desktop), `~/Library/Application Support/ViceCustom`
  (macOS), `$XDG_DATA_HOME/ViceCustom` (Linux desktop) or repo `data/` (source run).

## Remove

- PS5 transfer + `vendor/`, GarlicSaves (`garlic.py`), local/relay workers
  (`localworker.py`, `relayworker.py`, `workers/`), Velocity (`velocity.py`),
  encrypted PS5 images (`encsave.py`), Xbox console/cloud (`xbox_cloud/`,
  `backends.py`, `cloudcheck.py`), platform zip import/export and conversion
  (the `app.py` endpoints; `platforms.py` itself stays, see Keep),
  `website/`, showcase/sharing (`showcase.py`, `avatarshare.py`, `outfitshare.py`;
  `vehicleshare.py` stays only because `garage.py` imports it for shared-car edits),
  streamer mode (app-only), updater (`updater.py`, `bootstrap.py`, `ed25519.py`),
  3D previews/downloads (`models3d*.py`, `packs3d.py`, `studio.py`, `assetcache.py`,
  `mmhq.py`(check), UI art), translations (`garmentnames_i18n.py`), `ui/`,
  `launcher/`, Windows/macOS support (`winfirewall.py`, scripts, `.github/workflows`),
  `dev_notes/`, screenshots/assets, `docs/`, `scripts/`, `tools/`, `data/` runtime.
- Engine modules only the web app used: `app.py`, `main.py`, `drafts.py`,
  `recentsaves.py`, `copyedits.py`, `reapply.py`, `slotreuse.py`, `savetimes.py`,
  `gtatitles.py`, `garments.py`, `itemcode.py`, `houserepairs.py`, `moddedlooks.py`,
  `trophydata.py`, `wardrobecheck.py` (full drop list = closure complement, 36 files).
- Tests: JS-string/Node/browser tests and tests for removed features;
  save-behaviour tests kept (imports retargeted to `vicecustom.core`).

## Characterization (step 2, recorded on untouched code, fake clock fixed)

Via `savedit.apply` on synthetic saves (`tests/synth.py` builders), repeated runs
identical. Golden SHA-256 of outputs (pre-move; must match post-move):

- money cash edit: `f5f5d0008b8488df8ddc91114105cdf9645a450ee1e048fbe453224c983cdcbe`
- consumables `all` (both) + pistol ammo to 100: `9396feeb7f532ff6f3288dd87e23c022d60490c70923b1540ec4dde147c18a17`
- generic int32 stat edit: `66f344b52c69c063bec51d7d3642ba75e3048bc63b594d8ee4e400fcfe085147`
- AES round-trip (`xboxsave.encode`/`decode`, made-up keys, `newest(now=1700001000)`):
  `87036e91399a10004a6ea4ab2809c80a6ff8c62c386e7d1fa511517217a000da`;
  `platforms.slot_files(asav)['1']`: `ae2376cac868499456a67deb511187f35bced844bcb56c0f1ec4673640cc4d9d`

## Known bug reported, not silently fixed

`localorigin.restore_origin_backup` removes only the `v<newVersion>` the editor
wrote. If the game saved again afterwards (writing `v<newVersion+1>` or later),
restore deletes the editor's version but the game's newer version still wins on
next load — the pre-edit state does not come back. Kept as-is; documented in README.

## Must not change

Written bytes for same input+edits (golden hashes above); `localorigin` write
safety (backup → temp folder → `os.replace` → read-back verify); `LICENSE`/`NOTICE`/
`CREDITS.md`/headers; README line “Based on Save Garage by NotHGM
(https://github.com/NotHGM/save-garage)”; About dialog with Credits;
`vicecustom --version` + modified/unofficial statement; observed-save comments.
