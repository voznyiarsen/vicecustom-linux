# Collectible cards: what picking one up writes (GitHub #121, 1.52.0)

Report: sauronshotdogs on #121. After Save Garage's "mark collectible cards found", the 100% line and the Collections
menu were full, but the cards were still on the map, no card items were in the inventory, and Don't Touch My Deck
stayed at 0 of 3. Two PS5 saves were uploaded, made just before and just after picking up one card in the same session
(title PPSA01547). Both were decrypted on the test PS5's helper and read only; nothing from them is in the repo.

## Which save is which

SARC0001 is the "after" save: the card's entry and both card counters are one higher (below), and its pickup time is
52 seconds before that save's time. SARC0000 is the "before" save, about 14 minutes earlier.

## What the pickup wrote (everything that changed and belongs to the card)

1. **The table entry** (InfiniteCollectibles, section e4fcc5fa). Card key `dacfae14` went from
   (bulk edit time, 5, 1, 0) to (pickup time, 5, 2, 0): timestampsSec set to the real pickup time, stateFlags kept at 5,
   foundCounts 1 to 2, turnedInCounts kept at 0. The game took the card although the table already called it found.
2. **The stats** (section 0635cbd9). `numcollected.collectiblecards` 481 to 482 and `numcollected.collectibles`
   614 to 615. Nothing else card related: `totalprogressmade.soldsportscards` stayed 100,
   `lifetimemoneyearned.soldsportscards` and the sets-turned-in row `numcollected.<3207163f>` (0) did not move, and no
   row that could be a set or trophy counter changed.
3. **The card item** (inventory section d3f59a5e). Jason picked it up, so Jason's inventory (1) got one new main-list
   row: item `aed8c9f4`, SlotIds `slotid_pocket` (dfb35a06), parent Jason's own character row, quantity 1,
   EquippedFlags false. It was appended at the end of the main list, with its Items entry `(row << 4) | 1` appended at
   the end of Items, and a GUID with the console's high 32 bits. This is the same shape consumables.py writes for a new
   pocket row. Lucia's inventory got nothing.
4. **AwardIds** of Jason's inventory (767f4a33) got one new id, `eea10820`, with value 1, inserted in the middle of the
   list. On the owner's earlier card pickups AwardIds gained 2 to 8 ids per interval for many reasons, so this one can't
   be tied to the card, and its meaning is unknown.
5. **The catalog** (unlock lists 6df5d2cf / 7f587594) did not change: `aed8c9f4` was already state 18, as every card
   item is from early on.

Everything else that changed is the session itself (position, clock, distances, vehicles, police, world persistence,
a removed weapon kit, a tutorial id the owner's saves have had since before their first card).

## What is not in the save

- **No map pickup record.** The only new world-persistence entry (ClearData) is where the "before" save was made, not
  where the card was picked up. No section holds a pickup list for cards. So the map most likely follows the table
  entry together with something the game derives (probably the card item: a card the player holds is not on the
  map). The bulk edit wrote the entry without the item, the card stayed on the map, and picking it up raised
  foundCounts to 2, the way the game records a second pickup of an infinite collectible.
- **No set or trophy counter.** One card in a set the table already called complete moved nothing. The trophy text is
  "Collect and complete three full card sets"; with no counter in the save, set completion is evaluated by the game at
  pickup (or turn-in) from the cards held, and the trophy is reported to the PS5 at that moment. An edit that only
  writes save data can't trigger it.
- **Turning in.** This save has 44 cards at stateFlags 7 with turnedInCounts 1 (the player's sold or turned-in cards)
  and $33,620 in `lifetimemoneyearned.soldsportscards`, with the sets row still 0. So state 7 / turnedIn 1 is what
  selling a card writes, and 44 cards sold this way left the sets row at 0.

## Why "give the card items" is not built

Writing what the game writes needs, for each card key, the item id the game gives for it. The save has no link
between the two: the table key isn't derived from the item id (the old brute force found nothing), no section holds
both, and GUIDs can't be used to pair held cards with pickup times (the new row's low GUID bits are below the console's
highest, so they don't count up with time). Pinned pairs, from game-written pickups only:

| Table key | Item id | Label | Source |
|---|---|---|---|
| e33a6d7a | dc2dcd96 | General Surgeon - Pink | owner's saves, A3 to A4 |
| 31934269, 351ae1d5 | 6eab07b0, 78830409 | Leroy Rook - Silver, Anthony Herndon - Silver (which is which not split) | owner's saves, A5 to A5as |
| dacfae14 | aed8c9f4 | label not known | this report |

That is 3 to 4 of 480. The item ids of the other cards, and which 13 or so cards make up each of the 18 sets, are not
in any save here. An option that gives items for 4 cards would not help with the trophy and would mislead, so none is
offered. The existing cards option is unchanged (checklist line only, card_items: 'skip').

## What would settle it

- The full key to item table, from the game's files (the collectible placement data that names the card item for each
  pickup), not from saves.
- Which items form each set (the 18 set descriptions are in the game text; the members are not).
- Then a PS5 test: give one complete set's items with the entries in the game's shape, and see whether the map clears
  and whether the set counts on load, on the next pickup, or only when turned in. If the trophy only fires on the
  pickup that completes a set, the useful edit is "every card of three sets but one", leaving the player one pickup per
  set.

Until then the advice for #121 stands: to earn Don't Touch My Deck, collect (or re-collect) the cards in the game. A
card the edit marked found can still be picked up and it goes into the pocket as a real card item.
