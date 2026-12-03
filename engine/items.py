# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Add items from the item catalogue (itemcatalog.py) to Lucia's or Jason's inventory: clothing and accessories in every
colour, cosmetics, piercings, hair and tattoos, phone cases and mods, weapons with their editions, weapon parts, camos
and metal finishes (Save Garage feature module, the Edit step's Wardrobe and gear section).

THE CATALOGUE (dev_scratch/gen_itemcatalog.py, from research_scratch/megasave/notes/item-catalogue.tsv)
  Every item seen in the owner's game-written saves, the "100%" save and the mega save (thanks to slaysohard on Discord
  for the mega save), except tools and fists, weapons only ever seen stored elsewhere (no recipe), armour vests (they
  stack in the locker) and the wardrobe entries every save already has (the body, the phone, the saved-outfit slots).
  Each item carries the tags the page shows: game (seen in a game-written save) or edited (only seen in edited saves:
  the game may drop it), plus edition (an edition, bonus or possibly paid item) and story (a story or mission edition:
  adding it before its mission may clash). Female garments go to Lucia only, male ones to Jason only, and the other
  appearance items to whoever the catalogue names; gear (weapons, kits, parts, camos, finishes) to either. Plus 1,466
  garments (dev_scratch/gen_itemcatalog_ps5.py) found by joaat and captured with the Leonida mod menu, tagged game:
  the game kept each in the inventory after a load and save on the owner's PS5 (2 Dec 2026); the 934 it dropped are
  left out (research_scratch/leonida/notes/garments-rejected.json).

WHAT IT CHANGES (inventory section d3f59a5e, Lucia's inventory 0 and Jason's inventory 1 only), per item, as
research_scratch/megasave/notes/inventory.md section 9 describes it:
  * clothing, accessories and the game's own piercings: one wardrobe-list row (list 4) under the wardrobe container:
    Quantities 1, EquippedFlags false, WearStatusHashes 0;
  * makeup, nail polish, toenails, grillz, the other piercings, hair and tattoos: one main-list row under the wardrobe;
  * phone cases, tints, wallpapers and ringtones: one main-list row under the phone mod container;
  * a weapon: guns.py's method, row for row: the weapons-list row (14 columns) under the weapon container, its base
    kit under it (equipped) and the kit's factory parts under the kit (fitted), each holding 1 (itemcatalog.GUNS: the
    recipe, gundata.RECIPES where it has one); a thrown weapon at the unowned slot with the ammo row it comes with; the
    weapon in OwnedWeaponsHistory, in its sorted place (not for thrown weapons, as the game leaves them out);
  * an edition kit: one main-list row under the gun, not equipped (the kit in use stays as it is); a gun's base kit
    the gun lacks: the kit with its factory parts, equipped only when the gun has no kit in use;
  * a part, camo or metal finish: one main-list row under the gun's base kit, not equipped (the part fitted stays);
  * the unlock lists (weaponunlocks.py): every weapon variant (a kit that isn't the gun's base kit) the characters own,
    the ones added here and any added before, at the state the game gives an owned one, 15, so the weapon locker
    equips it (PS5-confirmed by Necrul); every garment the characters own that is listed at 0 (hidden in the
    wardrobe) at 15, as the game hands one out; the state of anything else is left as it is.
  Every new row holds 1 (thrown ammo excepted) and is registered in Items as (row << 4) | list; a new parent (a new gun,
  a new kit) goes into ParentGuids with its first child. GUIDs follow the game's pattern: the console's high 32 bits
  (those of Lucia's root row, sp_player) and the low bits counting up from the highest GUID of that console in any
  inventory, skipping any value in use, so new guns get the consecutive GUIDs the game gives a bought gun; refused
  (guid_overflow) when the low bits would run out. Weapons and edition kits the compendium knows and lacks are added
  to it (compendium.py, with its counters), and the 100% figure is worked out again (checklist.py), as guns.py does.
  Anything the character already has is skipped: a garment or appearance item anywhere in the inventory, a weapon in
  any weapons-list row, a kit on that gun, a part under that gun's base kit; so applying the same edit again changes
  nothing. A part, camo, finish or kit needs its gun: owned, or added in the same edit (gun_not_owned otherwise); a
  part, camo or finish also the gun's base kit, owned or added (no_base_kit). The rows are appended column by column in
  the section's own text, never re-serialised; the inventory is checked before and after, and the edit is refused
  when it isn't exactly the old one plus the new rows.

SIZE
  Items may go up to money.ITEM_MAX (4,422, the most the game is known to have written for one character); past
  money.ITEM_LIMIT (4,095) the page warns. The Autosave's size is checked for every edit in app.py (savedit.AUTOSAVE_MAX).

CHECKED BEFORE AND AFTER (refused with FeatureError, nothing written)
  inventory_damaged (guns._view's rules), items_layout (guns._view's layout checks, the wardrobe list's columns, or a
  container an item goes under, aren't as the game writes them), item_limit, not_offered (not in the catalogue, not for
  that character or not for that gun), gun_not_owned, no_base_kit, guid_overflow, bad_request, verify_failed.

RISK: experimental. On a PS5 after title update 930.087.001 (30 Nov 2026) the clothing "Add everything" gives showed in
the wardrobe once the save loaded, with 4,273 Items entries for Lucia. The 1,466 PS5-kept garments stayed after the
game loaded and saved again (2 Dec 2026). The other items, and whether they stay after the game saves and loads again,
aren't tested yet.
"""
import json
from collections import Counter, defaultdict

import featurelib as fl
import guns
import itemcatalog
import money
import weaponunlocks

FEATURE = 'items'
SEC = money.SEC_INV
J = money.joaat
M32 = fl.M32
U64 = (1 << 64) - 1
G, P, I, S, Q, F = money.K_GUID, money.K_PARENT, money.K_ITEM, money.K_SLOT, money.K_QTY, money.K_FLAG
K_WEAR = '$0x9dac6294'                                          # WearStatusHashes
K_INVS, K_HISTORY = guns.K_INVS, guns.K_HISTORY
LISTS = guns.LISTS                                              # list numbers 1 to 5
K_WEAPONS, K_WARDROBE = money.K_SUBLISTS[1], money.K_SUBLISTS[2]
WARDROBE_COLUMNS = (G, P, I, S, Q, F, K_WEAR)
CHARACTERS, NTH, NAME, INVENTORY_ID = guns.CHARACTERS, guns.NTH, guns.NAME, guns.INVENTORY_ID
WHO_CODE = {'lucia': 'L', 'jason': 'J'}
OWNED, UNOWNED, AMMO_SLOT = guns.OWNED_SLOT, guns.UNOWNED_SLOT, guns.AMMO_SLOT
WARDROBE, WARDROBE_SLOT = J('wardrobe'), J('slotid_wardrobe')
PHONE, PHONE_SLOT = J('phone_mod_container'), J('slotid_phone_mods')
ITEM_LIMIT, ITEM_MAX = money.ITEM_LIMIT, money.ITEM_MAX

ITEMS = {int(e['id'], 16): e for e in itemcatalog.ITEMS}
GUNS = {int(w, 16): g for w, g in itemcatalog.GUNS.items()}
PART_KINDS = ('attachment', 'camo', 'finish')
PHONE_KINDS = ('phone_case', 'phone_tint', 'phone_wallpaper', 'phone_ringtone')
# the order entries are worked through: a gun before its kits, a base kit before the parts that go under it
ORDER = {'weapon': 0, 'weapon_kit': 1, 'attachment': 2, 'camo': 2, 'finish': 2}


def _h(x):
    return int(x, 16) if isinstance(x, str) else x


def _hex(x):
    """An item or gun id: 8 hex digits, with or without 0x. -> int, or bad_request."""
    if not isinstance(x, str):
        raise fl.FeatureError('bad_request')
    s = x[2:] if x[:2].lower() == '0x' else x
    if len(s) != 8 or any(c not in '0123456789abcdefABCDEF' for c in s):
        raise fl.FeatureError('bad_request')
    return int(s, 16)


def catalog():
    """The catalogue as the page uses it (GET /api/items/catalog)."""
    return {'tags': itemcatalog.TAGS, 'types': itemcatalog.TYPES, 'guns': itemcatalog.GUNS, 'items': itemcatalog.ITEMS,
            'itemLimit': ITEM_LIMIT, 'itemMax': ITEM_MAX}


def clothing_ids(who):
    """Every garment the catalogue has for this character, in catalogue order: its wardrobe-list items (list 4: clothing,
    accessories and the game's own piercings). Owning a garment is only this: a row for the item under the character's
    wardrobe container, as add puts it there, and, where the garment is in the unlock lists, a state other than 0: at 0
    the game doesn't show it (weaponunlocks.py raises an owned garment from 0 to 15 after every add, as the game hands
    one out; a garment in neither list needs nothing). The saves sold as clothing and outfit unlocks hold no more than
    the rows (127 to 408 of these for Lucia, 116 to 117 for Jason, plus the body rows every save has), and
    UnlocksMarkedNew only drives the "new" badge."""
    code = WHO_CODE[who]
    return [e['id'] for e in itemcatalog.ITEMS if e['l'] == 4 and code in e['c']]


def clothing_choice(who=None):
    """The apply choice that gives one character (or both, who None) every catalogue garment: {'add': [{'owner', 'item'}]}.
    apply skips what a character has, so this is safe on any save."""
    return {'add': [{'owner': w, 'item': i} for w, _, _ in CHARACTERS if who in (None, w) for i in clothing_ids(w)]}


def clothing_status(b):
    """What each character has of its catalogue garments in save b: {who: {'total', 'owned', 'missing'}}, or {'problem':
    code} for a character whose inventory can't be read. Read only."""
    try:
        _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, TypeError, IndexError):
        return {w: {'problem': 'items_layout'} for w, _, _ in CHARACTERS}
    out = {}
    for who, _, nth in CHARACTERS:
        try:
            have = _State(invs[nth], who).have
        except (fl.FeatureError, IndexError, KeyError, TypeError):
            out[who] = {'problem': 'items_layout'}
            continue
        ids = clothing_ids(who)
        owned = sum(1 for i in ids if int(i, 16) in have)
        out[who] = {'total': len(ids), 'owned': owned, 'missing': len(ids) - owned}
    return out


# ---------------------------------------------------------------- one character's inventory
def _column(x):
    return x if isinstance(x, list) else (x or {}).get('$data', [])


class _State:
    """What one character has, read from its inventory after guns._view's checks."""

    def __init__(self, inv, who):
        self.who = who
        try:
            self.view = guns._view(inv, who)                     # inventory_damaged, or guns_layout: here items_layout
        except fl.FeatureError as e:
            raise fl.FeatureError('items_layout' if str(e) == 'guns_layout' else str(e)) from e
        wl = inv[K_WARDROBE]
        if not isinstance(wl, dict) or tuple(wl) != WARDROBE_COLUMNS:
            raise fl.FeatureError('items_layout')
        for k in WARDROBE_COLUMNS:
            guns._column(wl[k], k == F)                          # the columns' types, as guns._view checks the others
        self.eq = {}                                             # GUID -> EquippedFlags
        for L in LISTS:
            cols = inv[L]
            for g, e in zip(_column(cols[G]), _column(cols[F])):
                self.eq[g] = e
        rows = self.view['rows']
        self.kids = defaultdict(list)
        for r in rows:
            if r['parent_guid'] != r['guid']:
                self.kids[r['parent_guid']].append(r)
        self.have = {r['item'] for r in rows}
        root = self.view['root']

        def container(item, slot):
            cs = [r for r in self.kids[root] if r['list'] == 1 and r['item'] == item and r['slot'] == slot]
            return cs[0]['guid'] if len(cs) == 1 else None
        self.wardrobe, self.phone = container(WARDROBE, WARDROBE_SLOT), container(PHONE, PHONE_SLOT)
        self.ammo = self.view['ammo']
        self.guns = {}                                           # weapon -> {'row', 'kits', 'base', 'parts', 'kitInUse'}
        by_weapon = defaultdict(list)
        for r in rows:
            if r['list'] == 3:
                by_weapon[r['item']].append(r)
        for w, rs in by_weapon.items():
            rs.sort(key=lambda r: (r['slot'] not in (OWNED, UNOWNED), r['pos']))
            want = _h(GUNS[w]['kit']) if w in GUNS and GUNS[w].get('kit') else None
            best = None
            for r in rs:
                ks = [k for k in self.kids[r['guid']] if k['list'] == 1]
                base = next((k for k in ks if k['item'] == want), None) or next((k for k in ks if self.kids[k['guid']]), None)
                if best is None or (base is not None and best[2] is None):
                    best = (r, ks, base)
                if base is not None:
                    break
            r, ks, base = best
            self.guns[w] = {'row': ('old', r['guid']), 'kits': {k['item'] for k in ks},
                            'base': ('old', base['guid']) if base else None,
                            'parts': {c['item'] for c in self.kids[base['guid']]} if base else set(),
                            'kitInUse': any(self.eq.get(k['guid']) is True for k in ks)}


# ---------------------------------------------------------------- the choice
def _choice(choice):
    """[(who, item, gun or None)] from {'add': [{'owner', 'item', 'gun'}]}, each once, in the order given."""
    if not isinstance(choice, dict) or set(choice) - {'add'} or not isinstance(choice.get('add', []), list):
        raise fl.FeatureError('bad_request')
    out, seen = [], set()
    for e in choice.get('add') or []:
        if not isinstance(e, dict) or set(e) - {'owner', 'item', 'gun'} or e.get('owner') not in NTH:
            raise fl.FeatureError('bad_request')
        who, item = e['owner'], _hex(e.get('item'))
        gun = _hex(e['gun']) if e.get('gun') is not None else None
        c = ITEMS.get(item)
        if c is None or WHO_CODE[who] not in c['c']:
            raise fl.FeatureError('not_offered')
        if c['k'] in PART_KINDS or c['k'] == 'weapon_kit':
            if gun is None and c['k'] == 'weapon_kit' and len(c['g']) == 1:
                gun = _h(c['g'][0])
            if gun is None:
                raise fl.FeatureError('bad_request')
            if '%08x' % gun not in c['g']:
                raise fl.FeatureError('not_offered')
        elif gun is not None:
            raise fl.FeatureError('bad_request')
        if (who, item, gun) not in seen:
            seen.add((who, item, gun))
            out.append((who, item, gun))
    return out


# ---------------------------------------------------------------- planning
class _Plan:
    """The rows one character gets, in the order they are written; a parent is ('old', guid) or ('new', row index)."""

    def __init__(self, who, state):
        self.who, self.st = who, state
        self.rows = []
        self.history = []
        self.compendium = []
        self.new_guns = {}
        self.new_items = set()
        self.done = Counter()                                    # kind -> entries added
        self.skipped = Counter()                                 # why -> entries skipped

    def add(self, li, item, slot, parent, qty=1, eq=False, extra=None):
        self.rows.append({'list': li, 'item': item, 'slot': slot, 'parent': parent, 'qty': qty, 'eq': eq, 'extra': extra or {}})
        return ('new', len(self.rows) - 1)

    def gun(self, w):
        return self.new_guns.get(w) or self.st.guns.get(w)

    def weapon(self, w):
        st, g = self.st, GUNS.get(w)
        if g is None:
            raise fl.FeatureError('not_offered')
        if w in st.guns or w in self.new_guns:
            return 'has'
        thrown = bool(g.get('u'))
        if thrown and g.get('ammo') and _h(g['ammo'][0]) in st.ammo:
            return 'has'                                         # its ammo without the weapon, which no save shows: left alone, as guns.py does
        inv_id = INVENTORY_ID[self.who]
        row = self.add(3, w, UNOWNED if thrown else OWNED, ('old', st.view['container']), extra={
            guns.DAMAGE: 0, guns.ATTACH: M32, guns.X73: 0, guns.LOCATIONS: inv_id if thrown else 0,
            guns.SOURCES: 0 if thrown else inv_id, guns.FAVOURITE: True, guns.X08: True, guns.X59: False})
        info = {'row': row, 'kits': set(), 'base': None, 'parts': set(), 'kitInUse': False}
        if g.get('kit'):
            kit = _h(g['kit'])
            info['base'] = self.add(1, kit, _h(g['ks']), row, eq=bool(g['keq']))
            info['kits'].add(kit)
            info['kitInUse'] = bool(g['keq'])
            for part, slot in g['p']:
                self.add(1, _h(part), _h(slot), info['base'], eq=True)
                info['parts'].add(_h(part))
        if thrown and g.get('ammo'):
            self.add(1, _h(g['ammo'][0]), AMMO_SLOT, ('old', st.view['root']), qty=int(g['ammo'][1]))
        self.new_guns[w] = info
        if not thrown and w not in st.view['history']:
            self.history.append(w)
        self.compendium.append(w)
        return 'add'

    def kit(self, k, w):
        c, info = ITEMS[k], self.gun(w)
        if info is None:
            raise fl.FeatureError('gun_not_owned')
        if k in info['kits'] or (c.get('b') and info['base'] is not None):
            return 'has'
        slot = _h((c.get('gs') or {}).get('%08x' % w) or c['s'])
        if c.get('b'):                                           # the gun's base kit, with its factory parts
            eq = not info['kitInUse']
            info['base'] = self.add(1, k, slot, info['row'], eq=eq)
            info['kitInUse'] = info['kitInUse'] or eq
            for part, pslot in (GUNS.get(w) or {}).get('p', []):
                self.add(1, _h(part), _h(pslot), info['base'], eq=True)
                info['parts'].add(_h(part))
        else:                                                    # an edition: owned, not in use
            self.add(1, k, slot, info['row'])
            self.compendium.append(k)
        info['kits'].add(k)
        return 'add'

    def part(self, x, w):
        c, info = ITEMS[x], self.gun(w)
        if info is None:
            raise fl.FeatureError('gun_not_owned')
        if info['base'] is None:
            raise fl.FeatureError('no_base_kit')
        if x in info['parts']:
            return 'has'
        self.add(1, x, _h((c.get('gs') or {}).get('%08x' % w) or c['s']), info['base'])
        info['parts'].add(x)
        return 'add'

    def wear(self, x):
        c, st = ITEMS[x], self.st
        if x in st.have or x in self.new_items:
            return 'has'
        parent = st.phone if c['k'] in PHONE_KINDS else st.wardrobe
        if parent is None:
            raise fl.FeatureError('items_layout')
        self.add(c['l'], x, _h(c['s']), ('old', parent), extra={K_WEAR: 0} if c['l'] == 4 else None)
        self.new_items.add(x)
        return 'add'

    def entry(self, item, gun):
        k = ITEMS[item]['k']
        if k == 'weapon':
            return self.weapon(item)
        if k == 'weapon_kit':
            return self.kit(item, gun)
        if k in PART_KINDS:
            return self.part(item, gun)
        return self.wear(item)


def _plans(t, entries, strict=True):
    """{who: _Plan} and, per entry, what happens to it: 'add', 'has' or a refusal code (raised when strict)."""
    _, invs = guns._inventories(t)
    order = sorted(range(len(entries)), key=lambda i: (ORDER.get(ITEMS[entries[i][1]]['k'], 3), i))
    plans, results = {}, {}
    for i in order:
        who, item, gun = entries[i]
        if who not in plans:
            plans[who] = _Plan(who, _State(invs[NTH[who]], who))
        p = plans[who]
        try:
            r = p.entry(item, gun)
        except fl.FeatureError as e:
            if strict:
                raise
            r = str(e)
        results[i] = r
        if r == 'add':
            p.done[ITEMS[item]['k']] += 1
        else:
            p.skipped[r] += 1
    return plans, [results[i] for i in range(len(entries))]


def classify(b, choice):
    """What applying `choice` to save `b` would do with each entry ('add', 'has' or a refusal code), nothing written
    (copyedits.py keeps the entries another save can take)."""
    entries = _choice(choice)
    return entries, _plans(fl.Save(b).text(SEC), entries, strict=False)[1]


# ---------------------------------------------------------------- writing
def _console(invs):
    """(high 32 bits of the console's GUIDs, every GUID in use, the highest low part of that console's GUIDs)."""
    root = None
    for inv in invs[:2]:                                         # sp_player, its own parent: the same row in both inventories
        parents = _column(inv.get(money.K_PARENTS))
        for L in LISTS:
            cols = inv.get(L) or {}
            root = next((g for g, p in zip(_column(cols.get(G)), _column(cols.get(P))) if 0 <= p < len(parents) and parents[p] == g), None)
            if root is not None:
                break
        if root is not None:
            break
    if root is None:
        raise fl.FeatureError('items_layout')
    high = (root & U64) >> 32
    used, low = set(), 0
    for inv in invs:
        for L in LISTS:
            for g in _column((inv.get(L) or {}).get(G)):
                used.add(g & U64)
        for g in _column(inv.get(money.K_PARENTS)):
            used.add(g & U64)
    for u in used:
        if u >> 32 == high:
            low = max(low, u & M32)
    return high, used, low


def _signed(u):
    return u - (1 << 64) if u >= 1 << 63 else u


def _token(v):
    return b'true' if v is True else b'false' if v is False else b'%d' % v


def _append_column(t, vs, tokens):
    """Append tokens to the column whose value starts at vs: a typed array object, or a bare true/false list."""
    if not tokens:
        return t
    if t[vs] == ord('['):
        ve = fl.value_end(t, vs)
        return t[:ve - 1] + (b',' if ve - vs > 2 else b'') + b','.join(tokens) + t[ve - 1:]
    return fl.typed_append(t, vs, tokens)


def _insert_history(t, vs, add):
    """Put weapons into OwnedWeaponsHistory (the list at vs) in their sorted places; the old entries stay byte for byte."""
    for h in sorted(add):
        els = fl.elements(t, vs)
        tok = b'{"$data":"0x%08x"}' % h
        pos = next((a for a, z in els if int(json.loads(t[a:z])['$data'], 16) > h), None)
        if pos is None:
            ve = fl.value_end(t, vs)
            t = t[:ve - 1] + (b',' if els else b'') + tok + t[ve - 1:]
        else:
            t = t[:pos] + tok + b',' + t[pos:]
    return t


def _layout(plan, inv, next_guid):
    """GUIDs, ParentGuids indices, Items entries and every column's new values for one character's plan.
    -> (values {list: {column: [python values]}}, new ParentGuids, new Items entries, next_guid)."""
    parents = list(_column(inv[money.K_PARENTS]))
    index = {g: i for i, g in enumerate(parents)}
    counts = {li: len(_column(inv[L][G])) for li, L in enumerate(LISTS, 1)}
    new_parents, new_items, guids = [], [], []
    values = defaultdict(lambda: defaultdict(list))
    for r in plan.rows:
        guids.append(next_guid())
    for n, r in enumerate(plan.rows):
        kind, ref = r['parent']
        pg = ref if kind == 'old' else guids[ref]
        if pg not in index:
            index[pg] = len(parents) + len(new_parents)
            new_parents.append(pg)
        li = r['list']
        cols = values[li]
        for k, v in ((G, guids[n]), (P, index[pg]), (I, r['item']), (S, r['slot']), (Q, r['qty']), (F, r['eq'])):
            cols[k].append(v)
        for k, v in r['extra'].items():
            cols[k].append(v)
        new_items.append((counts[li] << 4) | li)
        counts[li] += 1
    return values, new_parents, new_items, guids


def _edit(t, nth, inv, values, new_parents, new_items, history):
    """Append the new values to the nth inventory's text, from its last member to its first so every span found stays put."""
    s, _ = fl.walk(t, fl.CODE, fl.key(SEC), K_INVS)
    a, _ = fl.elements(t, s)[nth]
    mem = fl.members(t, a)
    if [k for k, _, _ in mem] != list(inv):
        raise fl.FeatureError('items_layout')
    for k, vs, ve in reversed(mem):
        if k == K_HISTORY and history:
            t = _insert_history(t, vs, history)
        elif k == money.K_PARENTS and new_parents:
            t = fl.typed_append(t, vs, [b'%d' % g for g in new_parents])
        elif k == money.K_ITEMS and new_items:
            t = fl.typed_append(t, vs, [b'%d' % x for x in new_items])
        elif k in LISTS and values.get(LISTS.index(k) + 1):
            cols = values[LISTS.index(k) + 1]
            cm = fl.members(t, vs)
            if set(c for c, _, _ in cm) != set(cols):
                raise fl.FeatureError('items_layout')
            for ck, cvs, cve in reversed(cm):
                t = _append_column(t, cvs, [_token(v) for v in cols[ck]])
    return t


def _verify(old_inv, new_inv, who, values, new_parents, new_items, history, plan):
    """The new inventory is the old one plus exactly the planned rows, Items entries, ParentGuids and history entries."""
    guns._view(new_inv, who)                                     # every rule the game keeps still holds
    if list(new_inv) != list(old_inv):
        raise fl.FeatureError('verify_failed')
    for k in new_inv:
        if k not in LISTS + (money.K_ITEMS, money.K_PARENTS, K_HISTORY) and new_inv[k] != old_inv[k]:
            raise fl.FeatureError('verify_failed')
    for li, L in enumerate(LISTS, 1):
        o, n = old_inv[L], new_inv[L]
        if list(o) != list(n):
            raise fl.FeatureError('verify_failed')
        want = values.get(li, {})
        for k, v in o.items():
            ov, nv = _column(v), _column(n[k])
            if isinstance(v, dict) and v.get('$content') != n[k].get('$content'):
                raise fl.FeatureError('verify_failed')
            if nv[:len(ov)] != ov or nv[len(ov):] != list(want.get(k, [])):
                raise fl.FeatureError('verify_failed')
    for k, add in ((money.K_ITEMS, new_items), (money.K_PARENTS, new_parents)):
        ov, nv = _column(old_inv[k]), _column(new_inv[k])
        if nv != ov + add:
            raise fl.FeatureError('verify_failed')
    oh = [int(x['$data'], 16) for x in old_inv[K_HISTORY]]
    nh = [int(x['$data'], 16) for x in new_inv[K_HISTORY]]
    if nh != sorted(set(oh) | set(history)) or len(nh) != len(oh) + len(history):
        raise fl.FeatureError('verify_failed')
    # nothing equipped twice: each new equipped row is the only equipped row in its slot under its parent
    eq = Counter()
    pg = _column(new_inv[money.K_PARENTS])
    new_guids = set()
    for li, L in enumerate(LISTS, 1):
        cols = new_inv[L]
        gs, ps, ss, fs = (_column(cols[k]) for k in (G, P, S, F))
        new_guids |= set(gs[len(gs) - len(values.get(li, {}).get(G, [])):])
        for g, p, s, f in zip(gs, ps, ss, fs):
            if f is True:
                eq[(pg[p], s & M32)] += 1
    for li, L in enumerate(LISTS, 1):
        cols = new_inv[L]
        for g, p, s, f in zip(*(_column(cols[k]) for k in (G, P, S, F))):
            if g in new_guids and f is True and eq[(pg[p], s & M32)] != 1:
                raise fl.FeatureError('verify_failed')


def apply(b, choice):
    """choice: {'add': [{'owner': 'lucia' | 'jason', 'item': '<8 hex>', 'gun': '<8 hex>'}]} ('gun' for parts, camos,
    finishes and kits that fit several guns) -> (new bytes, log). What a character has already is skipped."""
    entries = _choice(choice)
    if not entries:
        return b, []
    s = fl.Save(b)
    t = s.text(SEC)
    top, invs = guns._inventories(t)
    plans, _ = _plans(t, entries)
    plans = {w: p for w, p in plans.items() if p.rows}
    if not plans:
        return b, []
    high, used, low = _console(invs)

    def next_guid():
        nonlocal low
        while True:
            low += 1
            if low > M32:
                raise fl.FeatureError('guid_overflow')
            u = (high << 32) | low
            if u not in used:
                used.add(u)
                return _signed(u)
    laid = {}
    for who, nth in sorted(((w, NTH[w]) for w in plans), key=lambda x: x[1]):      # Lucia's GUIDs first, then Jason's
        p = plans[who]
        n_items = len(_column(invs[nth][money.K_ITEMS]))
        if n_items + len(p.rows) > ITEM_MAX:
            raise fl.FeatureError('item_limit')
        laid[who] = _layout(p, invs[nth], next_guid)
    t2 = t
    for who in sorted(plans, key=lambda w: -NTH[w]):            # Jason's inventory comes later in the text: it goes first
        values, new_parents, new_items, _ = laid[who]
        t2 = _edit(t2, NTH[who], invs[NTH[who]], values, new_parents, new_items, plans[who].history)
    top2, invs2 = guns._inventories(t2)
    if len(invs2) != len(invs) or {k: v for k, v in top2.items() if k != K_INVS} != {k: v for k, v in top.items() if k != K_INVS}:
        raise fl.FeatureError('verify_failed')
    log = []
    for i, (a, z) in enumerate(zip(invs, invs2)):
        who = next((w for w, n in NTH.items() if n == i), None)
        if who not in plans:
            if a != z:
                raise fl.FeatureError('verify_failed')
            continue
        values, new_parents, new_items, _ = laid[who]
        p = plans[who]
        _verify(a, z, who, values, new_parents, new_items, p.history, p)
        n_old = len(_column(a[money.K_ITEMS]))
        log.append({'what': 'items', 'label': 'Items added (%s)' % NAME[who], 'from': '', 'to': sum(p.done.values()),
                    'character': who, 'added': dict(p.done), 'skipped': dict(p.skipped), 'rows': len(p.rows),
                    'items': [n_old, n_old + len(p.rows)], 'history': len(p.history)})
    s.set_text(SEC, t2)
    out = s.build()
    # the compendium: weapons and edition kits the character now owns are discovered, as in every game save
    import checklist
    import compendium
    found = {h for h, _ in compendium._lists(fl.Save(out).text(compendium.SEC)).get(compendium.T_WEAPONS, [])}
    known = {c['hash'] for c in compendium.CANDIDATES[compendium.T_WEAPONS]}
    missing = []
    for p in plans.values():
        missing += [h for h in p.compendium if h not in found and h in known and h not in missing]
    if missing:
        out, clog = compendium.apply(out, {'groups': ['weapons'], 'ids': ['%08x' % h for h in missing], 'unverified_ok': True})
        if not any(x.get('what') == 'compendium' and x.get('added') == len(missing) for x in clog):
            raise fl.FeatureError('verify_failed')
        log += [dict(x, what='completion', step=x.get('what')) if x.get('what') == 'compendium' else x for x in clog]
        out, klog = checklist.apply(out, {'overall': 'recompute'})
        log += [dict(x, what='completion', step=x.get('what'), label='100% completion') for x in klog]
    # the unlock lists: every weapon variant the characters own at the state the game gives an owned one (15), so
    # the weapon locker equips it (weaponunlocks.py; PS5-confirmed by Necrul), and every owned garment listed at 0
    # at 15, so the wardrobe shows it
    out, ulog = weaponunlocks.after_edit(out)
    log += ulog
    log[0]['bytes'] = len(out) - len(b)
    return out, log


# ---------------------------------------------------------------- removing shop cosmetics
# Hair, make-up, nail polish, grillz and tattoos are the game's own shop items (the barber, the salon and the tattoo
# parlour). "Add everything" used to fill a save with the whole catalogue of them, which stopped those shops working.
# These are the only kinds remove() will take out: they are leaf rows in the main list (list 1) under the wardrobe
# container, with no children of their own and no WearStatus column, so a row can be dropped without touching anything
# a gun, a kit or a garment needs. remove() takes out exactly the chosen rows, renumbers the main list's Items indices
# and leaves every other list, the ParentGuids and the history byte for byte, then checks all of that before it writes.
REMOVABLE_KINDS = frozenset({'hair', 'makeup', 'nail_polish', 'toenail_polish', 'grillz', 'tattoo'})


def _array_tokens(t, vs):
    """The element tokens of the array value at vs, whether it is a bare [..] list or a typed-array object."""
    if t[vs] == ord('['):
        ve = fl.value_end(t, vs)
        inner = t[vs + 1:ve - 1]
        return inner.split(b',') if inner.strip() else []
    _, toks = fl.typed_values(t, vs)
    return toks


def _rewrite_array(t, vs, tokens):
    """Replace the elements of the array value at vs with tokens (a non-empty list)."""
    if t[vs] == ord('['):
        ve = fl.value_end(t, vs)
        return t[:vs + 1] + b','.join(tokens) + t[ve - 1:]
    span, _ = fl.typed_values(t, vs)
    if span is None:
        return fl.typed_append(t, vs, tokens)
    s, e = span
    return t[:s] + b','.join(tokens) + t[e:]


def _items_after_removal(tokens, del_pos):
    """The Items tokens with the deleted main-list rows gone and the rest of the main list's indices closed up."""
    import bisect
    dps = sorted(del_pos)
    out = []
    for tok in tokens:
        e = int(tok)
        ln, idx = e & 0xf, e >> 4
        if ln == 1:
            if idx in del_pos:
                continue
            out.append(b'%d' % (((idx - bisect.bisect_left(dps, idx)) << 4) | 1))
        else:
            out.append(tok)
    return out


def _remove_edit(t, nth, inv, del_pos):
    """Drop the main-list rows at del_pos from the nth inventory: each main-list column loses those positions, and Items
    loses their entries and renumbers the rest. Written from the last member to the first so every span found stays put."""
    s, _ = fl.walk(t, fl.CODE, fl.key(SEC), K_INVS)
    a, _ = fl.elements(t, s)[nth]
    mem = fl.members(t, a)
    if [k for k, _, _ in mem] != list(inv):
        raise fl.FeatureError('items_layout')
    dpset = set(del_pos)
    L1 = LISTS[0]
    for k, vs, ve in reversed(mem):
        if k == money.K_ITEMS:
            t = _rewrite_array(t, vs, _items_after_removal(_array_tokens(t, vs), dpset))
        elif k == L1:
            for ck, cvs, cve in reversed(fl.members(t, vs)):
                toks = _array_tokens(t, cvs)
                t = _rewrite_array(t, cvs, [tok for i, tok in enumerate(toks) if i not in dpset])
    return t


def _remove_verify(old_inv, new_inv, who, del_pos):
    """The new inventory is the old one with exactly the main-list rows at del_pos gone: Items renumbered, every other
    list, ParentGuids, history and column untouched, and the game's own rules still hold."""
    guns._view(new_inv, who)
    if list(new_inv) != list(old_inv):
        raise fl.FeatureError('verify_failed')
    L1 = LISTS[0]
    for k in old_inv:
        if k in (L1, money.K_ITEMS):
            continue
        if new_inv[k] != old_inv[k]:
            raise fl.FeatureError('verify_failed')
    dp = set(del_pos)
    if list(old_inv[L1]) != list(new_inv[L1]):
        raise fl.FeatureError('verify_failed')
    for ck in old_inv[L1]:
        ov, nv = _column(old_inv[L1][ck]), _column(new_inv[L1][ck])
        if nv != [x for i, x in enumerate(ov) if i not in dp]:
            raise fl.FeatureError('verify_failed')
    oi, ni = _column(old_inv[money.K_ITEMS]), _column(new_inv[money.K_ITEMS])
    if [int(x) for x in _items_after_removal([b'%d' % e for e in oi], dp)] != ni:
        raise fl.FeatureError('verify_failed')


def removable_status(b):
    """What each character has of the shop cosmetics remove() can take out: {who: {'items': [<8 hex>], 'count', 'byKind'}}
    or {'problem': code}. Read only."""
    try:
        _, invs = guns._inventories(fl.Save(b).text(SEC))
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, TypeError, IndexError):
        return {w: {'problem': 'items_layout'} for w, _, _ in CHARACTERS}
    out = {}
    for who, _, nth in CHARACTERS:
        try:
            v = guns._view(invs[nth], who)
        except (fl.FeatureError, IndexError, KeyError, TypeError):
            out[who] = {'problem': 'items_layout'}
            continue
        rows = [r for r in v['rows'] if r['list'] == 1 and ITEMS.get(r['item'], {}).get('k') in REMOVABLE_KINDS]
        out[who] = {'items': ['%08x' % r['item'] for r in rows], 'count': len(rows),
                    'byKind': dict(Counter(ITEMS[r['item']]['k'] for r in rows))}
    return out


def remove_choice(b, who=None):
    """The remove choice that takes out every shop cosmetic one character (or both, who None) has, read from save b."""
    st = removable_status(b)
    return {'remove': [{'owner': w, 'item': i} for w, info in st.items()
                       if who in (None, w) and 'items' in info for i in info['items']]}


def remove(b, choice):
    """choice: {'remove': [{'owner': 'lucia' | 'jason', 'item': '<8 hex>'}]} -> (new bytes, log). Only hair, make-up, nail
    polish, grillz and tattoos can be removed (REMOVABLE_KINDS); anything else is refused. A row the character doesn't have
    is skipped. Every change is checked against the row it removes before it is written."""
    if not isinstance(choice, dict) or set(choice) - {'remove'} or not isinstance(choice.get('remove', []), list):
        raise fl.FeatureError('bad_request')
    targets = defaultdict(set)
    for e in choice.get('remove') or []:
        if not isinstance(e, dict) or set(e) - {'owner', 'item'} or e.get('owner') not in NTH:
            raise fl.FeatureError('bad_request')
        item = _hex(e.get('item'))
        c = ITEMS.get(item)
        if c is None or c['k'] not in REMOVABLE_KINDS or WHO_CODE[e['owner']] not in c['c']:
            raise fl.FeatureError('not_offered')
        targets[e['owner']].add(item)
    if not any(targets.values()):
        return b, []
    s = fl.Save(b)
    t = s.text(SEC)
    top, invs = guns._inventories(t)
    plans = {}                                                   # who -> (sorted del positions, kind counts)
    for who, want in targets.items():
        inv = invs[NTH[who]]
        v = guns._view(inv, who)
        parents = {r['parent_guid'] for r in v['rows'] if r['parent_guid'] != r['guid']}
        del_pos, removed, del_rows = [], Counter(), []
        for r in v['rows']:
            if r['list'] == 1 and r['item'] in want:
                if r['guid'] in parents:                         # a cosmetic is a leaf; never pull one out from under a child
                    raise fl.FeatureError('items_layout')
                del_pos.append(r['pos'])
                del_rows.append(r)
                removed[ITEMS[r['item']]['k']] += 1
        if del_pos:
            # every ParentGuids entry must still have a row under it after the removal (never orphan the wardrobe
            # container). On a real save its body and clothing rows keep it; refuse rather than leave a damaged save.
            gone = {(r['list'], r['pos']) for r in del_rows}
            still = {r['parent'] for r in v['rows'] if (r['list'], r['pos']) not in gone}
            if len(still) != len(_column(inv[money.K_PARENTS])):
                raise fl.FeatureError('items_layout')
            plans[who] = (sorted(set(del_pos)), removed)
    if not plans:
        return b, []
    t2 = t
    for who in sorted(plans, key=lambda w: -NTH[w]):             # Jason's inventory comes later in the text: it goes first
        t2 = _remove_edit(t2, NTH[who], invs[NTH[who]], plans[who][0])
    top2, invs2 = guns._inventories(t2)
    if len(invs2) != len(invs) or {k: v for k, v in top2.items() if k != K_INVS} != {k: v for k, v in top.items() if k != K_INVS}:
        raise fl.FeatureError('verify_failed')
    log = []
    for i, (a, z) in enumerate(zip(invs, invs2)):
        who = next((w for w, n in NTH.items() if n == i), None)
        if who not in plans:
            if a != z:
                raise fl.FeatureError('verify_failed')
            continue
        del_pos, removed = plans[who]
        _remove_verify(a, z, who, del_pos)
        n_old = len(_column(a[money.K_ITEMS]))
        log.append({'what': 'items', 'label': 'Items removed (%s)' % NAME[who], 'from': '', 'to': sum(removed.values()),
                    'character': who, 'removed': dict(removed), 'rows': len(del_pos), 'items': [n_old, n_old - len(del_pos)]})
    s.set_text(SEC, t2)
    out = s.build()
    if log:
        log[0]['bytes'] = len(out) - len(b)
    return out, log


# ---------------------------------------------------------------- read
def read(b):
    """What each character has of the catalogue, for the page (GET /api/items): per character the catalogue items it
    has anywhere ('have'), its guns with their kits and the parts under their base kits ('guns'), and the numbers the
    page works the size out from ('items', 'parents', 'rows', 'guidDigits')."""
    s = fl.Save(b)
    t = s.text(SEC)
    try:
        _, invs = guns._inventories(t)
    except (fl.FeatureError, ValueError, KeyError, TypeError):
        invs = None
    chars = []
    guid_digits = None
    if invs is not None:
        try:
            high, used, low = _console(invs)
            guid_digits = len(str(_signed((high << 32) | min(low + 1, M32))))
        except (fl.FeatureError, ValueError, KeyError, TypeError):
            guid_digits = None
    for who, name, nth in CHARACTERS:
        c = {'key': who, 'name': name, 'problem': None, 'items': None, 'have': [], 'guns': {}, 'parents': None, 'rows': None}
        try:
            if invs is None or guid_digits is None:
                raise fl.FeatureError('items_layout')
            st = _State(invs[nth], who)
        except fl.FeatureError as e:
            c['problem'] = str(e)
            chars.append(c)
            continue
        inv = invs[nth]
        c['items'] = len(st.view['items'])
        c['parents'] = len(st.view['parents'])
        c['rows'] = {li: len(_column(inv[L][G])) for li, L in enumerate(LISTS, 1) if li in (1, 3, 4)}
        c['have'] = sorted('%08x' % h for h in st.have if h in ITEMS and ITEMS[h]['k'] not in ('weapon_kit',) + PART_KINDS)
        for w, info in st.guns.items():
            c['guns']['%08x' % w] = {'base': info['base'] is not None, 'kitInUse': info['kitInUse'],
                                     'kits': sorted('%08x' % k for k in info['kits'] if k in ITEMS),
                                     'parts': sorted('%08x' % x for x in info['parts'] if x in ITEMS)}
        c['ammoOnly'] = sorted('%08x' % w for w, g in GUNS.items() if g.get('u') and g.get('ammo') and _h(g['ammo'][0]) in st.ammo
                               and w not in st.guns)
        c['containers'] = {'wardrobe': st.wardrobe is not None, 'phone': st.phone is not None}
        pidx = {g: i for i, g in enumerate(st.view['parents'])}
        c['indexDigits'] = {k: len(str(pidx[g])) if g in pidx else len(str(len(pidx)))       # what a new row's parent index takes
                            for k, g in (('wardrobe', st.wardrobe), ('phone', st.phone), ('container', st.view['container']),
                                         ('root', st.view['root']))}
        chars.append(c)
    return {'feature': FEATURE, 'characters': chars, 'guidDigits': guid_digits, 'itemLimit': ITEM_LIMIT, 'itemMax': ITEM_MAX,
            'size': len(b), 'risk': 'experimental'}
