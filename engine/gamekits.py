# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Gun recipes from the game's own item database, for guns.py: guns the gun shop sells whose default kit no game-written
save we have shows bought. Hashes and names only; nothing from a save.

WHERE THEY COME FROM
  The item database (story000.rpf/data/itemdatabase/catalog_sp.rpf/catalog_sp.zmt, the file tools/gen_gamenames.py
  reads) has a table (root map 5b78db8f) of the rows the game puts under a weapon it gives you: the weapon's default kit
  in its kit slot and, under the kit, one part per slot, each holding 1 and equipped. For the 44 guns whose recipe
  gundata.py and gunvariants.py took from game-written saves, the table gives that very recipe for 40 (kit, kit slot,
  every part and its slot); the other 4 differ by a part or two the saves had swapped or not yet had. So a gun the
  saves only show with a reward finish can be given the way the shop sells it.

RECIPES: weapon -> (kit, kit slot, ((part, part slot), ...)), gundata.py's shape, in the table's order.
LABELS: weapon hash -> the game's name for it (the item database's name label), for guns itemnames.py has no name for.
Not tested on a PS5 yet: offered with the other experimental guns.

  Hillinger M306 TMR (weaponspec_tacrifle_marksman_adv, the m14ebr model; NeoK182, 1.51.0). The game sells it in the
  gun shop (catalog_shop_sp lists it and its default kit). The saves we have only show it with the Black Eagle Import
  finish (weaponkit_tacrifle_marksman_adv_excon_puzzbew_01), an award (catalog_awards_sp), which gunvariants.py took
  as its recipe with no parts; this gives it the shop's default kit and its 10 parts instead.
"""

RECIPES = {
    'weaponspec_tacrifle_marksman_adv': ('weaponkit_tacrifle_marksman_adv_001', 'slotid_weaponkit_tacrifle_marksman_adv', (
        ('weaponmod_tacrifle_marksman_stock_modular_01', 'slotid_weaponmod_tacrifle_marksman_stock'),
        ('weaponmod_tacrifle_marksman_magazine_regular_01', 'slotid_weaponmod_tacrifle_marksman_magazine'),
        ('weaponmod_tacrifle_marksman_frame_modular_01', 'slotid_weaponmod_tacrifle_marksman_frame_adv'),
        ('weaponmod_tacrifle_marksman_pgrip_regular_01', 'slotid_weaponmod_tacrifle_marksman_pgrip'),
        ('weaponmod_tacrifle_marksman_hguard_modular_01', 'slotid_weaponmod_tacrifle_marksman_hguard_adv'),
        ('weaponmod_tacrifle_marksman_sight_regular_01', 'slotid_weaponmod_tacrifle_marksman_sight'),
        ('weaponmod_tacrifle_marksman_bolt_regular_01', 'slotid_weaponmod_tacrifle_marksman_bolt'),
        ('weaponmod_tacrifle_marksman_trigger_modular_01', 'slotid_weaponmod_tacrifle_marksman_trigger_adv'),
        ('weaponmod_tacrifle_marksman_muzzle_regular_01', 'slotid_weaponmod_tacrifle_marksman_muzzle'),
        ('weaponmod_tacrifle_marksman_barrel_regular_01', 'slotid_weaponmod_tacrifle_marksman_barrel'),
    )),
}

# the hashes of the names above, so a test can check them against the item database's own (catalog_sp, 5b78db8f)
HASHES = {
    'weaponkit_tacrifle_marksman_adv_001': 0x14212680,
    'slotid_weaponkit_tacrifle_marksman_adv': 0x15cab0cf,
    'weaponmod_tacrifle_marksman_stock_modular_01': 0x23526d59,
    'weaponmod_tacrifle_marksman_frame_modular_01': 0x3866518b,
    'slotid_weaponmod_tacrifle_marksman_frame_adv': 0xf05f4e82,
    'weaponmod_tacrifle_marksman_hguard_modular_01': 0x483d54b5,
    'slotid_weaponmod_tacrifle_marksman_hguard_adv': 0xf234daf9,
    'weaponmod_tacrifle_marksman_trigger_modular_01': 0xb5951bc6,
    'slotid_weaponmod_tacrifle_marksman_trigger_adv': 0x05a62561,
}

LABELS = {
    0xcf339c0d: 'Hillinger M306 TMR',
}
