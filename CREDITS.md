# Credits

Save Garage is licensed under the GNU General Public License v3.0 (see [LICENSE](LICENSE)).

## Based on

- **gta6-save-editor** by CoreyLyu76, GPL-3.0 (https://github.com/CoreyLyu76/gta6-save-editor).
  Save Garage started from its version 0.2.0: the local service, the money editor (`engine/money.py`) and the
  GarlicSaves client (`engine/garlic.py`).
- **GarlicTransfer** by earthonion, GPL-3.0 (https://github.com/earthonion/GarlicTransfer).
  The PS5 Data Transfer code in `vendor/poc` comes from its version 0.3.7. See [vendor/README.md](vendor/README.md)
  for the changes. The GarlicSaves sign-in (`Garlic.sign_in` in `engine/garlic.py`) is adapted from the device
  authorisation flow of its version 0.4.0 (`electron/device_auth.cjs`): the same two requests and the same pace,
  rewritten in Python, with stricter checks of every field GarlicSaves answers, the code's own expiry, a slower pace when
  GarlicSaves asks for one, and its own installation name ("Save Garage").
- **GTA-VI-61-CheatCodes-Unlocker** (formerly GTA-VI-Early-Cheats) by EizoVoid, GPL-3.0
  (https://github.com/Eizovoid/GTA-VI-61-CheatCodes-Unlocker).
  Unlocking the 61 story cheats (`engine/cheatdata.py`, `challenges.apply_cheats`) uses its mapping of each cheat to
  its unlock entry, challenge tracker and button sequence (cheats.csv at commit 69df6155), and its finding that the
  story unlock marker lets the cheats be used before the story ends. EizoVoid tested the unlock on a PS5.
- **gta6-ps5-to-victory** by Noamb15, MIT (https://github.com/Noamb15/gta6-ps5-to-victory).
  The experimental Xbox Series save support (`engine/xboxsave.py`) ports its code for the game's ASAV save container
  (`src/asav.rs` and `src/victory.rs` at commit a930de4): the header and its checksum, the integrity trailer, the LZ4
  block decoder, the conversion between the PS5 and Xbox versions of a save and the Xbox "Save Game Header". The MIT
  licence's notice is at the top of `engine/xboxsave.py`. The rest of the module (the checks and error codes, the LZ4
  packer, SHA-256 from a given state, the key-file reading and the API) is Save Garage's own. The experimental saves from
  VIctory and Whiplash (`engine/platforms.py`) write a slot's files ("0", the "Save Game Header" as "1", and the
  "manifest") the way its `src/victory.rs` does.

## Contributors

The people who helped make Save Garage, as the app's Credits view and the README list them, with their pull requests
and issues.

- **HelloMoon-1**: PS5 Pro send-back support, the PS5 menu names in every language, troubleshooting for players in
  China, safer send-backs, reusing a download, saves on this computer, the transfer diagnostic, the save-padding fix,
  and the plate and spot-picker ideas ([#10](https://github.com/NotHGM/save-garage/pull/10),
  [#14](https://github.com/NotHGM/save-garage/pull/14), [#18](https://github.com/NotHGM/save-garage/pull/18),
  [#23](https://github.com/NotHGM/save-garage/pull/23), [#35](https://github.com/NotHGM/save-garage/pull/35),
  [#31](https://github.com/NotHGM/save-garage/issues/31), [#32](https://github.com/NotHGM/save-garage/pull/32),
  [#33](https://github.com/NotHGM/save-garage/pull/33), [#34](https://github.com/NotHGM/save-garage/pull/34),
  [#40](https://github.com/NotHGM/save-garage/pull/40), [#42](https://github.com/NotHGM/save-garage/pull/42),
  [#41](https://github.com/NotHGM/save-garage/pull/41)).
- **ImNotTom**: the PS5 Pro findings behind the send-back fix ([#10](https://github.com/NotHGM/save-garage/pull/10)).
- **NexusRisen**: fixes for cash stats, edit ordering and GarlicSaves outages, and the plate idea
  ([#38](https://github.com/NotHGM/save-garage/pull/38)).
- **ShujiJaeger**: the strength, cardio and focus levels and the capacity bars
  ([HelloMoon-1/save-garage#4](https://github.com/HelloMoon-1/save-garage/issues/4),
  [#22](https://github.com/NotHGM/save-garage/pull/22)).
- **slaysohard** (on Discord): the fully unlocked save used to research garages, clothing, properties, the bank tier and the full map.

## Changes in Save Garage

Modified from the projects above, November 2026:

- New ammo and stats editing (`engine/savedit.py`, `engine/statnames.py`) and the matching API.
- New web interface and artwork (`ui/`, `assets/`, `tools/`).
- Optional access from other devices on the home network, with a client allow-list.
- Signing in to GarlicSaves with your own account (1.30.0), adapted from GarlicTransfer 0.4.0's device authorisation,
  in place of the shared worker key GarlicSaves has revoked.
- Renamed and rebranded; new default port 7283; comments translated to English.
- Sending back to consoles that ask for the newer console information and IPv6 data (1.31.0, GitHub issue #7),
  ported by HelloMoon-1 (pull request #10) from ImNotTom's findings on a PS5 Pro, and the help that names the
  network adapter when it has no IPv6 address (1.31.1, pull request #14), and the Windows adapter lookup without psutil
  with the launchers adding missing packages (1.31.2, pull request #18), both also by HelloMoon-1.
- Setting the strength, cardio and focus levels in both places the game keeps them (1.32.0), from ShujiJaeger's
  finding that the game reads them from ScriptCharacterPhysique (HelloMoon-1/save-garage issue #4).
- The four capacity bars (1.33.0, pull request #22): writing both attribute copies and the stats' points and rank
  together, and checking on a PS5 that 100 stays after the game saves, from ShujiJaeger.
- The send-back hint when the PS5 reconnects without opening the IPv6 data connection, the Windows firewall guide
  (docs/transfer-network.md) and trying another link-local address on a retry (1.33.0, pull request #23), by
  HelloMoon-1.
- 1.35.0: unlocking the 61 story cheats (engine and API), with EizoVoid's cheat mapping from
  GTA-VI-61-CheatCodes-Unlocker.
- Xbox Series X|S saves, experimental and not tested on an Xbox yet (engine and API): reading, editing and writing the
  game's save container, and converting a save between the PS5 and Xbox versions, ported in part from Noamb15's
  gta6-ps5-to-victory.
- 1.37.0: saves from other platforms, experimental and not tested there yet: Open a save file takes a save from an Xbox
  Series (a cloud save download), VIctory or Whiplash as well as a PS5 one, the editor works on it as on any file on this
  computer, and it goes back for its own platform or another (VIctory's import zip, a Whiplash backup or slot folder, the
  Xbox files for PC builds, or into a PS5 download's save). The slot files follow Noamb15's gta6-ps5-to-victory.
- 1.37.0, by HelloMoon-1: sending back waits for the last files and ends with a clear message when the PS5 stops early
  (pull request #32), an earlier download can be used again when the saves on the PS5 look unchanged (pull request #33),
  and a save on this computer opens without the PS5, to edit, export or put back into a save of a PS5 download
  (pull request #34).
- 1.37.0: picking shooting-range courses one by one, as spec8320 asked when reporting that gold is written as 4
  (issue #37).
- 1.37.0: fixes from NexusRisen (pull request #38), rewritten for Save Garage: a cash edit changes only that
  character's cash stat and moves their cash-plus-bank stat with it (the money stats found by name), ammo and cash edits
  go in before a bank edit that takes rows out, a GarlicSaves outage ends a job with its own message, saving several
  saves at once needs the sign-in, the job log keeps an error's whole traceback, a save's list of changes survives a
  restart, putting one save's original back keeps the other saves' edits, the optional tasks percentage is worked out
  as the game does, and the Save data browser takes no negative offset and keeps a character's capacity bars and
  running meters read-only.
- 1.37.0: the transfer diagnostic, by HelloMoon-1 (pull request #40) from Isaac吃人's investigation of a Japanese PS5:
  when the PS5 asks for information Save Garage can't supply and then stops before any file arrives, a note under "The
  PS5 stopped before any file arrived" says so, and Show details names the request.
- 1.37.0, ideas rebuilt on Save Garage's own Garage: plates (changing the plate of a car parked in your garages, tested
  on a PS5; a plate for a car you add isn't working yet), built on NexusRisen's pull request #38 and HelloMoon-1's pull
  request #41, and "Add a car here" on any free spot and the "parked here" link in the model list, from HelloMoon-1's
  pull request #41 (not tested on a PS5 yet).
- 1.37.0, by HelloMoon-1 (pull request #42) and a follow-up: a save ends with the zero bytes the game writes (a zero
  byte, then 1 to 16 more up to the 16-byte boundary), so a slot no longer becomes unreadable after Garage additions,
  and files saved on this computer, PS5 file exports and recoveries are padded the same way.
- 1.37.0: sending back to a Japan-only PS5 (PS5 Digital Edition 日本語専用), which asks for an account value (registry key
  0x8c0) before it takes a save: Save Garage reads the value from the PS5 when downloading and gives it back on
  send-back. From Houtic's report and logs (issue #43); not tested on a Japan-only PS5 yet.
- 1.37.0: Consumables on the Ammo tab, asked for by Cy9oz (issue #44): each character's Adrenaline, Zombix, Cigarettes
  and Macizo Cigars go up to the most they can carry (3, 5, 40 and 3), one at a time or with "Max all consumables";
  tested on a PS5 for Lucia's Adrenaline and Zombix, not yet for Jason's or for the Cigarettes and Macizo Cigars.
- A new interface design with GTA VI artwork, character cards, skill rings and weapon and vehicle pictures (see
  "Artwork, images, fonts and icons" below).

## Research

- **slaysohard** (on Discord) provided a GTA VI save with nearly everything in the game unlocked: full garages with
  upgraded vehicles, every clothing item, all properties and the bank's top tier. Decrypting and studying it shows
  where the game keeps these, which is what editing them in Save Garage builds on: the Premium tier's fourth money box
  ($2,000,000), and the last 167 of the map's 889 regions, which its game-written map list holds.
- The save container's encryption, integrity trailer and header checksum were worked out by **alfizari**
  (GTA-6-Save-decrypt, https://github.com/alfizari/GTA-6-Save-decrypt), with checksum fixes by **earthonion**, and the
  Xbox "Save Game Header" was first documented by **LilBigJP** (ztrx-ps5-save-import,
  https://github.com/LilBigJP/ztrx-ps5-save-import, GPL-3.0), as gta6-ps5-to-victory credits them. No code of theirs is
  in Save Garage.
- How VIctory (Marvisak/VIctory, GPL-3.0) and VIctory-NVIDIA (trustno1-coder/VIctory-NVIDIA, GPL-3.0) keep a title's
  saves (the folders, the versions and the manifests) and share them (F1 > EXPORT SAVE and IMPORT SAVE) was read from
  their source as documentation, to write saves those builds take. No code of theirs is in Save Garage.
- The layout of an Xbox cloud save download (the `reconstructed/` and `wgs/` folders) follows
  **xbox-cloud-save-downloader** by ardax12, MIT (https://github.com/ardax12/xbox-cloud-save-downloader), read as
  documentation. Save Garage only links to it, in the steps from an Xbox to a PS5: it doesn't include, run or automate it,
  and never handles Microsoft sign-ins. A player who uses it signs in on Microsoft's own page and downloads their own
  cloud save, read-only.

## Services and assets

- **GarlicSaves** (https://garlicsaves.com) decrypts and re-encrypts saves and derives Data Transfer keys. Save
  Garage signs in to it with your own GarlicSaves account and sends the worker key GarlicSaves gives that sign-in.
- **psutil** by Giampaolo Rodola, BSD 3-Clause License (its licence is in the package): finds the IPv6 address of the
  network adapter a PS5 uses when it asks for IPv6 data.
- **The key values for Xbox-format saves are not part of Save Garage.** They are published in `gta6_save_tool.py` of
  alfizari's GTA-6-Save-decrypt, which has no licence, so Save Garage never ships that file or anything from it: it reads
  four values out of a copy the user gives (or downloads at the user's request, checked by its SHA-256), never runs it,
  and checks the values against a fingerprint that can't be turned back into them.

## Artwork, images, fonts and icons

These are not covered by the GPL, which covers Save Garage's own code and drawings.

- **GTA VI artwork and game images are (c) Rockstar Games / Take-Two Interactive**, used in a fan-made tool. Save Garage
  is not made, approved or endorsed by Rockstar Games or Take-Two Interactive. The official artwork in `ui/art` comes
  from Rockstar Games' GTA VI website (https://www.rockstargames.com/VI), resized. The weapon and vehicle pictures in
  `ui/art/weapons` and `ui/art/vehicles` come from GTA Wiki (https://gta.wiki), resized; they show GTA VI and are used
  as fair use under the wiki's own tag for game images (the wiki's CC BY-NC-SA 3.0 licence covers its text, not these
  files). `ui/art/CREDITS.md` credits every image, with a link to its source and its uploader, and the app shows the
  same credits in its Credits view.
- **Archivo** (Omnibus-Type) and **Onest** (the Onest project authors) fonts, SIL Open Font License 1.1
  (`ui/fonts/Archivo-OFL.txt`, `ui/fonts/Onest-OFL.txt`).
- **Lucide** icons, ISC licence (`ui/icons-LICENSE.txt`). The GitHub mark is from Simple Icons, CC0.
- The Save Garage wordmark, the app icon and the gun and ammo icons were drawn for Save Garage. `tools/make_art.py`
  draws the scene of the README banner; it contains no game assets.
