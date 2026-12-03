# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Make weapon variants a character owns equippable: their state in the save's unlock lists (Save Garage feature module,
used by items.apply, guns.apply and the Wardrobe and gear section's "Make added weapon variants equippable").

THE BUG (1.44.0 and earlier)
  A weapon variant (an edition, character or reward kit such as "Donnie's H&L .38") added by Save Garage got its
  inventory row under the gun, so the game listed it under Progress > Weapons > Variants, but the weapon locker
  wouldn't equip it. Necrul (on Discord, 3 Dec 2026) compared his saves: the rows were right, but in the unlock list
  (CodeSaveBlocks section 6df5d2cf, UnlockItemPackedDataArray) the state of the two variants he had added was still 0.
  He changed both from 0 to 15, the state his own variants had, and both became equippable on his PS5. That 0 -> 15
  is what this module writes. PS5-confirmed by Necrul for those two variants (d6587a06 "Donnie's H&L .38" and
  520e3438 "DWNPLY's K17"), for Lucia and Jason.

THE UNLOCK LISTS (what the owner's game-written saves prove; dev_scratch/variant_unlock_states.py, 22 different saves
from dev_scratch/testdata, backups/*/decrypted-original, research_scratch/leonida and research_scratch/timestamps)
  * Four CodeSaveBlocks sections, each an UnlockItemHashArray (int_array of ids, $0xc17a88eb), an
    UnlockItemPackedDataArray (char_array, one state per id, $0xd681b464) and a BlockIndex ($0x56585b94): 6df5d2cf
    (BlockIndex 0, 1,611 to 1,666 ids), 7f587594 (BlockIndex 1, 1,444 to 1,481), 038b7dfc and 84ca8078 (2 and 3,
    always empty).
  * They are split by id, not by character: no id is in both lists in any save, each id appears once, and the items
    Lucia owns and the items Jason owns are in both lists. So there is one state per id for the whole save (the
    research note saying 6df5d2cf is Lucia's and 7f587594 Jason's is wrong). Which list an id goes in can't be worked
    out from the id (bit 15 of it agrees for 97% of ids only), and the game puts new ids in the middle of a list, not
    at the end.
  * A weapon variant (a weapon kit that isn't a gun's base kit) the characters own has state 15, every time: 16
    variants, 250 times in the 22 saves, none at another state and none missing from the lists. A variant nobody owns
    is at 0 (1,960 times), 1 (12 times: the two bonus editions, before they were collected) or 14 (17 times: one
    unnamed kit, fa12e791), never 15. So the state follows ownership exactly: Donnie's H&L .38 is 0 in the 4 saves
    without it and 15 in the 18 that have it.
  * Other kinds don't follow ownership, so they are left alone: base kits are 14 whether owned or not (262 owned at
    14, 79 at 15, one owned at 0), guns are 14 in the shops' lists whether owned or not and 15 or 6 for some the story
    gives (an owned speargun at 0), the few weapon parts in the lists are at 0 even when owned (36 times; most parts
    aren't listed), camos are 0, 14 or 15 without anyone owning them (one owned camo at 14, another owned and in
    neither list), and metal finishes are in neither list at all.
  * The states are bit flags (0, 1, 2, 5, 6, 9, 11, 13, 14, 15, 18, 30 are seen; a cheat is unlocked by bit 2,
    challenges.py), so an owned variant gets state | 15: 0 and 1 become 15, and any higher bit stays as it is.
  Third-party edited saves (weak evidence only) hold exactly this bug: 132 owned variants at 0 next to 202 at 15.

WHAT IT CHANGES
  apply(b): for every weapon variant either character owns (VARIANT_KITS: a row of the kit anywhere in Lucia's or
  Jason's inventory) whose state isn't 15 yet, the state becomes state | 15. Only those state tokens are rewritten in
  the lists' text; nothing is added, moved or lowered. A variant in neither list is left alone (the game decides
  where an id goes and its owned variants are always listed), and named in the log as unlisted.
  Checked after: every changed section parses to the original with exactly those states changed, every other section
  is byte for byte the same (challenges._verify), and reading the save again finds nothing left to raise; applying
  it again changes nothing. items.apply and guns.apply call it after their own edit, so a variant they add (and any
  added earlier) is equippable straight away; the Wardrobe and gear section offers it on its own for saves edited
  by an older version (savedit edit 'fixVariants').

REFUSED (FeatureError): unlock_layout (a section naming either key doesn't hold both once at the top of its payload,
as an int_array and a char_array of the same length; an id twice; a state that isn't 0-255), verify_failed.
A save with no unlock lists, or no inventory Save Garage can read, has nothing to raise.

RISK: PS5-confirmed by Necrul for the 0 -> 15 of two variants; the state the game itself gives every owned variant.
"""
import json
from collections import defaultdict

import challenges
import featurelib as fl
import guns
import itemcatalog
import money

FEATURE = 'variant_unlock'
OWNED = 15                                                      # the state of every variant the characters own
K_IDS, K_STATES = challenges.K_UNLOCK_IDS, challenges.K_UNLOCK_STATES     # c17a88eb, d681b464
_KEYS = challenges._UNLOCK_KEYS
LABEL = 'Weapon variants made equippable'
# weapon kits that aren't a gun's base kit: editions, bonus, character, reward and shop kits (the catalogue's
# weapon_kit items without 'b'); this covers every kit gunvariants.VARIANTS, NAMED_VARIANTS and the gun recipes add
VARIANT_KITS = frozenset(int(e['id'], 16) for e in itemcatalog.ITEMS if e['k'] == 'weapon_kit' and not e.get('b'))


def _lists(s):
    """Every unlock list of save s: ({id: (section index, position, state)}, {section index: (span of the states'
    "$data" inside or None, [state tokens])}). Raises FeatureError('unlock_layout')."""
    found, lists = {}, {}
    try:
        for n, (e, t) in enumerate(zip(s.ents, s.secs)):
            if not any(k in t for k in _KEYS):
                continue
            if any(t.count(k) != 1 for k in _KEYS):
                raise fl.FeatureError('unlock_layout')
            mem = {k: a for k, a, _ in fl.members(t, fl.walk(t, fl.CODE, fl.key(e[0]))[0])}
            _, ids = challenges._typed(t, mem[K_IDS], 'int_array')
            span, states = challenges._typed(t, mem[K_STATES], 'char_array')
            if len(ids) != len(states):
                raise fl.FeatureError('unlock_layout')
            for i, tok in enumerate(ids):
                if not challenges._INT.fullmatch(tok) or not -0x80000000 <= int(tok) <= fl.M32:
                    raise fl.FeatureError('unlock_layout')
                u = int(tok) & fl.M32
                if u in found or not challenges._BYTE.fullmatch(states[i]) or int(states[i]) > 255:
                    raise fl.FeatureError('unlock_layout')
                found[u] = (n, i, int(states[i]))
            lists[n] = (span, states)
    except (fl.FeatureError, KeyError, ValueError, IndexError, TypeError):
        raise fl.FeatureError('unlock_layout')
    return found, lists


def owned(s):
    """{variant kit id: (characters who own it)}: a row of it anywhere in a character's inventory. A character whose
    inventory Save Garage can't read counts for nothing."""
    out = defaultdict(list)
    try:
        _, invs = guns._inventories(s.text(money.SEC_INV))
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, TypeError, IndexError):
        return {}
    for who, _, nth in guns.CHARACTERS:
        try:
            rows = guns._view(invs[nth], who)['rows']
        except (fl.FeatureError, IndexError, KeyError, TypeError):
            continue
        for k in sorted({r['item'] for r in rows} & VARIANT_KITS):
            out[k].append(who)
    return {k: tuple(v) for k, v in out.items()}


def _plan(s):
    """(owned variants, {id: (section index, position, old, new)} to raise, [unlisted ids], lists)."""
    have = owned(s)
    if not have:
        return have, {}, [], {}
    found, lists = _lists(s)
    todo, unlisted = {}, []
    for k in sorted(have):
        if k not in found:
            unlisted.append(k)
            continue
        n, pos, old = found[k]
        if old | OWNED != old:
            todo[k] = (n, pos, old, old | OWNED)
    return have, todo, unlisted, lists


def status(b):
    """What the Wardrobe and gear section shows: {'count': owned variants not yet equippable, 'ids': [hex], 'owned':
    owned variants, 'unlisted': owned variants in neither list, 'problem': None or a refusal code}. Read only."""
    try:
        s = fl.Save(b)
        have, todo, unlisted, _ = _plan(s)
    except fl.FeatureError as e:
        return {'count': 0, 'ids': [], 'owned': 0, 'unlisted': 0, 'problem': str(e)}
    except (money.SaveError, ValueError, KeyError, TypeError, IndexError):
        return {'count': 0, 'ids': [], 'owned': 0, 'unlisted': 0, 'problem': 'unlock_layout'}
    return {'count': len(todo), 'ids': [fl.hexid(k) for k in todo], 'owned': len(have), 'unlisted': len(unlisted),
            'problem': None}


def apply(b, choice=True):
    """choice: true (or {'variants': 'owned'}) -> (new bytes, log). Every weapon variant a character owns gets
    state | 15 in the unlock lists; nothing else changes, and applying it again changes nothing."""
    if choice is not True and choice != {'variants': 'owned'}:
        raise fl.FeatureError('bad_request')
    s = fl.Save(b)
    have, todo, unlisted, lists = _plan(s)
    if not todo:
        return b, []
    per = defaultdict(list)
    for k, (n, pos, old, new) in todo.items():
        per[n].append((pos, old, new))
    expect = {}                                     # section index -> the parsed section it must become
    for n, edits in per.items():                    # each list's states joined again, so a token may change width
        txt = s.secs[n]
        span, toks = lists[n]
        if span is None:
            raise fl.FeatureError('verify_failed')
        toks = list(toks)
        doc = json.loads(txt)
        data = doc[fl.CODE][fl.key(s.ents[n][0])][K_STATES]['$data']
        for pos, old, new in edits:
            if toks[pos] != b'%d' % old or data[pos] != old:
                raise fl.FeatureError('verify_failed')
            toks[pos], data[pos] = b'%d' % new, new
        s.secs[n] = txt[:span[0]] + b','.join(toks) + txt[span[1]:]
        expect[n] = doc
    out = s.build()
    challenges._verify(b, out, expect)
    s2 = fl.Save(out)                               # read back: each one at its new state, nothing left to raise
    found2, _ = _lists(s2)
    _, todo2, _, _ = _plan(s2)
    if todo2 or any(found2.get(k, (None, None, None))[2] != new for k, (_, _, _, new) in todo.items()):
        raise fl.FeatureError('verify_failed')
    return out, [{'what': 'items', 'step': FEATURE, 'label': LABEL, 'from': '', 'to': len(todo),
                  'ids': [fl.hexid(k) for k in todo], 'states': {fl.hexid(k): [v[2], v[3]] for k, v in todo.items()},
                  'owners': {fl.hexid(k): list(have[k]) for k in todo},
                  'unlisted': [fl.hexid(k) for k in unlisted], 'bytes': len(out) - len(b)}]


def after_edit(b):
    """apply(b) for items.apply and guns.apply: (new bytes, log), or (b, []) when the save's unlock lists aren't as
    expected (the inventory edit stands as it was, and the Wardrobe and gear section reports the problem)."""
    try:
        return apply(b)
    except fl.FeatureError as e:
        if str(e) != 'unlock_layout':
            raise
        return b, []
