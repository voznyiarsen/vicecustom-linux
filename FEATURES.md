# FEATURES / edit inventory

Source of truth: `vicecustom/core/savedit.apply()` + the core modules it calls.  
Old UI reference: `git show b21d3e2c:ui/app.js` and `git show b21d3e2c:engine/app.py`.  
This inventory is the follow-up checklist for making the Qt window cover every engine-supported edit (no JSON needed) while keeping the same save bytes and `vicecustom/api.py` as the only CLI/window entrypoint.

Legend: **CLI** = `vicecustom apply SLOT edits.json` accepts it (yes for every `savedit.apply` key) and/or a dedicated `set`/command exists. **Window** = current Qt window (pre-redesign) can produce it. **Exp** = experimental/guarded in engine.  
Rows marked "removed (by design)" are excluded from the window/CLI target (see KEEP_REMOVE.md).

## Removed / excluded (not a target)

| Old UI / feature | Reason |
|---|---|
| PS5/console transfer, GarlicSaves, relay/Xbox cloud, Velocity, encrypted PS5 container flow | Removed: network/console transfer surface |
| Cloud save/check, showcase/sharing, vehicle/outfit share pages | Removed: web/remote features |
| Updater, 3D previews/viewers, web themes/translations/launcher, streamer mode | Removed: web/desktop-web surface |
| Windows/macOS packaging, CI/release scripts, dev_notes/screenshots | Removed: Linux-only rewrite |

## Core / global actions

| User action (old UI) | Engine key / function | Limits / values | Exp | CLI now | Window now |
|---|---|---|---|---|---|
| Pick origin / scan saves | `api.detect`, `api.list_origin` (localorigin scan; Wine/Proton + VICTORY_DATA_DIR/WHIPLASH_DATA_DIR overrides) | local folder; case-sensitive paths | no | `detect`, `list --origin PATH` | origin list + Choose folder |
| Open/read a slot | `api.open_save` / `localorigin.read_origin_slot` | slot id e.g. SARC0015; needs keys installed | no | `show`/`set`/`apply` read slot | slot list loads on select |
| Import decryption keys (manual file) | `api.import_keys` -> `xboxsave.parse_keys` + fingerprint check; stored `$XDG_CONFIG_HOME/vicecustom/keys.json` mode 600 | gta6_save_tool.py / keys.json text; fingerprint must match | no | `keys import FILE` | Import keys… button |
| Preview changes (no write) | `patch.prepare` / `savedit.apply` dry run | any valid edits body | no | `apply --dry-run`, `set --dry-run` | Preview button (current tabs only) |
| Save edits (backup+atomic+verify) | `api.apply_edits` -> `localorigin.write_origin_slot` | refuses while game running; backup first; temp+os.replace+read-back verify | no | `apply`, `set` (writes unless --dry-run) | Save button |
| Apply raw edits.json | `savedit.apply` (all keys) via `api.apply_edits` | any engine-supported body | per-key | `apply SLOT edits.json` (**full coverage**) | Apply edits file… (full coverage via file) |
| List backups | `api.backups` (`$XDG_DATA_HOME/vicecustom/backups`) | local backup-info.json entries | no | `backups` | Backups combo |
| Restore backup | `api.restore` -> `localorigin.restore_origin_backup` | removes editor-written version only; newer game save may still win (known limitation) | no | `restore BACKUP_ID` | Restore backup button |
| Show schema / limits | `api.schema` (`savedit`/`money`/`consumables`/`fog`/`world`/`patch`) | includes `editKeys` + `windowPages` + limits | no | `schema [SECTION]` | used by window (schema-driven) |

## Money

| User action (old UI) | Engine key / function | Limits / values | Exp | CLI now | Window now |
|---|---|---|---|---|---|
| Set cash (Lucia/Jason) | `money` list items (`inv`,`idx`,`value`,`newValue`) | cash max `money.CASH_MAX` (10000); inv 0=Lucia 1=Jason | no | `set money.cash.<who>=N`, `apply` | spinbox |
| Set bank balance | `money` kind bank | bank ceiling `money.BANK_CEILING` (50000000) | no | `set money.bank.<who>=N`, `apply` | spinbox |
| Bank "stacks"/extra 85k stacks | `money` item `stacks: true` | bank only; bank cap rules apply | no | `apply` only (JSON) | no |
| Repair bank/BuckMe limit | `money` item `repair: true` | bank row | no | `apply` only | no |
| Pending deposit from sender | `money` item `from` sender | senders: `money.PENDING_SENDERS` (buckme,bills,side_activities,stores) | no | `apply` only | no |
| Set savings | `money` kind savings | per save row/value | no | `set money.savings.<who>=N`, `apply` | spinbox |
| Set stash | `money` kind stash | per save row/value | no | `set money.stash.<who>=N`, `apply` | spinbox |
| Set pending deposit amount | `money` kind pending | per row; may be empty | no | `set money.pending.<who>=N`, `apply` | spinbox |
| Bulk "max all money" / presets | composition of money edits | same limits | no | via `apply`/multiple `set` | no (old Quick Boost was web-only) |

## Ammo / guns / consumables

| User action (old UI) | Engine key / function | Limits / values | Exp | CLI now | Window now |
|---|---|---|---|---|---|
| Set ammo count for carried type | `ammo` list (`inv`,`idx`,`value`,`newValue`) | types `savedit.AMMO_TYPES` + speargun; full `savedit.AMMO_FULL`; max `savedit.AMMO_MAX` | no | `set ammo.<type>.<who>=N`, `apply` | spinbox per row (pending/preview/save) |
| Add missing ordinary ammo types / fill all | `missingAmmo` (`ammo.apply`) | lucia/jason: 'all' or [ids] | **experimental (engine marks)** | `apply` only | checkbox behind experimental switch |
| Set consumable count | `consumables` (`consumables.apply`) choice per who: 'all' or [ids] or {id:qty} | ids/max from `consumables.CONSUMABLES` / `EXPERIMENTAL` | experimental items exist | `set consumables.<key>.<who>=N|max`, `apply` | spinbox per item (experimental hidden by default) |
| Give guns/weapons to characters | `guns` (`guns.apply`) | complex choice (lucia/jason lists); weapon catalog in engine | depends | `apply` only | Guns page (add gun by hash/name, per character) |
| Fix weapon variants owned but locked | `fixVariants: true` (`weaponunlocks.apply`) | bool | no (repair) | `apply` only | Guns page checkbox |
| Give tools / repair inventory tools | `giveTools` (`givetools.apply`) | module choice | repair | `apply` only | Guns page checkbox |

## Items / wardrobe / appearance

| User action (old UI) | Engine key / function | Limits / values | Exp | CLI now | Window now |
|---|---|---|---|---|---|
| Add wardrobe/gear items | `items` (`items.apply`, add) | owner lucia/jason, item hex; item catalog in engine | some items | `apply` only | Items page add form |
| Remove shop cosmetics breaking shops | `removeItems` (`items.remove`) | ids/choice per module | repair | `apply` only | Items page action |
| Remove owned clothing | `removeClothing` (`removeclothes.apply`) | module choice | **experimental (#129)** | `apply` only | Items page action |
| Equip/unequip item by hash | `equip` (`equip.apply`) | owner+item hash | **experimental** | `apply` only | Items page action |
| Saved outfits add/clear/place | `outfits` (`outfits.apply`) | lucia/jason lists/'all', clear/place maps; retired picks skipped | **experimental** | `apply` only | Outfits page add form |
| Custom outfit editor slots | `outfitEditor` (`outfiteditor.apply`) | per-who slot edits; conflicts with outfits slot clear/place checked | **experimental** | `apply` only | Outfits page (generic/advanced) |
| Clear stuck trunk outfit slots | `clearTrunkOutfits` (`outfits.clear_trunk_assignments`) | `"lucia"|"jason"|{"who":...}` | no (fix) | `apply` only | Outfits page checkbox |
| Story hair (Lucia style/colour) | `storyHair` (`storyhair.apply`) | style hex, colour story/keep | no | `apply` only | no |
| Barber (hair/looks) | `barber` (`barber.apply`) | lucia/jason style/colour/slots per module | **experimental** | `apply` only | no |
| Magazine styles unlocks (WAiNK) | `magazineStyles` (`magstyles.apply`) | module choice | no | `apply` only | no |
| Tattoos add/remove | `tattoos` (`tattoos.apply`) | add/remove [{owner,item hex}] | no (1.55.0) | `apply` only | no |
| Character looks / NPC swap appearance | `charLooks` (`charlooks.apply`) | module choice | depends | `apply` only | no |
| Dress NPC look (worn outfit 9d26590d) | `npcDress` (`npcdress.apply`) | module choice | depends | `apply` only | no |
| Wear curated NPC garments now | `npcWear` (`npcwear.apply`) | module choice | **experimental** | `apply` only | no |
| Eye colour swap | `eyeColour` (`eyecolour.apply`) | holes-only choice | **experimental** | `apply` only | no |
| Fix inventory (repair) | `fixInventory` (`invrepair.apply`) | characters ['lucia','jason'] | **experimental** (runs first) | `apply` only | no |

## Garage / vehicles / properties

| User action (old UI) | Engine key / function | Limits / values | Exp | CLI now | Window now |
|---|---|---|---|---|---|
| List vehicles/properties/fleet | `garage.read` | read-only | no | `show --section garage` | count/preview only |
| Add vehicles | `garage.add` (inside `garage` choice) | model/owner/plate/etc per garage.py | some experimental | `apply` only | no |
| Remove/replace vehicles | `garage.remove` / `garage.replace` | by guid/index per module | may be destructive | `apply` only | no |
| Move vehicles / trunk operations | `garage.moves` / `garage.trunks` | per module | no | `apply` only | no |
| Set fuel/condition/stance/plate/owner/specs | `garage.fuel/condition/stance/plates/owners/specs` | per module; plate layout rules in garage.py | some experimental (plate/stats) | `apply` only | no |
| Upgrades/mods/part swaps/bulletproof/sirens/police kit | `garage.upgrades/mods/partSwaps/bulletproof/sirens/policeKit` | per module catalogs | experimental for some | `apply` only | no |
| Radio / tracker / tag / untrack / untag | `garage.radios/tracker/untrack/untag` | per module | no | `apply` only | no |
| Properties give | `garage.properties.give` | property ids | no | `apply` only | no |
| Fleet quick actions (repair/refuel/clean all, bigger trunk, radio all) | `garage.fleet` (`fleet_edits`) | repairAll/refuelAll/cleanAll/biggerTrunkAll/radioAll | no | `apply` JSON; `set garage.repair|fuel|clean=true` | checkboxes (repair/refuel/clean/bigger trunk) |
| Import shared car / raw garage choice | `garage` full choice | any key `_choice` reads | per action | `apply` only | no |

## World / map / teleport / player

| User action (old UI) | Engine key / function | Limits / values | Exp | CLI now | Window now |
|---|---|---|---|---|---|
| Set in-game time | `world.time` (`world.apply`) | hour 0-23, minute/second 0-59, optional month/day | no | `set time=HH:MM[:SS]`, `apply` | time field |
| Set health (Lucia/Jason context in world) | `world.health` | 1..`world.HEALTH_MAX` | no | `set health=N`, `apply` | spinbox (current value shown) |
| Set armour full | `world.armour='full'` | only 'full' | no | `set armour=full`, `apply` | checkbox |
| Reveal map regions / fog | `world.fog` (`fog.apply`) | `'known'`, `'except_southwind'`, `{leave:region}`, `{regions:[...]}`; region keys `fog.PLACE` | no | `set map=all|all-but-southwind|<region>`, `apply` | mode selector + region checkboxes |
| Teleport (load position) | `world.teleport` (`teleport.apply`) | only when `savedit.TELEPORT` is true; place/coords per teleport module | **experimental / gated** | `apply` only | dropdown behind experimental switch (place catalog) |
| Player attributes (Lucia/Jason/relationship/levels/growth/phone/charstate/worldstate/npcswap) | `world.lucia/jason/relationship/relationshipLevel/relationshipRaiseCap/levels/growth/contacts/charstate/worldstate/phone/npcswap` | per module (`player`,`levels`,`growth`,`phonecontacts`,`charstate`,`worldstate`,`phonecustom`,`npcswap`) | some experimental | `apply` only | World page advanced fields |
| Radio stations | `world.radio` (`radio.apply`) | station ids per radio module | no | `apply` only | no |

## Completion / stats / raw / presets

| User action (old UI) | Engine key / function | Limits / values | Exp | CLI now | Window now |
|---|---|---|---|---|---|
| Completion parts (checklist-backed) | `completion.<key>` keys: `savedit.COMPLETION_KEYS` (compendium,discovery,challenges,gyms,activities,robberies,fencing,activities2,hoops,vehicles,collectibles,tasks,gangs,sidemissions,stuntDiscovery,cheats,missedEvents,awards,storyFixes,hideoutWatches,heistPrep) | choice shape per module | some parts experimental (e.g. gang clear) | `apply` only | Completion page (per-key toggle + choice) |
| 100% / recompute checklist | `checklist.apply` auto-runs when completion parts changed | recompute | no | `apply` side effect | no |
| Stats editing (featured/raw stat rows) | `stats` (`_apply_stats`) | group/row/base/qual/owner/value; type ranges; money-mirror rows protected | no (but sensitive) | `apply` only | searchable featured-stats table with value editor (pending edits) |
| Raw save browser edits | `raw` (`savebrowse.apply`) | path/value edits; stale/invalid refused | **power-user / risky** | `apply` only | Raw page (section/path/value form, experimental) |
| Quick Boost presets (Starter God / Max All Money / Max Lucia&Jason / Full Ammo & Items / Full Map & Radio) | composition of money/ammo/consumables/stats/world/map edits | same as underlying edits | no (composed) | user can do via `apply`/`set` combos; no named preset command | no |
| "Fix a problem" repair actions (inventory/variants/tools/shop-cosmetics/clear trunk outfits) | `fixInventory`,`fixVariants`,`giveTools`,`removeItems`,`clearTrunkOutfits` | per module | fixInventory experimental | `apply` only | fixInventory on Raw page; others pending dedicated pages |

## Coverage summary (current)

- `savedit.apply` top-level keys reachable by **CLI apply**: yes (any JSON body).
- Dedicated **CLI set** fields: money cash/bank/savings/stash/pending, ammo by type, consumables by key, health, armour=full, time, map, garage.repair/fuel/clean. Everything else requires `apply` JSON.
- **Window (redesign in progress)**: sidebar+pages, pending-edits review (remove/discard), preview/save once via api, load/preview/save off UI thread, experimental toggle (off by default), close/switch pending warning. Pages implemented: Money, Ammo (+missing ammo experimental), Consumables, Garage fleet, World (health/armour/time/map + teleport selector behind experimental). Remaining keys have generic structured editors (no JSON) but need dedicated section pages for full usability.
- **Schema gaps for window redesign** (must be extended in `core`/`api.py`, not widget code): no structured schema for guns/items/outfits/outfitEditor/garage sub-choices/teleport places & coords/player/levels/growth/contacts/radio/charstate/worldstate/phone/npcswap/completion per-part choices/stats row catalog/raw browser paths/labels/limits/experimental flags; money rows currently require reading save to know idx/value; ammo rows same. Window should consume one enriched schema/read model.

## Unmapped / needs confirmation during redesign

- Old UI "Quick Boosts" were client-side preset bundles (exact field sets live in `b21d3e2c:ui/app.js`); redesign should define them as explicit edit-builder presets in `api.py` (not in GUI) so CLI/window share them.
- "All stats" / raw-stat search-and-edit UI: engine supports `stats` edits, but a safe row catalog/label/limit surface needs an API schema (from `savedit.stat_rows`/table names/types/ranges/protected markers).
- Completion UI had many per-part controls; each maps to a `completion.<key>` choice but per-part choice schema is spread across modules (needs a consolidated schema/export).
- Garage editor had rich per-vehicle actions (3D/standout visuals excluded); functional edits map to `garage` choice keys but need a structured action catalog.
- Teleport used a map picker; engine supports `world.teleport` when `savedit.TELEPORT` is true - need place catalog/coordinate validation surfaced by API.
- "Trophies" tab: confirm if trophy display/write maps to completion/awards/stats only (no separate savedit key); exclude any web-only presentation.
