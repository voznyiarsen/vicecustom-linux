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

These results cover the earlier 1.44.0 and 1.45.0 writers. The dates are when the results were documented.

| Vehicle | Tester | Reported | What was observed |
| --- | --- | --- | --- |
| Valiant Tempesta Police (`VAL CIV`) | DKSus17 | 2026-12-03 | Full police appearance, emergency lights and siren, Jason’s ownership, workshop access, and persistence after saving and reloading. |
| Dre’Quan’s Widebody Dubsta | DKSus17 | 2026-12-03 | The original Widebody appearance was seen in Ocean Beach Garage, and the vehicle worked and persisted after saving and reloading. |

| Photo rounds | Tester | Reported | What was observed |
| --- | --- | --- | --- |
| First batch (`01_FOTOS`) | DKSus17 | 2026-12-04 | The save loaded, Scooter Bros delivered a vehicle, and the batch survived saving and reloading. |
| Photo rounds (`01_FOTOS`–`05_FOTOS_PENDIENTES`), PS5 firmware 14.40 | DKSus17 | 2026-12-04 | All 55 variants loaded and worked, and all 55 stayed in place after saving and reloading. 54 appearance captures, including 12 from the final round. The Bareback Cypher's exposed bodywork matches the original appearance confirmed by the tester. |

The photo-round saves were made with the 1.45.0 writer. The final file, `05_FOTOS_PENDIENTES`, held 13 cars in
Test Lab's offline read-back. The Firebug Dominator worked and persisted with the other variants. It keeps the
vehicle icon: both captures show a grey car with a closed hood, while the reference shows a red livery and an
exposed supercharger. Its recipe matches the shared community build word for word, so it stays unchanged pending a
native record from the scene. DKSus17 also observed an orange tracker indicator for Rocket Slamvan. The Rocket
Slamvan worked and persisted with the others; its pre-transfer record has no known tracker entries and the cause is
open.

All 55 recipes were applied and read back on synthetic saves with the 1.48.0 integration. The console results
above come from the earlier 1.44.0 and 1.45.0 writers; the 1.48.0 integration has not been tested on PS5.

## Capture artwork

The picker looks for `ui/art/standouts/<model>-<preset>.png`, with each hash written as eight lowercase hexadecimal
digits, and shows a vehicle icon until a capture is available. The 54 included 720 × 405 captures are credited in
[Image credits](../ui/art/CREDITS.md#standout-vehicle-captures).
