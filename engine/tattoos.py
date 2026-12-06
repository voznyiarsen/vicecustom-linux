# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Give Jason the Wreath tattoo, which the tattoo parlours no longer sell (Save Garage feature module, the Wardrobe and
gear section's "Tattoos the parlours no longer sell" card, experimental).

THE REQUEST (.pedro22, Discord, 3-4 Dec 2026): "Can you add wreath tattoo? They removed it from the game [stores] but who
had it before still keep it."

THE TATTOO IN THE GAME FILES (story000.rpf item database catalog_sp, shop catalogue catalog_shop_sp, English text)
  The Wreath design is three items, one per style, each a cosmetic at slotid_tattoo (1e13e02c) named "Wreath" (label
  82b672d2) with the style as its longer name:
    f2fb1fc8  Wreath (Colored)    seen in a player's game-written save, owned and worn by Jason
    444bc268  Wreath (Shaded)     not seen in any save
    331e200d  Wreath (Outline)    not seen in any save
  The item database gives a tattoo no character, but the shop catalogue keeps one tattoo pool per character: all three
  styles are in pool 5552f91c (one design group, 9d154d21), the pool every Jason tattoo seen in a save that is pooled at
  all comes from (11 of 27), while pool 3c360116 holds Lucia's (4 of 22, and none of Jason's). So the Wreath is Jason's.
  0x82B672D2, the hash players pass around for it, is that text label "Wreath" (in idb_cosmetic, the name of all three
  items), not an item: it is in no save, the one that owns the Wreath included, and offering it is refused (not_offered).
  None of the 13 parlours that use that pool lists it in its own stock (each lists 15), and none of the three ids is in
  either unlock list (6df5d2cf, 7f587594) of any save on the development machine, the one that owns it included; what
  took it out of the menu isn't in the files. "Vice Wreath" (daf5130d) is another design, still sold, and not this one.

WHAT A GAME-WRITTEN SAVE HOLDS FOR AN OWNED TATTOO (players' saves: saves/SARC0005 (1) and robinguy-fixed, the same
save, Jason's 13 tattoos with the Wreath among them; saves/SARC0000 (2), 16 for Jason and 17 for Lucia; a Discord save,
10 and 1; research_scratch/newsaves, 1 and 5). In all of them the tattoo rows carry the console's own GUIDs, spaced as
the game spaces its rows, and every owned tattoo is written twice:
  1. the inventory (d3f59a5e): one main-list (list 1) row under the character's `wardrobe` container, at slotid_tattoo,
     Quantities 1, EquippedFlags false (one row per character is true, the same one in every save of a character; it
     isn't the tattoo just bought, so it is left alone here), plus its Items entry; no unlock list entry;
  2. PlayerAppearance (9653b39d): the tattoo as a kit, {KitName: tattoo, StateName: BASE 44e21c90}, in each of the
     character's look records 13cbed55, 2750d0b2 and 3db5f65a (never in a714bf1a), in one run with the other tattoos.
     A tattoo is worn as soon as it is bought: no save shows an owned tattoo outside these records.
  A save Save Garage's "Add everything" had filled (saves/SARC0000 (3)) shows the opposite: 28 tattoo rows and no kit,
  which is the state that broke the tattoo parlour for players (items.py, removing shop cosmetics).

WHAT IT CHANGES ({'add': [{'owner': 'jason', 'item': 'f2fb1fc8'}]})
  Exactly those two marks: the inventory row (items.py's writer: GUIDs in the console's pattern, the row appended column
  by column, checked by items._verify), and the kit in each of the three look records that has kits (a record the game
  hasn't filled yet, empty early in the story, is left empty), after the last tattoo kit it holds or at its end. A
  tattoo Jason already has in both places is skipped, a missing half is added, so the same edit again changes nothing.
  Read back: the inventory is the old one plus the row, and the PlayerAppearance section parses to the old one plus
  exactly the planned kits.

REFUSED (FeatureError, nothing written)
  not_offered (not one of RETIRED, or for Lucia: no save shows her with it and her parlours never had it),
  tattoo_layout (with a detail: the character's inventory or wardrobe container can't be read as items.py reads it, an
  owned tattoo row isn't as the game writes them, the look entry or its records aren't as above, or the base look
  3db5f65a has no kits), item_limit, guid_overflow, bad_request, verify_failed.

RISK: experimental. Not tested on a PS5. The rows and kits are copied from the game's own; whether the game keeps a tattoo
its parlours no longer list after a save and load is what the test has to show (load the save, look at Jason, save in
the game, load again, and open a tattoo parlour to check it still works).
"""
import json

import featurelib as fl
import guns
import items
import money
import player as P

FEATURE = 'tattoos'
SLOT = 0x1e13e02c                                     # slotid_tattoo
BASE = P.KIT_BASE                                     # StateName BASE
LOOK_RECORDS = (0x13cbed55, 0x2750d0b2, 0x3db5f65a)   # the look records that carry tattoos
BASE_RECORD = 0x3db5f65a                              # the base look: every save past the prologue has kits here
LOOKS, K_OUTFITS, K_SAVED, K_KITS, K_KIT, K_STATE = P.LOOKS, P.K_OUTFITS, P.K_SAVED, P.K_KITS, P.K_KIT, P.K_KIT_STATE
# (id, name, style, character, seen in a game-written save)
RETIRED = (('f2fb1fc8', 'Wreath', 'Colored', 'jason', True),
           ('444bc268', 'Wreath', 'Shaded', 'jason', False),
           ('331e200d', 'Wreath', 'Outline', 'jason', False))
OFFER = {int(i, 16): {'id': i, 'name': n, 'style': st, 'who': w, 'seen': seen} for i, n, st, w, seen in RETIRED}
WHO = ('jason',)
NAME = P.NAME
_TATTOO_KINDS = ('tattoo',)


def _is_tattoo(h):
    """A tattoo id: one of RETIRED, a catalogue tattoo, or any item at slotid_tattoo the caller saw in an inventory."""
    e = items.ITEMS.get(h)
    return h in OFFER or (e is not None and e['k'] in _TATTOO_KINDS)


def _bad(detail):
    return fl.FeatureError('tattoo_layout', detail)


# ---------------------------------------------------------------- the inventory
def _inventory(invs, who):
    """(items._State, [owned tattoo rows]) of one character, or tattoo_layout."""
    try:
        st = items._State(invs[guns.NTH[who]], who)
    except (fl.FeatureError, IndexError, KeyError, TypeError) as e:
        raise _bad("%s's inventory can't be read the way the game writes it (%s)" % (NAME[who], e)) from e
    if st.wardrobe is None:
        raise _bad("%s's wardrobe container isn't in the inventory" % NAME[who])
    rows = [r for r in st.view['rows'] if r['slot'] == SLOT]
    inv = invs[guns.NTH[who]]
    qty = {}
    for L in guns.LISTS:
        cols = inv[L]
        for g, q in zip(items._column(cols[money.K_GUID]), items._column(cols[money.K_QTY])):
            qty[g] = q
    for r in rows:                                    # an owned tattoo as the game writes it, or nothing is touched
        if r['list'] != 1 or r['parent_guid'] != st.wardrobe or st.kids.get(r['guid']) or qty.get(r['guid']) != 1:
            raise _bad("an owned tattoo of %s's (0x%08X) isn't stored as the game stores one" % (NAME[who], r['item']))
    return st, rows


# ---------------------------------------------------------------- PlayerAppearance
def _looks(t, who):
    """{record: ((start, end) of its IncludedKits array, [(kit, state, (start, end))])} for the look records of `who`
    that exist, or tattoo_layout."""
    try:
        s, _ = fl.walk(t, fl.CODE, fl.key(LOOKS), K_OUTFITS)
        found = []
        for es, _ in fl.elements(t, s):
            m = P._spans(t, es)
            if '$key' in m and P._hash_of(t, m['$key']) == P.OUTFIT_KEY[who]:
                found.append(m)
        if len(found) != 1 or K_SAVED not in found[0]:
            raise _bad("%s's look entry isn't in PlayerAppearance exactly once" % NAME[who])
        out = {}
        for rs, _ in fl.elements(t, found[0][K_SAVED][0]):
            r = P._spans(t, rs)
            key = P._hash_of(t, r['$key']) if '$key' in r else None
            if key not in LOOK_RECORDS:
                continue
            if key in out or K_KITS not in r or t[r[K_KITS][0]] != ord('['):
                raise _bad("%s's look record %08x isn't laid out as the game writes it" % (NAME[who], key))
            kits = []
            for ks, ke in fl.elements(t, r[K_KITS][0]):
                km = P._spans(t, ks)
                if list(km) != [K_KIT, K_STATE]:
                    raise _bad("a kit in %s's look record %08x isn't laid out as the game writes one" % (NAME[who], key))
                kh, sh = P._hash_of(t, km[K_KIT]), P._hash_of(t, km[K_STATE])
                if kh is None or sh is None:
                    raise _bad("a kit in %s's look record %08x isn't laid out as the game writes one" % (NAME[who], key))
                kits.append((kh, sh, (ks, ke)))
            out[key] = (r[K_KITS], kits)
    except fl.FeatureError as e:
        if str(e) == 'tattoo_layout':
            raise
        raise _bad("PlayerAppearance isn't laid out as the game writes it") from e
    if not out.get(BASE_RECORD, (None, []))[1]:
        raise _bad("%s's base look (3db5f65a) has no kits yet, so the game hasn't written a look a tattoo can join" % NAME[who])
    return out


def _kit_token(h):
    return b'{"%s":{"$data":"0x%08x"},"%s":{"$data":"0x%08x"}}' % (K_KIT.encode(), h, K_STATE.encode(), BASE)


# ---------------------------------------------------------------- read
def read(b):
    """{'feature', 'offer': [{id, name, style, who, seen, owned, worn}], 'problem': None or a refusal code, 'detail',
    'risk'}. Read only."""
    offer = [dict(o, owned=False, worn=False) for o in OFFER.values()]
    out = {'feature': FEATURE, 'offer': offer, 'problem': None, 'detail': None, 'risk': 'experimental'}
    try:
        s = fl.Save(b)
        _, invs = guns._inventories(s.text(money.SEC_INV))
        lt = s.text(LOOKS)
        for who in WHO:
            _, rows = _inventory(invs, who)
            recs = _looks(lt, who)
            have = {r['item'] for r in rows}
            for o in offer:
                if o['who'] == who:
                    h = int(o['id'], 16)
                    o['owned'] = h in have
                    o['worn'] = all(any(k == h for k, _, _ in kits) for _, kits in recs.values() if kits)
    except fl.FeatureError as e:
        out['problem'], out['detail'] = str(e), getattr(e, 'detail', None)
    except (money.SaveError, ValueError, KeyError, TypeError, IndexError) as e:
        out['problem'], out['detail'] = 'tattoo_layout', repr(e)[:200]
    return out


# ---------------------------------------------------------------- apply
def _choice(choice):
    """[(who, item)] from {'add': [{'owner', 'item'}]}, each once."""
    if not isinstance(choice, dict) or set(choice) - {'add'} or not isinstance(choice.get('add', []), list):
        raise fl.FeatureError('bad_request')
    out = []
    for e in choice.get('add') or []:
        if not isinstance(e, dict) or set(e) != {'owner', 'item'} or e['owner'] not in NAME:
            raise fl.FeatureError('bad_request')
        h = items._hex(e['item'])
        o = OFFER.get(h)
        if o is None or o['who'] != e['owner']:
            raise fl.FeatureError('not_offered', "0x%08X isn't a tattoo Save Garage offers for %s" % (h, NAME[e['owner']]))
        if (e['owner'], h) not in out:
            out.append((e['owner'], h))
    return out


def apply(b, choice):
    """choice: {'add': [{'owner': 'jason', 'item': '<8 hex>'}]} -> (new bytes, log)."""
    want = _choice(choice)
    if not want:
        return b, []
    s = fl.Save(b)
    it, lt = s.text(money.SEC_INV), s.text(LOOKS)
    top, invs = guns._inventories(it)
    plans, kits_add, log = {}, {}, []
    for who in sorted({w for w, _ in want}, key=lambda w: guns.NTH[w]):
        st, rows = _inventory(invs, who)
        recs = _looks(lt, who)
        have = {r['item'] for r in rows}
        p = items._Plan(who, st)
        for w, h in want:
            if w != who:
                continue
            row = h not in have
            if row:
                p.add(1, h, SLOT, ('old', st.wardrobe))
            add_to = [k for k, (_, kits) in recs.items() if kits and not any(x == h for x, _, _ in kits)]
            for k in add_to:
                kits_add.setdefault((who, k), []).append(h)
            if row or add_to:
                o = OFFER[h]
                log.append({'what': 'items', 'step': FEATURE, 'label': 'Tattoo added (%s): %s (%s)' % (NAME[who], o['name'], o['style']),
                            'from': '', 'to': 1, 'character': who, 'item': o['id'], 'row': row,
                            'looks': ['%08x' % k for k in add_to], 'experimental': True})
        if p.rows:
            plans[who] = p
    if not log:
        return b, []
    # 1. the inventory rows, as items.apply writes them
    it2 = it
    if plans:
        high, used, low = items._console(invs)

        def next_guid():
            nonlocal low
            while True:
                low += 1
                if low > fl.M32:
                    raise fl.FeatureError('guid_overflow')
                u = (high << 32) | low
                if u not in used:
                    used.add(u)
                    return items._signed(u)
        laid = {}
        for who in sorted(plans, key=lambda w: guns.NTH[w]):
            nth = guns.NTH[who]
            if len(items._column(invs[nth][money.K_ITEMS])) + len(plans[who].rows) > items.ITEM_MAX:
                raise fl.FeatureError('item_limit')
            laid[who] = items._layout(plans[who], invs[nth], next_guid)
        for who in sorted(plans, key=lambda w: -guns.NTH[w]):
            values, new_parents, new_items, _ = laid[who]
            it2 = items._edit(it2, guns.NTH[who], invs[guns.NTH[who]], values, new_parents, new_items, [])
        top2, invs2 = guns._inventories(it2)
        if len(invs2) != len(invs) or {k: v for k, v in top2.items() if k != guns.K_INVS} != {k: v for k, v in top.items() if k != guns.K_INVS}:
            raise fl.FeatureError('verify_failed')
        for i, (a, z) in enumerate(zip(invs, invs2)):
            who = next((w for w, n in guns.NTH.items() if n == i), None)
            if who not in plans:
                if a != z:
                    raise fl.FeatureError('verify_failed')
                continue
            values, new_parents, new_items, _ = laid[who]
            items._verify(a, z, who, values, new_parents, new_items, [], plans[who])
    # 2. the kits, from the end of the section back so every span found stays put
    lt2 = lt
    inserts = []
    for (who, k), hs in kits_add.items():
        (ks, ke), kits = _looks(lt, who)[k]
        tat = [span for kh, _, span in kits if _is_tattoo(kh) or kh in {r['item'] for r in _inventory(invs, who)[1]}]
        at = tat[-1][1] if tat else (kits[-1][2][1] if kits else ks + 1)
        inserts.append((at, b''.join(b',' + _kit_token(h) for h in hs)))
    for at, tok in sorted(inserts, reverse=True):
        lt2 = lt2[:at] + tok + lt2[at:]
    _verify_looks(lt, lt2, kits_add)
    if it2 != it:
        s.set_text(money.SEC_INV, it2)
    s.set_text(LOOKS, lt2)
    out = s.build()
    after = read(out)                                    # read back: each one owned and in every filled look record
    if after['problem']:
        raise fl.FeatureError('verify_failed')
    for who, h in want:
        o = next(x for x in after['offer'] if x['id'] == '%08x' % h)
        if not (o['owned'] and o['worn']):
            raise fl.FeatureError('verify_failed')
    log[0]['bytes'] = len(out) - len(b)
    return out, log


def _verify_looks(lt, lt2, kits_add):
    """The new PlayerAppearance section is the old one plus exactly the planned kits, each in its planned record."""
    try:
        old, new = json.loads(lt), json.loads(lt2)
    except ValueError:
        raise fl.FeatureError('verify_failed')
    keys = {who: '0x%08x' % P.OUTFIT_KEY[who] for who in NAME}
    exp = json.loads(lt)                                 # a copy of the old section to add the planned kits to
    for (who, k), hs in kits_add.items():
        e = next(x for x in exp[fl.CODE][fl.key(LOOKS)][K_OUTFITS] if (x['$key']['$data'] if isinstance(x['$key'], dict) else x['$key']) == keys[who])
        r = next(x for x in e[K_SAVED] if int(x['$key']['$data'] if isinstance(x['$key'], dict) else x['$key'], 16) == k)
        for h in hs:
            r[K_KITS].append({K_KIT: {'$data': '0x%08x' % h}, K_STATE: {'$data': '0x%08x' % BASE}})
    # the order inside a record may differ (a kit goes after the record's tattoos), so compare each record's kits as a
    # multiset, and everything else exactly
    def norm(doc):
        d = json.loads(json.dumps(doc))
        for e in d[fl.CODE][fl.key(LOOKS)][K_OUTFITS]:
            for r in e.get(K_SAVED, []):
                if isinstance(r.get(K_KITS), list):
                    r[K_KITS] = sorted(json.dumps(x, sort_keys=True) for x in r[K_KITS])
        return d
    if norm(exp) != norm(new):
        raise fl.FeatureError('verify_failed')
    # and nothing moved: the old kits keep their order in every record
    for e_old, e_new in zip(old[fl.CODE][fl.key(LOOKS)][K_OUTFITS], new[fl.CODE][fl.key(LOOKS)][K_OUTFITS]):
        for r_old, r_new in zip(e_old.get(K_SAVED, []), e_new.get(K_SAVED, [])):
            ko, kn = r_old.get(K_KITS), r_new.get(K_KITS)
            if isinstance(ko, list) and [x for x in kn if x in ko] != ko:
                raise fl.FeatureError('verify_failed')
