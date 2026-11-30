# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Copy the saved outfits of two finished third-party saves into Lucia's and Jason's empty outfit slots (Save Garage
feature module, the Wardrobe and gear section's Saved outfits part, behind its Experimental switch).

WHERE THEY ARE (PlayerAppearance section 9653b39d)
  CodeSaveBlock / $0x9653b39d / PlayerSavedOutfits $0x32fe6867: two entries, Jason ($key 0x072b3ff4) then Lucia
  (0xd058819f), each with the same 11 keys in every save. An entry's SavedOutfits $0x05d6ce7c holds 31 records, one per
  slot, with the same 31 slot keys in the same order in every save (outfitdata.SLOTS). A record, as compact JSON:
    {"$key":"0x<slot>","$0xfb5bb20d":[<kit>,...],"$0x890aca98":[],"$0xce95106e":{"$data":"0x<label>"},"$0xd690d968":0}
    <kit> = {"$0x65121749":{"$data":"0x<garment>"},"$0x3eaddcd7":{"$data":"0x<state>"}}
  IncludedKits: each garment's KitName (its item hash, as the inventory's ItemIds) and StateName (how it is worn, BASE
  for most); KitPedDefinitions, empty in every save; WardrobeName, the hash of one of the game's text labels (an outfit
  a player saves in the game is named "Outfit"), or 0; and a flag (0, or 1 on one outfit) whose meaning is unknown.
  11 of the 31 slots hold saved outfits (outfitdata.OUTFIT_SLOTS): in every save each holds either the empty record
  (no kits, WardrobeName 0, flag 0) or a named outfit. The other 20 are the game's own (the outfit being worn, story
  outfits, sets of dozens of garments) and are never named; they are never touched.

THE OUTFITS (outfitdata.OUTFITS)
  The mega save's 11 named outfits a character (thanks to slaysohard on Discord for the save); 9 a character are the same
  record in the same slot in the "100%" save. Most of their garments are costume pieces that no save holds as an item,
  the two source saves included: their outfits reference them and nobody owns them. Plus three editor-made outfits from a
  community save (src 'modded', 2 for Jason and 1 for Lucia): no readable name (the page shows them as "Outfit N"), and
  every garment a real item-catalogue garment or piercing. Jason and Lucia already use all 11 outfit slots, so a 'modded'
  outfit shares a slot with a bundled one; _dedupe writes at most one outfit a slot (the bundled one, listed first, wins).

WHAT IT CHANGES
  1. The chosen outfits' garments that are item catalogue clothing for that character and that it lacks go into its
     wardrobe first, through items.apply (the Wardrobe and gear section's own add path, within money.ITEM_MAX). A garment
     that isn't a catalogue item can't be owned: the outfit holds it as the source save does.
  2. Each chosen outfit is written into the slot it has in the source save, and only when that slot holds the empty record
     exactly: the record's text is replaced by the source record's (the same slot key), nothing re-serialised, the rest
     of the section byte for byte as it was. A slot holding anything else (the player's own outfit, this outfit copied
     before) is left as it is and the outfit skipped, so the same edit again changes nothing. ActiveOutfitSlot, what the
     characters wear and the other 20 slots are never touched.

CHECKED BEFORE AND AFTER (refused with FeatureError, nothing written)
  outfits_layout (PlayerSavedOutfits isn't laid out exactly as above: not the two entries in that order with their 11
  keys, not the 31 slots in order, a record of any other shape, a game slot named or an outfit slot holding unnamed
  garments, an empty record with a flag), not_offered, bad_request, items.apply's refusals for the garments
  (item_limit, items_layout, inventory_damaged, guid_overflow), verify_failed (the section read back isn't the old one
  with exactly the chosen records replaced, or step 1 changed it).

RISK: experimental (behind its own switch). Tested on a PS5 after title update 930.087.001 (30 Nov 2026, the owner's
SARC0006): the outfits copied for Lucia and for Jason were listed in the game and could be worn.
"""
import json
import re

import featurelib as fl
import guns
import items
import money
import outfitdata as D

FEATURE = 'outfits'
SEC = 0x9653b39d
K_PLAYERS = '$0x32fe6867'                                       # PlayerSavedOutfits
K_OUTFITS = '$0x05d6ce7c'                                       # SavedOutfits
ENTRY_KEYS = ('$key', K_OUTFITS, '$0x6a7e136d', '$0x8272bc03', '$0x5e8a4ee1', '$0x65be54f8', '$0x80f2b967', '$0xcabbe057',
              '$0x86a96822', '$0xfb82c1d0', '$0x3d5b2169')     # $key, SavedOutfits, ActiveOutfitSlot, ... in every save
ENTRIES = (('jason', 0x072b3ff4), ('lucia', 0xd058819f))       # the entries' order: player_jason, player_lucia
NAME = guns.NAME
NTH = guns.NTH
ITEM_LIMIT, ITEM_MAX = money.ITEM_LIMIT, money.ITEM_MAX
SLOTS = tuple(int(x, 16) for x in D.SLOTS)
OUTFIT_SLOTS = frozenset(int(x, 16) for x in D.OUTFIT_SLOTS)
BY_ID = {o['id']: o for o in D.OUTFITS}
ORDER = {who: [o['id'] for o in D.OUTFITS if o['who'] == who] for who, _ in ENTRIES}
GEAR = ('weapon', 'weapon_kit') + items.PART_KINDS
_KIT = rb'\{"\$0x65121749":\{"\$data":"0x[0-9a-f]{8}"\},"\$0x3eaddcd7":\{"\$data":"0x[0-9a-f]{8}"\}\}'
RECORD = re.compile(rb'\{"\$key":"0x([0-9a-f]{8})","\$0xfb5bb20d":\[((?:' + _KIT + rb'(?:,' + _KIT + rb')*)?)\],'
                    rb'"\$0x890aca98":\[\],"\$0xce95106e":\{"\$data":"0x([0-9a-f]{8})"\},"\$0xd690d968":([01])\}')


def record_text(slot, kits, label, flag):
    """A SavedOutfits record as the game writes it: kits [(garment, state)], all hashes as ints."""
    k = b','.join(b'{"$0x65121749":{"$data":"0x%08x"},"$0x3eaddcd7":{"$data":"0x%08x"}}' % (g, s) for g, s in kits)
    return (b'{"$key":"0x%08x","$0xfb5bb20d":[' % slot + k
            + b'],"$0x890aca98":[],"$0xce95106e":{"$data":"0x%08x"},"$0xd690d968":%d}' % (label, flag))


def empty_text(slot):
    return record_text(slot, (), 0, 0)


def outfit_text(o):
    """The source record of an outfit (outfitdata.OUTFITS entry)."""
    return record_text(int(o['slot'], 16), [(int(g, 16), int(s, 16)) for g, s in o['kits']], int(o['label'], 16), o['flag'])


def _catalog(g, who):
    """The garment's catalogue entry when it is clothing the Wardrobe adds to this character, else None."""
    e = items.ITEMS.get(int(g, 16))
    return e if e and items.WHO_CODE[who] in e['c'] and e['k'] not in GEAR else None


# ---------------------------------------------------------------- the layout
def _layout(t):
    """{who: {slot: (start, end) of its record}} in the section text t, after every check of the docstring
    (outfits_layout otherwise)."""
    try:
        s, _ = fl.walk(t, fl.CODE, fl.key(SEC), K_PLAYERS)
        entries = fl.elements(t, s)
        if len(entries) != len(ENTRIES):
            raise fl.FeatureError('outfits_layout')
        out = {}
        for (who, h), (a, _) in zip(ENTRIES, entries):
            mem = fl.members(t, a)
            if tuple(k for k, _, _ in mem) != ENTRY_KEYS or t[mem[0][1]:mem[0][2]] != b'"0x%08x"' % h:
                raise fl.FeatureError('outfits_layout')
            recs = fl.elements(t, mem[1][1])
            if len(recs) != len(SLOTS):
                raise fl.FeatureError('outfits_layout')
            spans = {}
            for slot, (ra, rz) in zip(SLOTS, recs):
                m = RECORD.fullmatch(t[ra:rz])
                if not m or int(m.group(1), 16) != slot:
                    raise fl.FeatureError('outfits_layout')
                kits, named = bool(m.group(2)), m.group(3) != b'00000000'
                if (slot in OUTFIT_SLOTS and kits != named) or (slot not in OUTFIT_SLOTS and named) or (not kits and m.group(4) != b'0'):
                    raise fl.FeatureError('outfits_layout')
                spans[slot] = (ra, rz)
            out[who] = spans
        return out
    except (fl.FeatureError, ValueError, IndexError, KeyError, TypeError) as e:
        raise fl.FeatureError('outfits_layout') from e


def _state(t, spans, o):
    """'add' (its slot holds the empty record), 'has' (the slot holds this very outfit) or 'slot_in_use'."""
    slot = int(o['slot'], 16)
    rec = t[spans[slot][0]:spans[slot][1]]
    return 'add' if rec == empty_text(slot) else 'has' if rec == outfit_text(o) else 'slot_in_use'


# ---------------------------------------------------------------- read
def read(b):
    """The outfits each character can be given, for the page (GET /api/items' 'outfits'): per outfit its name (the game's
    text for its label; None without one: the page calls it "Outfit" and its number), its number among the character's
    outfits, where it comes from ('both' saves or the 'mega' save only), what an edit would do ('state': 'add',
    'has' or 'slot_in_use') and its garments, each with 'catalog' (clothing the Wardrobe can add to this character),
    'owned' (in its inventory; None when the inventory can't be read) and the name a hash search found ('n', for
    garments the catalogue doesn't name). Per character also the outfit slots free and in use, the inventory's Items
    and those left under ITEM_MAX; 'problem' when PlayerSavedOutfits can't be changed (outfits_layout), 'itemsProblem'
    when the inventory can't (then no garment can be added)."""
    s = fl.Save(b)
    try:
        t = s.text(SEC)
        spans = _layout(t)
        problem = None
    except (fl.FeatureError, money.SaveError):
        t, spans, problem = None, None, 'outfits_layout'
    try:
        _, invs = guns._inventories(s.text(money.SEC_INV))
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, TypeError, IndexError):
        invs = None
    chars = []
    for who, name, nth in guns.CHARACTERS:
        c = {'key': who, 'name': name, 'problem': problem, 'itemsProblem': None, 'items': None, 'itemsFree': None,
             'free': None, 'inUse': None, 'outfits': []}
        have = None
        try:
            if invs is None:
                raise fl.FeatureError('items_layout')
            st = items._State(invs[nth], who)
            have = st.have
            c['items'] = len(st.view['items'])
            c['itemsFree'] = max(0, ITEM_MAX - c['items'])
        except fl.FeatureError as e:
            c['itemsProblem'] = str(e)
        if spans:
            empty = [slot for slot in sorted(OUTFIT_SLOTS) if t[spans[who][slot][0]:spans[who][slot][1]] == empty_text(slot)]
            c['free'], c['inUse'] = len(empty), len(OUTFIT_SLOTS) - len(empty)
        for n, oid in enumerate(ORDER[who], 1):
            o = BY_ID[oid]
            garments = []
            for g, st_ in o['kits']:
                cat = _catalog(g, who) is not None
                garments.append({'id': g, 'state': st_, 'catalog': cat, 'owned': None if have is None else int(g, 16) in have,
                                 'n': D.NAMES.get(g)})
            c['outfits'].append({'id': oid, 'name': o['name'], 'number': n, 'label': o['label'], 'slot': o['slot'], 'src': o['src'],
                                 'state': _state(t, spans[who], o) if spans else None, 'garments': garments})
        chars.append(c)
    return {'feature': FEATURE, 'characters': chars, 'types': D.TYPES, 'slots': len(OUTFIT_SLOTS), 'itemLimit': ITEM_LIMIT,
            'itemMax': ITEM_MAX, 'risk': 'experimental'}


# ---------------------------------------------------------------- apply
def _choice(choice):
    """[(who, outfit id)] in outfitdata's order, from {'lucia': [ids] | 'all', 'jason': [ids] | 'all'}."""
    if not isinstance(choice, dict) or set(choice) - set(ORDER):
        raise fl.FeatureError('bad_request')
    out = []
    for who, _ in sorted(ENTRIES, key=lambda x: NTH[x[0]]):       # Lucia, then Jason
        want = choice.get(who)
        if want is None:
            continue
        if want == 'all':
            out += [(who, i) for i in ORDER[who]]
            continue
        if not isinstance(want, list) or not all(isinstance(x, str) for x in want):
            raise fl.FeatureError('bad_request')
        if any(BY_ID.get(x, {}).get('who') != who for x in want):
            raise fl.FeatureError('not_offered')
        out += [(who, i) for i in ORDER[who] if i in set(want)]
    return out


def _dedupe(entries):
    """At most one outfit a (who, slot): keep the first in outfitdata order. Jason and Lucia use all 11 outfit slots, so
    a 'modded' outfit shares a slot with a bundled one; this stops both being written into the one slot (the bundled
    outfit, listed first, wins) and keeps 'add all' safe."""
    seen, out = set(), []
    for who, i in entries:
        key = (who, BY_ID[i]['slot'])
        if key not in seen:
            seen.add(key)
            out.append((who, i))
    return out


def classify(b, choice):
    """What applying `choice` to save `b` would do with each outfit: 'add', 'has' or 'slot_in_use', nothing written
    (copyedits.py keeps the outfits another save can take). outfits_layout for a save that can't take any."""
    entries = _dedupe(_choice(choice))
    if not entries:
        return entries, []
    t = fl.Save(b).text(SEC)
    spans = _layout(t)
    return entries, [_state(t, spans[who], BY_ID[i]) for who, i in entries]


def _verify(t, t2, plan):
    """The section read back: laid out as before, and the old one with exactly the planned records replaced."""
    spans = _layout(t2)
    old, new = json.loads(t), json.loads(t2)
    entries = old[fl.CODE][fl.key(SEC)][K_PLAYERS]
    for who, h in ENTRIES:
        e = next(x for x in entries if x['$key'] == '0x%08x' % h)
        for o in plan.get(who, []):
            k = SLOTS.index(int(o['slot'], 16))
            e[K_OUTFITS][k] = json.loads(outfit_text(o))
            if t2[spans[who][SLOTS[k]][0]:spans[who][SLOTS[k]][1]] != outfit_text(o):
                raise fl.FeatureError('verify_failed')
    if new != old:
        raise fl.FeatureError('verify_failed')


def apply(b, choice):
    """choice: {'lucia': [outfit ids] | 'all', 'jason': [...] | 'all'} -> (new bytes, log). Each chosen outfit whose slot
    is empty is written there, after its catalogue garments the character lacks are added; the rest is left as it is."""
    entries = _dedupe(_choice(choice))
    if not entries:
        return b, []
    t0 = fl.Save(b).text(SEC)
    spans0 = _layout(t0)
    plan = {}
    for who, i in entries:
        if _state(t0, spans0[who], BY_ID[i]) == 'add':
            plan.setdefault(who, []).append(BY_ID[i])
    if not plan:
        return b, []
    # 1. the garments the Wardrobe can add, through its own add path; refused there, nothing is written
    need, lacking = {}, {}
    for who, os_ in plan.items():
        gs = []
        for o in os_:
            gs += [g for g, _ in o['kits'] if _catalog(g, who) and g not in gs]
        if gs:
            need[who] = gs
    log, b1 = [], b
    if need:
        _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
        for who, gs in need.items():
            st = items._State(invs[NTH[who]], who)                # inventory_damaged or items_layout: refused
            miss = [g for g in gs if int(g, 16) not in st.have]
            if miss:
                lacking[who] = miss
        if lacking:
            b1, ilog = items.apply(b, {'add': [{'owner': who, 'item': g} for who in sorted(lacking, key=lambda w: NTH[w])
                                               for g in lacking[who]]})
            for x in ilog:
                if x.get('what') == 'items':
                    x['label'] = 'Items added for saved outfits (%s)' % NAME[x['character']]
            log += ilog
    # 2. the records, replaced in the section's text from the last to the first, so every span found stays put
    s = fl.Save(b1)
    t = s.text(SEC)
    if t != t0:
        raise fl.FeatureError('verify_failed')
    spans = _layout(t)
    t2 = t
    for a, z, new in sorted(((spans[who][int(o['slot'], 16)] + (outfit_text(o),)) for who, os_ in plan.items() for o in os_),
                            key=lambda x: -x[0]):
        t2 = t2[:a] + new + t2[z:]
    _verify(t, t2, plan)
    s.set_text(SEC, t2)
    out = s.build()
    first = True
    for who in sorted(plan, key=lambda w: NTH[w]):
        os_ = plan[who]
        notitems = sum(1 for o in os_ for g, _ in o['kits'] if not _catalog(g, who))
        log.append({'what': 'outfits', 'label': 'Saved outfits added (%s)' % NAME[who], 'from': '', 'to': len(os_),
                    'character': who, 'outfits': [o['id'] for o in os_], 'names': [o['name'] for o in os_],
                    'slots': [o['slot'] for o in os_], 'garments': sum(len(o['kits']) for o in os_),
                    'itemsAdded': len(lacking.get(who, [])), 'notItems': notitems,
                    **({'bytes': len(t2) - len(t)} if first else {})})
        first = False
    return out, log
