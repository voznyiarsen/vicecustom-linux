# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""What the save and the item catalogue say of one garment hash (Save Garage feature module, read only; the Outfit editor,
outfiteditor.py, uses it to look a garment up and to choose the state it is written with).

WHAT "WORN" IS IN THE SAVE (verified for the armour vest only; see docs/outfit-notes.md)
  The game records a worn garment twice, in two sections:
    1. EquippedFlags true on the garment's row in the character's wardrobe list (inventory section d3f59a5e, list 4),
       at the garment's own slot (slotid_wardrobe_*);
    2. the garment among the IncludedKits of the SavedOutfits record the character has on (PlayerAppearance section
       9653b39d, the record whose $key is the entry's ActiveOutfitSlot): {KitName: garment, StateName: state}.
  player.py's "Wear the vest" writes exactly these two marks, and 34 game-written saves agree on them for the vest.
  StateName is not always BASE (0x44e21c90): shoes 0x1e2f0834 and one top 0xcb0c56d7 are seen. A slot is 'verified' only
  when a game-written save shows it worn (VERIFIED_SLOTS).

REFUSED (FeatureError)
  bad_hash (not 1 to 0xFFFFFFFF), bad_request, equip_layout (a section isn't laid out as above, or the outfit being worn
  can't be found or is one of the 11 saved-outfit slots).
"""
import json
import re

import featurelib as fl
import itemnames
import items
import money
import outfitdata as D
import player as P

FEATURE = 'equip'
LOOKS, K_OUTFITS, K_ACTIVE, K_SAVED, K_KITS, K_KIT, K_STATE = P.LOOKS, P.K_OUTFITS, P.K_ACTIVE, P.K_SAVED, P.K_KITS, P.K_KIT, P.K_KIT_STATE
BASE = P.KIT_BASE
WHO = ('lucia', 'jason')
OUTFIT_SLOTS = frozenset(int(x, 16) for x in D.OUTFIT_SLOTS)  # the 11 saved-outfit slots (never the outfit being worn here)
_JTAG = re.compile(r'^(?:0x)?([0-9a-fA-F]{1,8})$')

# slot hash -> its slotid_ name: the game's names the app knows, plus the gloves slot, whose name isn't in the game
# text lists but is the joaat of 'slotid_wardrobe_gloves' (f5da1b9e): both catalogue gloves sit at exactly that hash
EXTRA_SLOTS = ('slotid_wardrobe_gloves',)
SLOT_NAME = {fl.joaat(n): n for n in tuple(itemnames.SLOT_NAMES) + EXTRA_SLOTS}
# garment names found by hashing the game's naming pattern (joaat(name) == the item hash: a 32-bit match), for items the
# catalogue has no name for
EXTRA_NAMES = {fl.joaat(n): n for n in ('garment_s01_glovessports_fr1_001_001', 'garment_s01_glovessports_mr1_001_002')}
# garments whose slot the catalogue doesn't give but whose name does, used ONLY as StateName evidence (never to remove a
# kit): the chemical gloves of the bundled "Jumpsuit" outfits (game-written records, worn on a PS5 as a saved outfit)
NAMED_SLOT = {fl.joaat('garment_s01_gloveschemical_fr1_000_001'): fl.joaat('slotid_wardrobe_gloves'),
              fl.joaat('garment_s01_gloveschemical_mr1_000_001'): fl.joaat('slotid_wardrobe_gloves')}
# StateName words: joaat(word) == the StateName hash (docs/outfit-notes.md; the last seven found by marczukmichal, issue #104)
STATE_WORDS = ('base', 'down', 'raised', 'open', 'hooddown', 'hatcapbackwards', 'var_001', 'var_003',
               'tucked_short_tshirt', 'tucked_long_tshirt', 'holster_right_alt', 'no_belt',
               'tucked_mid_tshirt', 'hoodup', 'gloves_alt')
STATES = {fl.joaat(w): w for w in STATE_WORDS}
# slots a game-written save shows worn, with what shows it (nothing else is verified)
VERIFIED_SLOTS = {P.VEST_SLOT: 'the armour vest: worn in 3 game-written saves, both marks, 34 saves agree'}
# state names a catalogue slot's kits have in the bundled outfits (the evidence for StateName, not a rule)
STATES_SEEN = {}
for _o in D.OUTFITS:
    for _g, _s in _o['kits']:
        _e = items.ITEMS.get(int(_g, 16))
        _sl = int(_e['s'], 16) if _e else NAMED_SLOT.get(int(_g, 16))
        if _sl:
            STATES_SEEN.setdefault(_sl, {}).setdefault(_s, 0)
            STATES_SEEN[_sl][_s] += 1


def parse_hash(x):
    """'0xD63D6549', 'd63d6549' or an int -> int in 1..0xFFFFFFFF, else bad_hash."""
    if isinstance(x, bool):
        raise fl.FeatureError('bad_hash')
    if isinstance(x, int):
        v = x
    elif isinstance(x, str):
        m = _JTAG.match(x.strip())
        if not m:
            raise fl.FeatureError('bad_hash')
        v = int(m.group(1), 16)
    else:
        raise fl.FeatureError('bad_hash')
    if not 1 <= v <= 0xffffffff:
        raise fl.FeatureError('bad_hash')
    return v


def resolve(h):
    """What the app knows of a hash (no save needed): catalogue entry, its slot and the slot's name, category, who may
    have it, tags, and whether the slot is verified. {'known': False} for a hash outside the catalogue (and the vests)."""
    vest = next((w for w in WHO if P.VEST[w] == h), None)
    e = items.ITEMS.get(h)
    if vest:
        return {'hash': '%08x' % h, 'known': True, 'name': 'Armour vest', 'kind': 'vest', 'cat': 'armour', 'slot': '%08x' % P.VEST_SLOT,
                'slotName': SLOT_NAME.get(P.VEST_SLOT), 'who': [vest], 'tags': [], 'verified': True,
                'evidence': VERIFIED_SLOTS[P.VEST_SLOT], 'statesSeen': {}}
    if not e or e['k'] != 'clothing':
        return {'hash': '%08x' % h, 'known': False, 'who': [], 'verified': False}
    slot = int(e['s'], 16)
    return {'hash': '%08x' % h, 'known': True, 'name': e.get('t') or e.get('n') or EXTRA_NAMES.get(h) or '%08x' % h, 'kind': e['k'], 'cat': e['cat'],
            'slot': e['s'], 'slotName': SLOT_NAME.get(slot), 'who': [w for w in WHO if items.WHO_CODE[w] in e['c']], 'tags': e.get('tg', []),
            'verified': slot in VERIFIED_SLOTS, 'evidence': VERIFIED_SLOTS.get(slot),
            'statesSeen': dict(STATES_SEEN.get(slot, {}))}


# ---------------------------------------------------------------- reading the two sections
def _wardrobes(inv_txt):
    """{who: (index in PlayerInventories, [(item, slot, flag)] of its wardrobe list)}, equip_layout when unreadable."""
    try:
        invs = json.loads(inv_txt)[fl.CODE][fl.key(money.SEC_INV)][P.K_INVENTORIES]
    except (KeyError, ValueError, TypeError):
        raise fl.FeatureError('equip_layout')
    out = {}
    for nth, inv in enumerate(invs):
        iid = inv.get(P.K_INVENTORY_ID) if isinstance(inv, dict) else None
        who = next((w for w, i in P.INVENTORY_ID.items() if isinstance(iid, int) and iid & fl.M32 == i), None)
        if who is None:
            continue
        w = inv.get(P.K_WARDROBE)
        if not isinstance(w, dict):
            raise fl.FeatureError('equip_layout')
        its, sl, fg = (money._data(w.get(k)) for k in (money.K_ITEM, money.K_SLOT, money.K_FLAG))
        if not (len(its) == len(sl) == len(fg)) or not all(isinstance(f, bool) for f in fg):
            raise fl.FeatureError('equip_layout')
        out[who] = (nth, [(i & fl.M32, s & fl.M32, f) for i, s, f in zip(its, sl, fg)])
    return out


def _active(t, who):
    """The kits of the outfit `who` has on: ((start, end) of the IncludedKits array, [(kit hash, (start, end))]).
    equip_layout when the entry, the active outfit or its kits can't be located exactly."""
    try:
        s, _ = fl.walk(t, fl.CODE, fl.key(LOOKS), K_OUTFITS)
        for es, _ in fl.elements(t, s):
            m = P._spans(t, es)
            if '$key' not in m or P._hash_of(t, m['$key']) != P.OUTFIT_KEY[who]:
                continue
            active = P._hash_of(t, m[K_ACTIVE])
            if active in OUTFIT_SLOTS:
                raise fl.FeatureError('equip_layout')               # the game wears a copy in its own slot; never a saved outfit
            recs = [r for r in (P._spans(t, rs) for rs, _ in fl.elements(t, m[K_SAVED][0]))
                    if '$key' in r and P._hash_of(t, r['$key']) == active]
            if active is None or len(recs) != 1 or K_KITS not in recs[0] or t[recs[0][K_KITS][0]] != ord('['):
                raise fl.FeatureError('equip_layout')
            ks = recs[0][K_KITS]
            kits = []
            for es2, ee2 in fl.elements(t, ks[0]):
                km = P._spans(t, es2)
                kh = P._hash_of(t, km[K_KIT]) if K_KIT in km else None
                if kh is None:
                    raise fl.FeatureError('equip_layout')
                kits.append((kh, (es2, ee2)))
            return ks, kits
    except (fl.FeatureError, KeyError, ValueError, IndexError, TypeError) as e:
        raise fl.FeatureError('equip_layout') from e
    raise fl.FeatureError('equip_layout')


def _slot_of_kit(h):
    """The wardrobe slot of an outfit kit (a catalogue garment or a vest), else None."""
    if any(P.VEST[w] == h for w in WHO):
        return P.VEST_SLOT
    e = items.ITEMS.get(h)
    return int(e['s'], 16) if e and e['k'] == 'clothing' else None


def _row_slots(rows):
    """{item: slot} from a character's wardrobe rows: the game's own record of each garment's slot, which beats the
    catalogue (some worn kits, a hat for one, aren't in it)."""
    out = {}
    for i, sl, _ in rows:
        out.setdefault(i, sl)
    return out


def _kit_slot(k, rowmap):
    return rowmap.get(k) or _slot_of_kit(k)


def _records(t, who):
    """[(kit, state)] of every SavedOutfits record of `who` in the section text (all 31), for the state evidence."""
    doc = json.loads(t)
    out = []
    for e in doc[fl.CODE][fl.key(LOOKS)][K_OUTFITS]:
        if e.get('$key') == '0x%08x' % P.OUTFIT_KEY[who]:
            for r in e.get(K_SAVED, []):
                for k in r.get(K_KITS, []):
                    try:
                        out.append((int(k[K_KIT]['$data'], 16), int(k[K_STATE]['$data'], 16)))
                    except (KeyError, TypeError, ValueError):
                        pass
    return out


def state_for(t, who, h, slot, rowmap):
    """(StateName to write, why). The game's own state for this very garment when any of the character's records holds
    it (one state only); else BASE when every state seen at this slot (the bundled outfits and this save) is BASE or
    none is seen; else None: the slot's garments use other states (shoes, some tops), so BASE would be a guess."""
    recs = _records(t, who)
    mine = {st for k, st in recs if k == h}
    if len(mine) == 1:
        return mine.pop(), 'the state this garment has in another of the character\'s outfits'
    if len(mine) > 1:
        return None, 'this garment has more than one state in the save'
    seen = {st for k, st in recs if _kit_slot(k, rowmap) == slot} | {int(x, 16) for x in STATES_SEEN.get(slot, {})}
    if seen <= {BASE}:
        return BASE, 'BASE: every garment seen at this slot uses it' if seen else 'BASE: no garment at this slot was ever seen worn (a guess)'
    return None, 'garments at this slot use states other than BASE'


# ---------------------------------------------------------------- inspect
def inspect(b, who, hash_in, evidence=None):
    """The page's lookup for one character and one hash, nothing written: resolve() plus, for this save, whether the
    character has the item ('owned', its wardrobe rows), whether it is worn ('equipped': the row flag, 'inOutfit': the
    kit), 'keptElsewhere' (a row at this slot is flagged worn but its item isn't among the active kits: the game keeps
    that slot elsewhere in this save, $0xcabbe057 for head props; equip refuses it), 'status' (worn | owned | not_owned |
    half, half meaning one mark only where the slot isn't kept elsewhere), 'compatible', and 'conflicts': what an equip
    would take off (other worn rows at the slot, other catalogue kits at the slot in the active outfit). The StateName
    evidence comes from `evidence` (PlayerAppearance text) when given, else from this save."""
    if who not in WHO:
        raise fl.FeatureError('bad_request')
    h = parse_hash(hash_in)
    r = resolve(h)
    r['character'] = who
    r['compatible'] = who in r['who']
    s = fl.Save(b)
    wd = _wardrobes(s.text(money.SEC_INV)).get(who)
    if wd is None:
        raise fl.FeatureError('equip_layout')
    rows = [(i, sl, f) for (i, sl, f) in wd[1] if i == h]
    own = int(r['slot'], 16) if r.get('slot') else None
    r['wearable'] = any(sl == own for _, sl, _ in rows)            # a wardrobe row at the item's own slot (a locker copy isn't)
    ks, kits = _active(s.text(LOOKS), who)
    r['owned'] = bool(rows)
    r['inOutfit'] = any(k == h for k, _ in kits)
    rows = [x for x in rows if x[1] == own]                          # only the wardrobe row counts as worn or not
    r['equipped'] = any(f for _, _, f in rows)
    slot = int(r['slot'], 16) if r.get('slot') else None
    in_kits = {k for k, _ in kits}
    r['keptElsewhere'] = slot is not None and r['kind'] != 'vest' and any(f and sl == slot and i not in in_kits for i, sl, f in wd[1])
    r['status'] = ('worn' if r['equipped'] and (r['inOutfit'] or r['keptElsewhere']) else 'half' if r['equipped'] or r['inOutfit']
                   else 'owned' if rows else 'not_owned')
    rowmap = _row_slots(wd[1])
    r['conflicts'] = {'rows': ['%08x' % i for i, sl, f in wd[1] if f and sl == slot and i != h] if slot else [],
                      'kits': ['%08x' % k for k, _ in kits if k != h and slot is not None and _kit_slot(k, rowmap) == slot]}
    r['kitsKept'] = ['%08x' % k for k, _ in kits if _kit_slot(k, rowmap) is None]  # slot unknown: never removed
    st, why = state_for(evidence or s.text(LOOKS), who, h, slot, rowmap) if slot is not None else (None, 'no slot')
    r['state'], r['stateWhy'] = ('%08x' % st if st is not None else None), why
    return r
