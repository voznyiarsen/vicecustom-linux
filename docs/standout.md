# Standout Vehicles

Under Garage, open **Standout Vehicles**, choose an empty indoor spot in a standard garage you already own and use
the vehicle’s **Add** button.
Adds require the **Experimental** switch under **Garages and properties**.

## Recipe data

Run `python scripts/gen_standoutdata.py PATH_TO_LAB_CATALOGUE.json` to regenerate
`engine/standoutdata.py` from the lab’s local research export. Keep the export and its donor saves local.
Each generated recipe identifies its source and contains the model, preset, spec and inventory item hashes,
the saved preset, ordered component words and checked child rows. Component and child tracker entries are
removed during generation. Save Garage’s parked-record writer supplies the record header, plate, footer and CRC.
It assigns new instance identifiers from the destination save.

The story-mode collection and the Mall Rats donor provide observed component words and child rows. For SaveRift
and XenoKing recipes, the parts are attributed to the named native configuration or numbered library entry.
Their child rows use Save Garage’s standard templates from the research build. VAL CIV uses the civilian
Tempesta spec and the trial’s component words and child rows. Its catalogue key is the scene preset, and its
saved preset is zero. [SaveRift native catalogue](https://github.com/Joshhooger/HTOS-web/tree/d25c78ae196f188dc492196cf1eea8650818ed5e/static/gta6-cars/native) ·
[XenoKing library v1.11.0](https://www.xenoverse2saveeditor.fun/data/gta6-cars/car_library-v1.11.0.json) ·
[Neon Tide Tempesta components](https://github.com/NeonTideVI/neon-tide/pull/8)

## PS5 test record

These results cover earlier trial builds. The dates are when the results were documented.

| Vehicle | Tester | Reported | What was observed |
| --- | --- | --- | --- |
| Valiant Tempesta Police (`VAL CIV`) | DKSus17 | 2026-12-03 | Full police appearance, emergency lights and siren, Jason’s ownership, workshop access, and persistence after saving and reloading. |
| Dre’Quan’s Widebody Dubsta | DKSus17 | 2026-12-03 | The original Widebody appearance was seen in Ocean Beach Garage. Persistence has yet to be checked. |

DKSus17 reported that the first batch made with the Save Garage 1.45.0 writer loaded on PS5, delivered a vehicle
through Scooter Bros, and survived saving and reloading. The 42 identified photographs record appearance in PS5
firmware 14.40. They include the original exposed bodywork of Bareback Cypher. DKSus17 observed an orange tracker
indicator for Rocket Slamvan. The indicator's cause is still open.

All 55 recipes were read back from synthetic saves offline. The final batch of 13 vehicles for photos passed
offline preparation in GTA VI Test Lab 1.0.0. Its PS5 load is pending.

## Capture artwork

The picker looks for `ui/art/standouts/<model>-<preset>.png`, with each hash written as eight lowercase hexadecimal
digits, and shows a vehicle icon until a capture is available. The included 720 × 405 captures are credited in
[Image credits](../ui/art/CREDITS.md#standout-vehicle-captures).
