# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Fix the inventory: repair a character's inventory that breaks one of the game's rules in a way that is provably safe
to undo, and say what is wrong when it isn't (Save Garage feature module, the Wardrobe and gear section's "Fix the
inventory"). EXPERIMENTAL.

WHY
  Every part that adds or removes inventory rows (guns.py, items.py, consumables.py, ammo.py, garage.py) first checks
  the four rules guns._view keeps, and leaves a character whose inventory breaks one alone ("This character's inventory
  already breaks a rule the game keeps, such as an item listed twice, so it is left alone to keep it safe";
  inventory_damaged). None of the 89 game-written and Save Garage-edited saves on hand breaks one (4 Dec 2026): the
  saves that do were edited by other tools. Without a way out, Wardrobe and gear (and the guns, consumables, ammo and
  garage parts) stay closed for that character for good.

THE RULES (guns._view) AND WHAT IS DONE ABOUT EACH
  In one character's inventory (section d3f59a5e, Inventories[0] Lucia, [1] Jason), rows are the five lists' columns
  (main, vehicles, weapons, wardrobe, character), Items lists each row once as (position << 4) | list, and a row's
  ParentIndex points into ParentGuids, a list of row GUIDs that have rows under them.
  * duplicate_rows (repaired): two or more rows of one list that are the same in every column, GUID included: the row
    was written twice. The first (the lowest position, the one the game wrote) is kept and the later copies are taken
    out of every column of that list. Their Items entries go and the later positions of that list are numbered down,
    as removing a car does in garage.py. Nothing points at a row by its position except Items, and a child points at
    its parent's GUID, which the kept row still has, so nothing is lost.
  * items_listed_twice (repaired): an Items entry that is in Items more often than its row is (the same row listed
    twice). The first is kept in its place, the later copies go; the order of the rest stays.
  * guid_twice (explained, not repaired): two rows that differ but share a GUID. Which one the game means can't be told.
  * parents_twice: a GUID listed twice in ParentGuids; children may point at either index.
  * items_missing: a row that Items doesn't list; items_unknown: an Items entry with no row behind it.
  * parent_dangling: a ParentIndex outside ParentGuids, or at a GUID no row has.
  * parent_unused: a ParentGuids entry with nothing under it.
  Those five aren't repaired: each needs a guess about what the tool that wrote it meant. read() names them.

WHAT IT CHANGES ({'characters': ['lucia' | 'jason', ...]})
  Only that character's inventory, in the section's own text: the copied rows' tokens are removed from each column of
  their list, Items is written again with the later copies gone and the positions numbered down, every other token
  stays the bytes the game wrote. ParentGuids and the parent indices don't change (a copied row has its original's
  parent). Applying it to an inventory that keeps the rules changes nothing.

CHECKED (FeatureError, nothing written)
  not_repairable: the inventory also breaks a rule that isn't repaired here (read() says which), or the repair alone
  doesn't make it keep all four rules. inventory_ok: nothing to repair for a character that was asked for.
  items_layout: the inventory isn't laid out as guns._view expects. bad_request. verify_failed: after the splice the
  inventory must equal the old one with exactly the planned rows and Items entries gone (worked out from the parsed
  values, independently of the splice), keep all four rules (guns._view), and every other byte of the save must be as
  it was.

UNDO: the save Save Garage downloaded is kept (Earlier downloads), so the repair can be taken back by restoring it.
RISK: experimental. The repaired cases are what an exact copy of a row or an Items entry looks like; no damaged save
has been repaired and loaded on a PS5 yet.
"""
import copy
import json
from collections import Counter

import featurelib as fl
import guns
import money

FEATURE = 'invrepair'
SEC = money.SEC_INV
NTH = {'lucia': 0, 'jason': 1}
NAME = {'lucia': 'Lucia', 'jason': 'Jason'}
LISTS = guns.LISTS
G, P = guns.G, guns.P
FIXED = ('duplicate_rows', 'items_listed_twice')
UNFIXED = ('guid_twice', 'parents_twice', 'items_missing', 'items_unknown', 'parent_dangling', 'parent_unused')


def _values(x):
    return x if isinstance(x, list) else (x or {}).get('$data', [])


def _rows(inv):
    """[{list, pos, guid, parent, key}] of every row, key being all its column values (in the list's column order).
    items_layout when the lists aren't columns of equal length."""
    rows = []
    for li, L in enumerate(LISTS, 1):
        obj = inv.get(L) if isinstance(inv, dict) else None
        if not isinstance(obj, dict) or G not in obj or P not in obj:
            raise fl.FeatureError('items_layout')
        cols = [(k, _values(v)) for k, v in obj.items()]
        if any(not isinstance(v, list) for _, v in cols) or len({len(v) for _, v in cols}) != 1:
            raise fl.FeatureError('items_layout')
        n = len(cols[0][1])
        cg, cp = _values(obj[G]), _values(obj[P])
        for i in range(n):
            rows.append({'list': li, 'pos': i, 'guid': cg[i], 'parent': cp[i],
                         'key': tuple(json.dumps(v[i], sort_keys=True) for _, v in cols)})
    return rows


def diagnose(inv):
    """{'problems': {code: count}, 'drop': {list: {positions}}, 'items': new Items list or None, 'fixable': bool} for one
    character's inventory (see the docstring). 'items' is None when no Items entry changes."""
    rows = _rows(inv)
    items = _values(inv.get(money.K_ITEMS))
    parents = _values(inv.get(money.K_PARENTS))
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in items + parents):
        raise fl.FeatureError('items_layout')
    probs = Counter()
    # exact copies of a row (same list, every column): later ones dropped
    first, drop = {}, {}
    for r in rows:
        k = (r['list'], r['key'])
        if k in first:
            drop.setdefault(r['list'], set()).add(r['pos'])
            probs['duplicate_rows'] += 1
        else:
            first[k] = r
    kept = [r for r in rows if r['pos'] not in drop.get(r['list'], ())]
    # a GUID on two rows that differ
    gc = Counter(r['guid'] for r in kept)
    probs['guid_twice'] = sum(1 for n in gc.values() if n > 1)
    probs['parents_twice'] = len(parents) - len(set(parents))
    # Items: later copies of an entry dropped, the dropped rows' entries dropped, positions numbered down
    exists = {(r['pos'] << 4) | r['list'] for r in rows}
    want = Counter((r['pos'] << 4) | r['list'] for r in kept)

    def new_pos(li, p):
        return p - sum(1 for x in drop.get(li, ()) if x < p)

    seen, new_items = Counter(), []
    for it in items:
        li, pos = it & 0xf, it >> 4
        if it not in exists:
            probs['items_unknown'] += 1
            new_items.append(it)
            continue
        if pos in drop.get(li, ()):
            continue                                   # the entry of a dropped copy of a row
        seen[it] += 1
        if seen[it] > want[it]:
            probs['items_listed_twice'] += 1
            continue
        new_items.append((new_pos(li, pos) << 4) | li)
    probs['items_missing'] = sum(max(0, n - seen[it]) for it, n in want.items())
    known = {r['guid'] for r in kept}
    used = set()
    for r in kept:
        if not 0 <= r['parent'] < len(parents) or parents[r['parent']] not in known:
            probs['parent_dangling'] += 1
        else:
            used.add(r['parent'])
    probs['parent_unused'] = 0 if probs['parent_dangling'] else len(parents) - len(used)
    probs = {k: n for k, n in probs.items() if n}
    return {'problems': probs, 'drop': drop, 'items': new_items if new_items != items else None,
            'fixable': bool(probs) and not any(k in probs for k in UNFIXED)}


def _inventories(t):
    try:
        return guns._inventories(t)[1]
    except (fl.FeatureError, ValueError, KeyError, TypeError) as e:
        raise fl.FeatureError('items_layout') from e


# ---------------------------------------------------------------- read
def read(b):
    """Per character: 'state' 'ok' (keeps the rules), 'repairable' (only rules this repairs are broken), 'damaged'
    (others too) or 'layout' (can't be read); 'problems' {code: count}; and 'changes' {rows, items}: the copied rows and
    the repeated Items entries the repair takes out."""
    try:
        invs = _inventories(fl.Save(b).text(SEC))
    except fl.FeatureError:
        invs = None
    out = []
    for who, nth in NTH.items():
        c = {'key': who, 'name': NAME[who], 'state': 'layout', 'problems': {}, 'changes': None}
        try:
            if invs is None or len(invs) <= nth:
                raise fl.FeatureError('items_layout')
            d = diagnose(invs[nth])
        except fl.FeatureError:
            out.append(c)
            continue
        c['problems'] = d['problems']
        c['state'] = 'ok' if not d['problems'] else 'repairable' if d['fixable'] else 'damaged'
        if d['problems']:
            c['changes'] = {'rows': d['problems'].get('duplicate_rows', 0), 'items': d['problems'].get('items_listed_twice', 0)}
        out.append(c)
    return {'feature': FEATURE, 'characters': out, 'risk': 'experimental', 'fixed': list(FIXED), 'unfixed': list(UNFIXED)}


# ---------------------------------------------------------------- apply
def _norm(choice):
    who = choice.get('characters') if isinstance(choice, dict) else None
    if not isinstance(who, list) or not who or any(w not in NTH for w in who):
        raise fl.FeatureError('bad_request')
    return sorted(set(who), key=lambda w: NTH[w])


def _expected(inv, d):
    """The parsed inventory the splice must give: the dropped positions out of each column, Items as planned."""
    exp = copy.deepcopy(inv)
    for li, L in enumerate(LISTS, 1):
        dropped = d['drop'].get(li)
        if not dropped:
            continue
        for k, v in exp[L].items():
            vals = [x for i, x in enumerate(_values(v)) if i not in dropped]
            if isinstance(v, list):
                exp[L][k] = vals
            else:
                v['$data'] = vals
    if d['items'] is not None:
        exp[money.K_ITEMS]['$data'] = d['items']
    return exp


def _splice(t, nth, d):
    """The section text with one character's inventory repaired: tokens removed, Items written again; nothing else."""
    import garage
    a_invs, _ = fl.walk(t, fl.CODE, fl.key(SEC), guns.K_INVS)
    inv_at = fl.elements(t, a_invs)[nth][0]
    mem = {k: (vs, ve) for k, vs, ve in fl.members(t, inv_at)}
    edits = []
    for li, L in enumerate(LISTS, 1):
        dropped = d['drop'].get(li)
        if not dropped:
            continue
        for _k, cvs, cve in fl.members(t, mem[L][0]):
            (s0, s1), toks, _bare = garage._col_span(t, cvs, cve)
            edits.append((s0, s1, b','.join(tok for i, tok in enumerate(toks) if i not in dropped)))
    if d['items'] is not None:
        (s0, s1), _toks, _bare = garage._col_span(t, *mem[money.K_ITEMS])
        edits.append((s0, s1, b','.join(b'%d' % x for x in d['items'])))
    for s0, s1, new in sorted(edits, key=lambda e: -e[0]):
        t = t[:s0] + new + t[s1:]
    return t


def apply(b, choice):
    """{'characters': ['lucia', ...]} -> (bytes, log): each named character's inventory repaired (see the docstring), or
    FeatureError with nothing written."""
    who_list = _norm(choice)
    s = fl.Save(b)
    t0 = s.text(SEC)
    t = t0
    log = []
    for who in who_list:
        nth = NTH[who]
        invs = _inventories(t)
        d = diagnose(invs[nth])
        if not d['problems']:
            raise fl.FeatureError('inventory_ok')
        if not d['fixable']:
            raise fl.FeatureError('not_repairable')
        exp = _expected(invs[nth], d)
        t2 = _splice(t, nth, d)
        try:
            invs2 = _inventories(t2)
            json.loads(t2)
        except (fl.FeatureError, ValueError) as e:
            raise fl.FeatureError('verify_failed') from e
        if invs2[nth] != exp or any(x != y for i, (x, y) in enumerate(zip(invs, invs2)) if i != nth) or len(invs2) != len(invs):
            raise fl.FeatureError('verify_failed')
        try:
            guns._view(invs2[nth], who)                  # all four rules kept now
        except fl.FeatureError as e:
            raise fl.FeatureError('not_repairable' if str(e) == 'inventory_damaged' else 'verify_failed') from e
        if diagnose(invs2[nth])['problems']:
            raise fl.FeatureError('verify_failed')
        n_rows, n_items = d['problems'].get('duplicate_rows', 0), d['problems'].get('items_listed_twice', 0)
        log.append({'what': 'items', 'feature': FEATURE, 'character': who, 'label': 'Inventory fixed (%s)' % NAME[who],
                    'from': '', 'to': '%d copied rows and %d repeated Items entries taken out' % (n_rows, n_items),
                    'rows': n_rows, 'items': n_items, 'experimental': True})
        t = t2
    s.set_text(SEC, t)
    out = s.build()
    s2, s0 = fl.Save(out), fl.Save(b)                    # every other section byte for byte as it was
    if len(s2.secs) != len(s0.secs) or any(x != y for i, (x, y) in enumerate(zip(s0.secs, s2.secs)) if i != s0.index(SEC)) \
            or s2.text(SEC) != t:
        raise fl.FeatureError('verify_failed')
    return out, log
