# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Fix Lucia's look after a story hairstyle (Save Garage feature module; tested on a PS5, see RISK): the Tools &
hair repair for piercings that show on her after a hair change (Discord, 1.50.0: "I changed my hair and it glitched and
caused me to have facial piercings. I took them all off but there's one floating on my head"; Patch: "a random piercing
in her hair").

RISK: tested on a PS5 by presidentsdaughter on 6 Dec 2026: on a manual save of Credit Check (54%), the repair took out
  the 6 piercings in her base look 3db5f65a, and once sent back and loaded from Load Game they were gone in the game.
  The same repair on the Autosave of that save changed nothing she could see: the game writes the Autosave over as soon
  as it saves again (app.date_edited, 1.52.0, and the page's Autosave notes), not a fault of the repair.

WHAT WAS FOUND (1.51.0)
  The story-hair write of 1.48.0 to 1.50.0 replaced only the 8 KitName digits of hair kits: run again on copies of the 68
  game-written saves on the development machine with the 1.50.0 engine, every kit it replaced is a hair style or colour
  in the game's own part data (player_story000_00 parts: kind hair, slot hair), and nothing else in the save changed. It
  never wrote a piercing. What its records do hold is piercings: in those saves Lucia's look records (the base look
  3db5f65a and the other records that carry her hair) hold 66 piercing kits, 56 of them in no outfit she wears and not
  marked worn in her wardrobe (44 with no wardrobe row at all, so the game's wardrobe can't take them off). A changed
  look record is a look the game applies again, so a hair edit can bring such a piercing back into view, and one with
  no wardrobe row stays on. That is the likeliest cause; it isn't proven on a console.

WHERE THE STRAY PIERCINGS ARE (1.52.0, presidentsdaughter: "facial piercings and one stuck on her head", 6 Dec 2026)
  Her own game-written saves hold one: 'Right Helix & Tragus Set (Gold & Diamond)' 8875e24c in her base look 3db5f65a
  and in 2750d0b2, the two looks with her hair and her head, with no wardrobe row and not in the outfit she has on, so the
  game's wardrobe can't take it off. Across the 77 distinct saves on the development machine, each piercing of hers
  outside the saved outfits and the outfit she has on, and not marked worn, sits in such a look (38) or is an earring
  of one of the game's own story outfits (33, left alone). Nothing else holds one: not RPGData (her make-up), not the kit
  variation list, not the inventory. 1.51.0's repair already reaches those looks; 1.52.0 also reaches a look with her
  head kit (HEADS) that storyhair skips (two styles, an odd hair kit), taking out only the piercing and leaving its hair.
  Make-up she has on is not a piercing and stays: it is a group of face kits in her base look and RPGData's MakeupKit
  (the Remove button takes out only the shop's inventory rows); the salon changes it.

WHAT IT CHANGES ({'lucia': {'repair': true}}, through storyhair.apply, before any story hairstyle in the same edit)
  Only Lucia's own game records that hold a hair kit or her head kit (never a saved outfit, never Jason):
  * a piercing kit (an item-catalogue piercing, or a garment whose internal name is garment_s01_piercing...) that is not
    in the outfit she has on (her ActiveOutfitSlot record) and not marked worn in her wardrobe is taken out of the
    record ('removed');
  * a story hairstyle kit (storyhair.STYLES, which only Save Garage writes) at a StateName other than BASE, which 1.51.0's
    "keep the state" swap can leave, is put back to BASE ('base').
  Everything else stays byte for byte: the kit is cut out with its comma, a state's 8 digits replaced. The section is
  read back and must equal the old one with exactly those changes, or nothing is written (verify_failed). A save with
  nothing to fix is left as it is, so the same edit again changes nothing.

REFUSED (FeatureError, nothing written): hair_layout (her entry can't be found, storyhair's reasons), look_layout (a
  record to be changed holds a kit not written the game's way), items_layout (her wardrobe can't be read, so what she
  wears isn't known), verify_failed.
"""
import json
import re

import equip
import featurelib as fl
import garmentdata
import items
import money
import player as P
import storyhair as H

FEATURE = 'lookrepair'
PIERCING = re.compile(r'^garment_s01_piercing')
# Her head kit (player_story000_00_head_fr1_lat_000_m_eyes, GTA6 wardrobe research outfit-kits.json): every look of hers
# that holds it is her face and body, never an outfit. In the 77 distinct saves scanned on 6 Dec 2026 every look with
# hair holds it, and no outfit does.
HEADS = frozenset({0x9b098d4e})


def is_piercing(h):
    """An item-catalogue piercing, or a garment named garment_s01_piercing... (catalogue 'n', garmentdata.FOUND)."""
    e = items.ITEMS.get(h)
    if e and e['k'] == 'piercing':
        return True
    n = (e or {}).get('n') or (garmentdata.FOUND.get('%08x' % h) or [''])[0]
    return bool(PIERCING.match(n or ''))


def _entry(t, who):
    s, _ = fl.walk(t, fl.CODE, fl.key(H.LOOKS), H.K_OUTFITS)
    mine = []
    for a, _ in fl.elements(t, s):
        if t[a] != ord('{'):
            continue
        m = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
        if '$key' in m and t[slice(*m['$key'])] == b'"0x%08x"' % P.OUTFIT_KEY[who]:
            mine.append(m)
    if len(mine) != 1:
        raise H._layout('entry_missing' if not mine else 'entry_twice')
    return mine[0]


def _face_only(t, ra, slot):
    """1.52.0: a look storyhair skips (two styles, an odd hair kit) as (slot, None, None, None) when it is one of hers
    with a key and a list of kits, so a face look among them still loses a stray piercing (its hair is never touched
    here); None for a saved outfit or a look that can't be read that far."""
    if slot is None or slot in H.OUTFIT_SLOTS or t[ra] != ord('{'):
        return None
    rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
    if H.K_KITS not in rm or t[rm[H.K_KITS][0]] != ord('['):
        return None
    return slot, None, None, None


def plan(t, inv_txt, who='lucia'):
    """[(record slot, (start, end) of its kits list text, the new text, [(kit, state, 'removed' | 'base')])], records
    with nothing to fix left out."""
    m = _entry(t, who)
    if H.K_SAVED not in m or t[m[H.K_SAVED][0]] != ord('['):
        raise H._layout('records_layout')
    act = re.fullmatch(rb'\{"\$data":"0x([0-9a-f]{8})"\}', t[slice(*m[P.K_ACTIVE])]) if P.K_ACTIVE in m else None
    act = int(act.group(1), 16) if act else None
    try:
        worn = {i for i, _, f in equip._wardrobes(inv_txt).get(who, (None, []))[1] if f}
    except fl.FeatureError as e:
        raise fl.FeatureError('items_layout') from e
    recs, active = [], set()
    for ra, _ in fl.elements(t, m[H.K_SAVED][0]):
        try:
            r, hair_ok = H._record(t, ra), True
        except fl.FeatureError as e:
            r, hair_ok = _face_only(t, ra, getattr(e, 'slot', None)), False   # 1.52.0: a face look storyhair skips
        if r is None:
            continue
        rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
        kits = [(t[ka:kz], H.KIT.fullmatch(t[ka:kz])) for ka, kz in fl.elements(t, rm[H.K_KITS][0])]
        if r[0] == act:
            active |= {int(k.group(1), 16) for _, k in kits if k}
        names = {int(k.group(1), 16) for _, k in kits if k}
        if (hair_ok and (r[1] or r[2] or r[3])) or names & HEADS:     # a record with her hair, or her face (1.52.0)
            recs.append((r[0], rm[H.K_KITS], kits, hair_ok))
    out = []
    for slot, (va, vz), kits, hair_ok in recs:
        keep, changes = [], []
        for text, k in kits:
            h, st = (int(k.group(1), 16), int(k.group(2), 16)) if k else (None, None)
            if k and is_piercing(h) and h not in active and h not in worn:
                changes.append((h, st, 'removed'))
            elif k and hair_ok and h in H.STYLE_IDS and st != H.BASE:
                changes.append((h, st, 'base'))
                keep.append(text[:-len(b'%08x"}}' % 0)] + b'%08x"}}' % H.BASE)
            else:
                keep.append(text)
        if changes and not hair_ok and any(k is None for _, k in kits):
            continue                                       # a skipped look with a kit not in the game's form: as before
        if changes:
            if any(k is None for _, k in kits):            # a record to change holding a kit not in the game's form
                raise fl.FeatureError('look_layout', '%08x' % slot)
            out.append((slot, (va, vz), b'[' + b','.join(keep) + b']', changes))
    return out


def read(b):
    """{'problem': code | None, 'lucia': [{'record', 'kit', 'state', 'action'}]}: what apply would change."""
    s = fl.Save(b)
    try:
        inv = s.text(money.SEC_INV)
    except money.SaveError:
        return {'problem': 'items_layout', 'detail': None, 'lucia': []}       # no inventory section: what she wears isn't known
    try:
        found = plan(s.text(H.LOOKS), inv)
    except fl.FeatureError as e:
        return {'problem': str(e), 'detail': getattr(e, 'detail', None), 'lucia': []}
    return {'problem': None, 'detail': None, 'lucia': [{'record': '%08x' % sl, 'kit': '%08x' % h, 'state': '%08x' % st, 'action': a}
                                                       for sl, _, _, ch in found for h, st, a in ch]}


def _expected(t, found, who):
    """The section's document with the planned changes made on the parsed data (for the read-back)."""
    doc = json.loads(t)
    e = next(x for x in doc[fl.CODE][fl.key(H.LOOKS)][H.K_OUTFITS] if x.get('$key') == '0x%08x' % P.OUTFIT_KEY[who])
    by = {sl: ch for sl, _, _, ch in found}
    for r in e[H.K_SAVED]:
        for h, st, a in by.get(int(r['$key'], 16), []):
            k = next(k for k in r[H.K_KITS] if int(k[P.K_KIT]['$data'], 16) == h and int(k[P.K_KIT_STATE]['$data'], 16) == st)
            if a == 'removed':
                r[H.K_KITS].remove(k)
            else:
                k[P.K_KIT_STATE]['$data'] = '0x%08x' % H.BASE
    return doc


def apply(b, who='lucia'):
    """-> (bytes, log). See the module docstring."""
    s = fl.Save(b)
    t = s.text(H.LOOKS)
    try:
        inv = s.text(money.SEC_INV)
    except money.SaveError as e:
        raise fl.FeatureError('items_layout') from e
    found = plan(t, inv, who)
    if not found:
        return b, []
    t2 = t
    for sl, (x, y), new, _ in sorted(found, key=lambda f: -f[1][0]):
        t2 = t2[:x] + new + t2[y:]
    try:
        ok = json.loads(t2) == _expected(t, found, who)
    except ValueError:
        ok = False
    if not ok:
        raise fl.FeatureError('verify_failed')
    s.set_text(H.LOOKS, t2)
    out = s.build()
    s2, s0 = fl.Save(out), fl.Save(b)
    if len(s0.secs) != len(s2.secs) or any(x != y for i, (x, y) in enumerate(zip(s0.secs, s2.secs)) if i != s0.index(H.LOOKS)):
        raise fl.FeatureError('verify_failed')
    rem = [(sl, h) for sl, _, _, ch in found for h, _, a in ch if a == 'removed']
    base = [(sl, h) for sl, _, _, ch in found for h, _, a in ch if a == 'base']
    log = []
    if rem:
        log.append({'what': FEATURE, 'feature': FEATURE, 'character': who, 'label': 'Piercings taken out of her looks (%s)' % P.NAME[who],
                    'from': len(rem), 'to': 0, 'kits': sorted({'%08x' % h for _, h in rem}), 'records': sorted({'%08x' % sl for sl, _ in rem})})
    if base:
        log.append({'what': FEATURE, 'feature': FEATURE, 'character': who, 'label': 'Story hairstyle back to its base state (%s)' % P.NAME[who],
                    'from': len(base), 'to': 0, 'records': sorted({'%08x' % sl for sl, _ in base})})
    return out, log
