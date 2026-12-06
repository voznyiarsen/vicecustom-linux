# Wyman's Classic Car Collection and the WAiNK scan sweep (1.52.0)

Report: aliamin2006 on Discord, Save Garage 1.50.0, PS5. The Completion tab's WAiNK pick was used on a save where the
'67 Transgressor had been scanned, paid for and collected, and the other four cars were not. Afterwards:

- the mission still asks for the '70 Riata's parts;
- the wrecks are gone from Key Lento, Southwind and Shoeless Keys, and WAiNK gives no scan prompt;
- nothing waits at the scrapyard, Wyman never calls, and there's no 1,500 BuckMe request and no W marker;
- this has lasted through several in-game days and story missions.

## What the sweep writes

The Completion WAiNK and underwater lines both pick collectibles2 `scantargets`. That marks every one of the 146 keys
of the numbered family (prefix state 73eb3813, `%03d` 001..146) in UniqueCollectibles as (save time, 5) and sets both
lines to 100. It never writes the five `wyman<car>vehicle` keys; neither does 'everything' or extras.

The wrecks vanished and the scan prompt went with them, so the Wyman shells are scan targets this sweep marked, which
puts them in the 146 family. The chain only moves on the game's own scan event (Wyman's text, then the stage). So the
flags say scanned while the chain still waits.

## What the saves here show (6 Dec 2026, 83 distinct decrypted saves under saves/, research_scratch/, backups/,
dev_scratch/ and /home/helm/sandbox)

- `wyman{kitcar,mamba,riata,transgressor,deviant}vehicle` (5e4079bb, cc5a1921, d2ab4b7d, 252dbd4a, 64cc6f26) are the
  five entries of the Collections page's Wyman group: the game text `PROG_COLLECT_EXP_WYMAN_STAT1..5` holds the car
  names, and `PROG_COLLECT_EXP_WYMAN_DESC` reads "Help Wyman source parts to rebuild classic cars".
- In every game-written save all five are (0, 0). They are found only in bulk-edited 100% saves: VIC, the mega save
  and the owner's marked playthrough, where all five share one timestamp, or (1, 5) from an editor.
- `unlock_flow_story000_wyman_cars` (the unlock lists) is 2 in the late saves and 0 in the early ones. It shows the
  chain was offered, not how far it got.
- No save here has a Wyman car in a garage. The model hashes in section dbf71c51 are catalogue rows, not owned cars.
- The 146 family is never split: only #046 is pinned (an underwater discovery). Groups found minutes apart (47..51,
  99..103, 119..128) look like a dive or one session. Nothing ties any number to a Wyman shell. 33 underwater + 108
  WAiNK = 141 leaves 5, but the game text names at least 2 Transgressors, 3 Riatas, 2 to 3 Mamba GTs and 2 Kit Cars,
  so the shells may be counted inside the WAiNK 108, or the counts differ.
- Not located: the chain's stage, the BuckMe payment request (1,500), the scrapyard delivery and the W blip. No
  section of any save here holds a value that tracks them, because no save is from inside the chain.
- The script data (out/script_code) is empty and the PSO script files hold no Wyman or shell hash, so the game files
  don't settle it either.

## The reporter's saves (6 Dec 2026)

aliamin2006 sent three decrypted manual saves from one playthrough. They are kept outside the repo as private,
untrusted data, and only derived findings are written here. None of the three is from after the sweep, and none is
from inside the chain.

| Save | Saved (UTC) | Subtitle | Story |
| ---- | ----------- | -------- | ----- |
| 1    | 20 Nov 2026 | Swamped | 18.8% |
| 2    | 20 Nov 2026 | Girls' Trip | 30.7% |
| 3    | 22 Nov 2026 | Welcome to Vice City | 39.6% |

- **Scan family:** 6 of 146 found in all three. They are #046 to #051, each with its own game timestamp, from one
  dive (#046 a day earlier). A sweep would have marked all 146 with one shared save time. The WAiNK line is 0% and the
  underwater line is 18.18% (6 of 33).
- **Wyman:**
  - `unlock_flow_story000_wyman_cars` is 0 in all three;
  - the five Wyman entries are (0, 0);
  - no Wyman car is in a garage.

  So Wyman's Classic Car Collection hadn't been offered yet.
- **Only save 3 has Wyman as a contact:** the group-chat text in ScriptTextMessage (d7cf1098), plus entries in
  ScriptCellphoneSim, ScriptSocialMedia and PersChars. ScriptBankLedger has a $50 row with Wyman as the other party
  (f0e40798 = 0x01d27a98, amount a662d8be, type 6d0bd92f 0xC0000002). His BuckMe request for a car would likely be a
  row of this ledger, and his texts would be in ScriptTextMessage: diff these first in the saves listed below.
- Nothing here locates the shells, the stage or the request. The repair stays out. Still needed:
  - the save he plays now (after the sweep);
  - and, from any Ultimate Edition player, the saves listed below.

## The reporter's stuck save (1.53.0, 6 Dec 2026)

aliamin2006 then sent his current saves: encrypted PS5 images, decrypted on the owner's local helper with the
codec keys. Like the earlier ones, they are kept outside the repo, and only derived findings are written here. Three
of the story saves are the same pre-chain saves as before (Swamped, Girls' Trip, Welcome to Vice City). The fourth
and the profile are new:

- **Profile (sdimg_SAVEDATAPlayer):** not a story save, so not read.
- **SARC0004, "Bricked Up", saved 6 Dec 2026, story 64.3%:** this is the stuck save.

### What the sweep marked in SARC0004

The sweep is in it, as one edit. A single timestamp, the save time of an edit about 2.5 days earlier, is on 386 unique
and 460 infinite entries:

| Category | Swept | Game-written |
| -------- | ----- | ------------ |
| 146 family | 134 | 12 (#046 to #051 from the old dive, #099 to #103, #106) |
| Unnamed 112 | 100 | 12 |
| Flamingos | 125 | |
| Watches | 27 | |
| Infinite table | 460 | |

So it wasn't the WAiNK pick alone. The flamingos and playlists pick, or Pick everything with experiments, was in it
too. The checklist reads 100% on waink, underwater, both flamingo/playlist rows, Kenton and card sets.

### The chain state in SARC0004

- **Unlock entry:** `unlock_flow_story000_wyman_cars` is 2.
- **The Transgressor:** `wymantransgressorvehicle` is **(1, 5)**, and the other four Wyman entries are (0, 0). Save
  Garage never writes these keys, so (1, 5) is how the game marks a collected car. This confirms the second condition
  of the gate.
- **Wyman's text thread (ScriptTextMessage, d78473bf, entries {9525e813: text hash, 943db143: flags}), in order:**
  1. "Project cars..."
  2. "Any luck on that Transgressor?"
  3. "YES!! ... I'll send Sparky out to grab it."
  4. "Hell yeah ... Should only need one more."
  5. "Last one!" (three Transgressor shells)
  6. "Any luck on those '70 Riata shells?" / "Still looking."
  7. Six texts with unresolved hashes.
  8. "Looks like we can finally get started on this Kit Car."
  9. "Got one here. Someone's been taking care of it."
  10. "That's a wrap on the '70 Riata."
  11. "Abandoned gas station in Shoeless Keys." / "Come get it."

  He says he never found those Riata wrecks. So after the sweep the script took the swept keys for found shells:
  - it sent the location texts;
  - it moved the Riata on to being built ("I'll let you know when we're done with it");
  - it started the Kit Car.

  It then never finished the build, never sent the BuckMe request and never showed the W marker: the reported state.
  The ledger has no Wyman row in this save.
- **Where the Transgressor shells are:** three unnamed keys, 459290fb, 53c7ad65 and b02ce62e. These are game-written,
  within half an hour of each other, in the same order in both saves below. They are found in exactly the two
  game-written saves whose thread shows Transgressor shells found: his, and saves/SARC0001 (two Transgressor and two
  Mamba GT shells by its texts). They are found in none of the 30 game-written saves with the chain offered but no
  shell found. #106 is not one of them: it is found in a save with no Wyman texts. So the shells are most likely
  among the 112 unnamed keys, not in the 146 family. The 146 family stays gated as well, since nothing shows it is
  free of mission scans. The Riata, Mamba GT and Kit Car shell keys are not pinned.

### What 1.53.0 changes

- **Unnamed keys gated too.** scan_gate now also holds back the unnamed keys:
  - the category is `unidentified`, with the aliases `playlists` and `flamingoplaylists`;
  - naming any of them raises `mission_scans`;
  - 'everything' leaves them out and logs `unidentified_left_out`;
  - the two flamingo/playlist lines on the Completion tab say why;
  - the flamingos alone are still offered.
- **The Transgressor shells are reported.** read() lists them (`WYMAN_SHELLS`, never written).

### Still no repair

- **The chain stage moved on the swept keys:** the Riata is "wrapped" and the Kit Car is started. Where the script
  keeps that is not located, so clearing the keys back to (0, 0) would not give a state any game-written save holds.
  It could leave the chain further off than now.
- **The other cars' shell keys are not pinned:** the Riata's, Mamba GT's and Kit Car's.
- **What would settle it:** a game-written save just before and just after one Riata shell is found in normal play,
  from any Ultimate Edition player. That would show both the key and whether a stage record moves with the text.

## What 1.52.0 does

- **Sweep held back.** collectibles2 `scan_gate()` opens the 146 family only when:
  - the story line is 100%;
  - all five Wyman entries are found (5 or 7).

  Otherwise naming scantargets, waink or underwater raises `mission_scans`, and 'everything' leaves the family out
  with a `scantargets_left_out` log entry. read() reports `scanGate` and `blocked` on the three categories. The
  Completion tab shows the reason on both lines, skips them in "Pick everything", and has a note under the summary.
- **Effect on played saves.** No game-written save has a Wyman car marked, so for played saves the gate stays shut
  until a save shows how the game marks a collected car. Only the bulk-edited 100% saves open it.
- **No repair yet.** Which family numbers to clear, and whether clearing them alone respawns the wrecks and restarts
  the chain, is unknown.

## Saves needed to build the repair

All must be game-written (no Save Garage edit in between), from the same playthrough and with Ultimate Edition. Note
the in-game step at each save:

1. **Just before and just after scanning one Riata wreck** (the scan prompt, before texting Wyman). This shows which
   family number or other key the scan sets and its stateFlags.
2. **After the last Riata wreck is scanned**, then **after Wyman's "Hit me on BuckMe for labor" text** (payment
   request open, W marker shown). This shows the stage and the BuckMe request record.
3. **After paying the 1,500**, then **after collecting the Riata at the scrapyard**. This shows the delivery, the car
   in the garage, and whether `wymanriatavehicle` goes to 5 (the gate depends on this).
4. **A save with the Transgressor collected and nothing of the Riata scanned.** This is the state the repair must
   restore.
5. **Optional: the reporter's save as it is now**, plus a copy before any further play. This shows what the sweep left,
   and lets a repair be tested on it.

From 1 and 4 the repair can clear exactly the shell keys of cars past the chain's stage, back to the (0, 0) a
game-written save at that stage holds. It would verify after writing, as invrepair and lookrepair do, and refuse when
the layout differs. From 3 the gate can be checked against a car really collected in play.

Undoing a sweep outright is possible to detect: the sweep wrote every untouched member with one shared timestamp, the
save time of that edit. But putting those entries back to (0, 0) is only safe once 1 and 4 show that the chain
resumes when the shells are unscanned and doesn't need its stage written as well.
