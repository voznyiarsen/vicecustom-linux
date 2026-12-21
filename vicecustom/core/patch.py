# Vice Custom - edit validation and preparation for local VIctory, VODKA and Whiplash saves.
# Extracted from engine/app.py (patch_edits, patch_prepare, platform_percent, WORLD_KEYS) before the web
# server was removed; the behaviour here is the web app's, moved unchanged.
from . import money, savedit

# The World tab's edits: world.py (time, health, armour), player.py (each character and the relationship), levels.py
# (strength, cardio and focus), growth.py (the four capacity bars), fog.py (the map), and teleport.py (where the player
# loads in, the Teleport tab) while savedit.TELEPORT is on (held back from 1.49.0, on in 1.50.0); 1.55.0: radio.py (story-gated
# radio tracks turned on) and phonecontacts.py (phone contacts put back or added), both experimental
WORLD_KEYS = ('time', 'health', 'armour', 'lucia', 'jason', 'relationship', 'relationshipForce',
              'relationshipLevel', 'relationshipRaiseCap', 'levels', 'growth',
              'fog', 'radio', 'contacts', 'charstate', 'worldstate', 'phone', 'npcswap') + (('teleport',) if savedit.TELEPORT else ())


class PatchError(Exception):
    """An edit that cannot be prepared: code (for the CLI/window to show), detail, and the savedit part/field
    a bad_request was about, when it has one."""

    def __init__(self, code, detail='', part=None, field=None):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.part = part
        self.field = field


def patch_edits(body):
    """The edits of an edits.json body in the form savedit.apply takes; ValueError for a malformed one."""
    if not isinstance(body, dict):
        raise ValueError('edits must be an object')
    edits = {'money': body.get('money', body.get('changes')) or [], 'ammo': body.get('ammo') or [], 'stats': body.get('stats') or []}
    if not all(isinstance(v, list) for v in edits.values()):
        raise ValueError('edits must be lists')
    if any(isinstance(c, dict) and not isinstance(c.get('stacks', False), bool) for c in edits['money']):
        raise ValueError('stacks must be true or false')    # the bank's opt-in to its extra 85,000 stacks
    if any(isinstance(c, dict) and not isinstance(c.get('repair', False), bool) for c in edits['money']):
        raise ValueError('repair must be true or false')    # the BuckMe limit fix (issue #19)
    if any(isinstance(c, dict) and c.get('from') is not None and c['from'] not in money.PENDING_SENDERS for c in edits['money']):
        raise ValueError('from must be one of: ' + ', '.join(money.PENDING_SENDERS))   # who BuckMe pending says it's from
    if body.get('completion'):
        c = body['completion']
        if not isinstance(c, dict):
            raise ValueError('completion must be an object')
        edits['completion'] = {k: c[k] for k in savedit.COMPLETION_KEYS if c.get(k)}
    if body.get('guns'):
        if not isinstance(body['guns'], dict):
            raise ValueError('guns must be an object')
        edits['guns'] = body['guns']
    if body.get('items'):
        if not isinstance(body['items'], dict):
            raise ValueError('items must be an object')
        edits['items'] = body['items']
    if body.get('removeItems'):                 # take out the shop cosmetics that break the hair/make-up/tattoo shops (items.remove)
        if not isinstance(body['removeItems'], dict):
            raise ValueError('removeItems must be an object')
        edits['removeItems'] = body['removeItems']
    if body.get('removeClothing'):              # take owned garments back out of the wardrobe (removeclothes.py, issue #129)
        if not isinstance(body['removeClothing'], dict):
            raise ValueError('removeClothing must be an object')
        edits['removeClothing'] = body['removeClothing']
    if body.get('fixVariants') is not None:     # owned weapon variants made equippable (weaponunlocks.py)
        if body['fixVariants'] is not True and body['fixVariants'] is not False:
            raise ValueError('fixVariants must be true or false')
        if body['fixVariants']:
            edits['fixVariants'] = True
    if body.get('giveTools'):
        if not isinstance(body['giveTools'], dict):
            raise ValueError('giveTools must be an object')
        edits['giveTools'] = body['giveTools']
    if body.get('consumables'):                 # the Ammo tab's consumables, to the most a character carries (consumables.py)
        if not isinstance(body['consumables'], dict):
            raise ValueError('consumables must be an object')
        edits['consumables'] = body['consumables']
    if body.get('missingAmmo'):                 # missing ordinary ammo types, at a full load (ammo.py, experimental)
        if not isinstance(body['missingAmmo'], dict):
            raise ValueError('missingAmmo must be an object')
        edits['missingAmmo'] = body['missingAmmo']
    if body.get('outfits'):                     # the Wardrobe's saved outfits, into empty outfit slots (outfits.py, experimental)
        if not isinstance(body['outfits'], dict):
            raise ValueError('outfits must be an object')
        edits['outfits'] = body['outfits']
    if body.get('outfitEditor'):                # the Custom Outfit Editor's saved-outfit slots (outfiteditor.py, experimental)
        if not isinstance(body['outfitEditor'], dict):
            raise ValueError('outfitEditor must be an object')
        edits['outfitEditor'] = body['outfitEditor']
    if body.get('equip'):                       # equip/unequip an item by hash (equip.py, experimental)
        if not isinstance(body['equip'], dict):
            raise ValueError('equip must be an object')
        edits['equip'] = body['equip']
    if body.get('fixInventory'):                # a character's inventory repaired (invrepair.py, experimental)
        if not isinstance(body['fixInventory'], dict):
            raise ValueError('fixInventory must be an object')
        edits['fixInventory'] = body['fixInventory']
    if body.get('storyHair'):                   # Lucia's story hairstyle and colour (storyhair.py)
        if not isinstance(body['storyHair'], dict):
            raise ValueError('storyHair must be an object')
        edits['storyHair'] = body['storyHair']
    if body.get('tattoos'):                     # the parlours' tattoos, added or taken off (tattoos.py, 1.55.0)
        if not isinstance(body['tattoos'], dict):
            raise ValueError('tattoos must be an object')
        edits['tattoos'] = body['tattoos']
    if body.get('barber'):                      # the Barber: hair, colours, beards, brows and lashes (barber.py, experimental)
        if not isinstance(body['barber'], dict):
            raise ValueError('barber must be an object')
        edits['barber'] = body['barber']
    if body.get('magazineStyles'):              # Magazine beards, hairstyles and makeup unlocks (magstyles.py, experimental)
        if body['magazineStyles'] is not True and not isinstance(body['magazineStyles'], dict):
            raise ValueError('magazineStyles must be true or an object')
        edits['magazineStyles'] = body['magazineStyles']
    if body.get('charLooks'):                   # Character looks / working NPC Swap (charlooks.py)
        if not isinstance(body['charLooks'], dict):
            raise ValueError('charLooks must be an object')
        edits['charLooks'] = body['charLooks']
    if body.get('npcDress'):                    # Dress an NPC look directly in 9d26590d (npcdress.py)
        if not isinstance(body['npcDress'], dict):
            raise ValueError('npcDress must be an object')
        edits['npcDress'] = body['npcDress']
    if body.get('npcWear'):                     # Curated NPC garments worn now with drawing data (npcwear.py)
        if not isinstance(body['npcWear'], dict):
            raise ValueError('npcWear must be an object')
        edits['npcWear'] = body['npcWear']
    if body.get('eyeColour'):                   # Curated eye-colour kits with drawing data (eyecolour.py)
        if not isinstance(body['eyeColour'], dict):
            raise ValueError('eyeColour must be an object')
        edits['eyeColour'] = body['eyeColour']
    if body.get('garage'):                      # the Garage section's cars and properties (garage.py)
        if not isinstance(body['garage'], dict):
            raise ValueError('garage must be an object')
        edits['garage'] = body['garage']
    if body.get('clearTrunkOutfits'):           # clear stuck vehicle trunk outfit slots (outfits.clear_trunk_assignments)
        v = body['clearTrunkOutfits']
        if v not in ('lucia', 'jason') and not isinstance(v, dict):
            raise ValueError('clearTrunkOutfits must be lucia, jason or an object')
        edits['clearTrunkOutfits'] = v
    if body.get('raw'):
        if not isinstance(body['raw'], list):
            raise ValueError('raw must be a list')
        edits['raw'] = body['raw']
    if body.get('world'):
        if not isinstance(body['world'], dict):
            raise ValueError('world must be an object')
        edits['world'] = {k: body['world'][k] for k in WORLD_KEYS if body['world'].get(k) is not None}
    return edits


def prepare(jsav, edits, slot=''):
    """edits (patch_edits form) applied to jsav -> (edited JSAV bytes, log), as the web app's patch_prepare did
    for a save edited on this computer: an empty log is refused (no_change); an Autosave whose edited JSAV would
    pass savedit.AUTOSAVE_MAX is refused (save_autosave_too_big); the result is repadded to the game's own
    trailing zero bytes (money.repad)."""
    from . import xboxsave
    try:
        data, plog = savedit.apply(jsav, edits)
    except money.SaveError as e:                     # its detail, when it has one, names the item it was about; a
        # bad_request's names the part of the edit and the field (savedit.named), its part goes with it
        raise PatchError('save_' + str(e), str(getattr(e, 'detail', '') or ''),
                         getattr(e, 'part', None), getattr(e, 'field', None)) from e
    if not plog:
        raise PatchError('no_change')
    if slot == xboxsave.AUTOSAVE_SLOT and len(data) > savedit.AUTOSAVE_MAX:
        # the Autosave goes back into a fixed 2 MiB container slot; past this it may not fit a re-pack without compression
        raise PatchError('save_autosave_too_big', '%d bytes, at most %d' % (len(data), savedit.AUTOSAVE_MAX))
    # The editor can shrink a JSON section while preserving the old file length.
    # Export the meaningful bytes, then the zero bytes the game writes after them (money.jsav_padding).
    return money.repad(data), plog


def platform_percent(jsav):
    """The 100% checklist figure of a save, for a header made from nothing."""
    try:
        from . import checklist
        o = checklist.read(jsav, items=False)['overall']
        v = o.get('stored') if o.get('stored') is not None else o.get('computed')
        return float(v) if v is not None else 0.0
    except Exception:
        return 0.0
