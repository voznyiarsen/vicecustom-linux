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
