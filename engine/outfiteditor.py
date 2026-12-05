# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Custom Outfit Editor (Save Garage feature module, the Wardrobe and gear section's "Outfit editor" part,
experimental): read what each character wears and holds in its 11 saved-outfit slots, and rewrite one or more of those
slots with a chosen list of garments, a name label and the flag.

WHAT A SAVED OUTFIT IS (outfits.py's docstring has the full layout; docs/outfit-notes.md the evidence)
  One SavedOutfits record a slot: {"$key": slot, IncludedKits [{KitName: garment, StateName: state}], KitPedDefinitions
  [], WardrobeName {label}, flag (a small number)}. The editor only ever writes that exact shape (outfits.record_text), into one of
  the 11 outfit slots (outfitdata.OUTFIT_SLOTS), never the game's 20 own slots, never the outfit being worn, never
  ActiveOutfitSlot / PreferredActiveOutfitSlot.

WHAT IS EDITABLE, AND WHAT COUNTS AS EVIDENCE
  * A garment is accepted when this character can have it: an item-catalogue wardrobe item (list 4) for this character,
    or a garment the game itself wrote into one of this character's 31 records in this save, or into a bundled outfit
    for this character (outfitdata). Anything else is 'unverified_garment', never written: a hash nothing shows the game
    writing is a value the game never wrote, and one piece the game rejects hides the whole outfit (below). A catalogue
    item for the other character is 'not_compatible' (never written).
  * Garments a PS5 showed hiding a whole saved outfit for that character (equip.HIDES) are 'hides_outfit', never written.
  * Two garments at one wardrobe slot are 'slot_clash', never written: in the owner's 23 game-written saves (dev_scratch,
    backups, research_scratch/leonida, timestamps, ps5test-145) none of the 1,431 records (outfit and game slots, 6,204
    kits) and none of the 34 bundled outfits has two garments at one slot, and on a PS5 two lower-body pieces in one
    saved outfit hid it. A garment's slot is its wardrobe row's in this save, else the catalogue's; costume pieces with
    neither are not compared.
  * A garment's StateName must be one this garment has somewhere in that evidence; a garment never seen worn gets
    equip.state_for's answer (BASE only where every garment seen at its slot is BASE). Otherwise 'unknown_state'. A
    StateName no record of this save, no bundled outfit and no known word (equip.STATES) has at all is 'bad_state',
    never written (a value the game never wrote).
  * A garment and state in PS5_SEEN, worn in a saved outfit on a PS5, are accepted for that character as well.
  * The name (WardrobeName) is a hash of a game text label, not free text: it must be a label this character's records
    already use, a bundled outfit's label, or the game's generic "Outfit" (0xcbe62f7c). A mission's text key the game
    has a title for (gamelabels.OWNER_LABELS, the kind of label the nine 'leonida' outfits carry, shown by name on a PS5)
    is 'unknown_label'; any other hash is 'bad_label', never written. A record
    with garments must have a name (no game-written save shows one without); one without garments may (game-written saves
    hold such records, outfits.py), and no name and no garments is the empty record.
  * The flag ($0xd690d968, meaning unknown: 0 mostly, 1 in two bundled outfits, 2-3 reported) may be non-zero only where the
    slot already has that value or the whole record is an exact copy of a record this character has in the save or a
    bundled outfit; otherwise 'unverified_flag', never written (the owner's game-written saves hold only 0, the bundled
    outfits 0 and 1; 2 and 3 are reported from a contributor's saves). 0-999 (outfits.RECORD's range); anything else is
    bad_request.
  ALLOWING GARMENTS THE GAME HASN'T WRITTEN FOR THIS CHARACTER (1.51.0, per outfit, experimental)
  A slot's target may carry 'allowUnwritten': true (the page's "Allow garments the game hasn't written for this
  character (experimental)", asked for by a player who dresses Lucia in another character's clothes with a PC mod menu,
  where the game hides or drops them on reload). For that slot only, a garment that would be 'unverified_garment' (no
  catalogue item for this character, never written for this character in this save or a bundled outfit) is written,
  as 'unwritten_garment' in the check and the log; its StateName must still be one the game writes (bad_state
  otherwise), and the unknown_state such a garment always gets is covered by the same override. Still refused, override
  or not: equip.HIDES for either character ('hides_outfit': a piece a PS5 showed hiding a whole outfit),
  garmentdrops.DROPPED ('garment_dropped': the 934 garments the owner's PS5 dropped after a load,
  research_scratch/leonida/notes/garments-rejected.json), a catalogue item for the other character ('not_compatible':
  the other body), two garments at one slot and every other check above. The game may hide the whole outfit or drop
  the piece when the save loads: that is what the player saw on PC, and the page says so next to the switch.
  acknowledgeUnverified lets unknown_state and unknown_label through (a word or a title the game uses, on a garment or
  outfit it wasn't seen on), and the preview says so; everything else above, bad shapes and layout problems are never
  let through.

WHAT IT CHANGES
  The garments the records will hold that are catalogue wardrobe items the character lacks are added to its wardrobe
  first (items.apply, as outfits.py does: an outfit can't hold a garment the character doesn't own and keep it). Then
  each changed record's text is replaced by the new record's in place, nothing re-serialised, and the section is re-parsed
  and compared with the original with exactly those records replaced (outfits._verify). Setting a slot to what it
  already holds writes nothing; so the same edit again changes nothing.

REFUSED (FeatureError, nothing written)
  outfits_layout (with .detail), bad_request, bad_hash, bad_state, bad_label, hides_outfit, slot_clash, not_offered (not an outfit slot), slot_worn (the slot is the
  character's ActiveOutfitSlot: the game usually wears a copy in its own slot, but can wear a saved outfit directly, as
  Lucia's "Crime Wave" in game-written saves; the outfit being worn is never rewritten), not_compatible, too_many_kits,
  unnamed_outfit, unverified_garment (unless the slot allows it), garment_dropped, unverified_flag, unknown_state, unknown_label (the last two unless acknowledged),
  bad_export (an import that isn't this editor's export), items.apply's refusals, verify_failed.
"""
import json

import equip
import featurelib as fl
import gamelabels
import garmentdrops
import garmentnames
import items
import money
import outfitdata as D
import outfits as O

FEATURE = 'outfit_editor'
SEC = O.SEC
WHO = ('lucia', 'jason')
GENERIC = 0xcbe62f7c                                            # the game's "Outfit": the name of an outfit a player saves
BASE = equip.BASE
# the most garments one record may hold (pull request #115: 32 refused another editor's 48 and 49 garment presets). In
# the game-written saves on hand the 11 outfit slots hold at most 19 garments; the game's own slots, the same record
# shape in the same list, hold up to 56 in saves players sent and 64 in one third-party save (none holds 68). 60 stays
# within what the game writes in that list. Tested on the owner's PS5 (5 Dec 2026): records of 42 (Lucia) and 60
# (Jason) garments the game wrote in its own slot 3db5f65a of a game-written 100% save, copied into an empty outfit slot
# each, were listed and could be worn. The game listed them under its own name for them (Nudist), not "Outfit".
MAX_KITS = 60
EXPORT_FORMAT, EXPORT_VERSION = 'save-garage-outfit', 1
ENTRY = dict(O.ENTRIES)
BUNDLED_LABELS = {}
for _o in D.OUTFITS:
    if _o['name']:
        BUNDLED_LABELS.setdefault(int(_o['label'], 16), _o['name'])
BUNDLED = {w: [o for o in D.OUTFITS if o['who'] == w] for w in WHO}
# garment and StateName pairs seen in a saved outfit on marczukmichal's PS5 (issue #104), kept by the game after a save and load (3 Dec 2026), that the
# bundled outfits don't have: a tucked long-sleeved top and T-shirt, the black surgical mask, black tactical and sports gloves
PS5_SEEN = {'jason': {(0xf8511dd0, 0x7374b376), (0xfbb41b17, 0xcf0f312f), (0x6fa0a94b, 0x44e21c90), (0x7b3dc03d, 0x44e21c90),
                      (0xbe0ca13f, 0x44e21c90)}, 'lucia': set()}
ACK_CODES = ('unknown_state', 'unknown_label')
ALLOWED_CODES = ('unwritten_garment',)                  # written because the slot's target allows it (allowUnwritten)
HARD_CODES = ('not_compatible', 'hides_outfit', 'bad_state', 'unverified_garment', 'garment_dropped')   # one garment's, never written
HIDES_ANY = frozenset(g for v in equip.HIDES.values() for g in v)


def _hex(v):
    return '%08x' % v


def _entry(doc, who):
    return next(e for e in doc[fl.CODE][fl.key(SEC)][O.K_PLAYERS] if e.get('$key') == '0x%08x' % ENTRY[who])


def _recs(entry):
    """{slot int: (kits [(garment, state)], label, flag)} of an entry's 31 records."""
    out = {}
    for r in entry[O.K_OUTFITS]:
        out[int(r['$key'], 16)] = ([(int(k[equip.K_KIT]['$data'], 16), int(k[equip.K_STATE]['$data'], 16)) for k in r[equip.K_KITS]],
                                   int(r['$0xce95106e']['$data'], 16), r['$0xd690d968'])
    return out


class _Evidence:
    """What this save (and the bundled outfits) show for one character: each garment's states, the labels in use, the
    records that exist, the wardrobe rows."""

    def __init__(self, t, inv_txt, who):
        self.who = who
        self.t = t
        doc = json.loads(t)
        self.entry = _entry(doc, who)
        self.recs = _recs(self.entry)
        self.states = {}
        self.whole = set()                                      # exact (kits, label, flag) records the game or a bundle has
        for slot, (kits, label, flag) in self.recs.items():
            for g, s in kits:
                self.states.setdefault(g, set()).add(s)
            self.whole.add((tuple(kits), label, flag))
        for o in BUNDLED[who]:
            kits = [(int(g, 16), int(s, 16)) for g, s in o['kits']]
            for g, s in kits:
                self.states.setdefault(g, set()).add(s)
            self.whole.add((tuple(kits), int(o['label'], 16), o['flag']))
        # every StateName the game is known to write: the known words, and each state of this character's records, its
        # bundled outfits and the PS5 pairs. A state outside it is bad_state (never written)
        self.known_states = set(equip.STATES) | {x for v in self.states.values() for x in v} | {st for _, st in PS5_SEEN[who]}
        self.labels = {GENERIC: 'Outfit'}
        for lab, name in BUNDLED_LABELS.items():
            self.labels.setdefault(lab, name)
        for slot, (kits, label, flag) in self.recs.items():
            if label:
                self.labels.setdefault(label, None)
        try:
            self.rows = equip._wardrobes(inv_txt).get(who, (None, []))[1]
            self.inv_ok = who in equip._wardrobes(inv_txt)
        except fl.FeatureError:
            self.rows, self.inv_ok = [], False
        self.rowmap = equip._row_slots(self.rows)
        self.owned = {i for i, _, _ in self.rows}
        self.worn = {i for i, _, f in self.rows if f}

    def catalog(self, g):
        """'mine' (a catalogue wardrobe item for this character), 'other' (for the other one) or None."""
        e = items.ITEMS.get(g)
        if not e or e['l'] != 4:
            return None
        return 'mine' if items.WHO_CODE[self.who] in e['c'] else 'other'

    def garment(self, g, s, allow=False):
        """[problem codes] for one garment in an outfit of this character. allow: the slot's allowUnwritten (module
        docstring): an unverified garment becomes 'unwritten_garment', unless a PS5 showed it hiding an outfit or
        dropped it."""
        if g in equip.HIDES.get(self.who, {}):          # never written (equip.HIDES)
            return ['hides_outfit']
        if s not in self.known_states:
            return ['bad_state']
        if (g, s) in PS5_SEEN[self.who]:
            return []
        cat = self.catalog(g)
        seen = self.states.get(g)
        if cat == 'other' and not seen:
            return ['not_compatible']
        out = []
        if cat is None and not seen:
            if not allow:
                return ['unverified_garment']
            if g in HIDES_ANY:
                return ['hides_outfit']
            if g in garmentdrops.DROPPED:
                return ['garment_dropped']
            return ['unwritten_garment']                # its state: only bad_state above, the override covers the rest
        if seen:
            if s not in seen:
                out.append('unknown_state')
        else:
            slot = equip._kit_slot(g, self.rowmap)
            st = None
            if slot is not None:
                st, _ = equip.state_for(self.t, self.who, g, slot, self.rowmap)
            if st != s:
                out.append('unknown_state')
        return out

    def component(self, g, s):
        """A garment as the page shows it: 'name' the game text or internal name where one is known (the catalogue's,
        else outfitdata.NAMES, else equip.EXTRA_NAMES: a catalogue row without a name falls through to them), 'label'
        and 'labelParts' its readable name (garmentnames: display only, never read by garment() or the checks)."""
        e = items.ITEMS.get(g) or {}
        slot = equip._kit_slot(g, self.rowmap)
        return {'id': _hex(g), 'state': _hex(s), 'name': e.get('t') or e.get('n') or D.NAMES.get(_hex(g)) or equip.EXTRA_NAMES.get(g),
                'label': garmentnames.label(g), 'labelParts': garmentnames.parts(g),
                'slot': _hex(slot) if slot else None, 'slotName': equip.SLOT_NAME.get(slot) if slot else None,
                'cat': e['cat'] if e else None, 'catalog': self.catalog(g), 'owned': (g in self.owned) if self.inv_ok else None,
                'worn': (g in self.worn) if self.inv_ok else None, 'seen': g in self.states}

    def shown(self):
        """{garment: [the StateNames it has somewhere in the evidence]}, hex."""
        out = {g: set(s) for g, s in self.states.items()}
        for g, s in PS5_SEEN[self.who]:
            out.setdefault(g, set()).add(s)
        return {_hex(g): sorted(map(_hex, s)) for g, s in sorted(out.items())}


# ---------------------------------------------------------------- read
def _take_off(t, ev, who, worn_elsewhere):
    """The also-worn items (hex) equip.apply takes off with takeOffKept (the page's "Take off"): catalogue clothing for
    this character, not the vest, whose wardrobe row at its own catalogue slot is flagged worn while the outfit worn
    doesn't hold it. Anything else (an item the catalogue doesn't know, the vest, a row at another slot) has no button,
    and equip.apply refuses it anyway. [] when the outfit worn can't be read the way equip.py reads it."""
    try:
        in_kits = {k for k, _ in equip._active(t, who)[1]}
    except fl.FeatureError:
        return []
    out = []
    for x in worn_elsewhere:
        h = int(x, 16)
        r = equip.resolve(h)
        if not r['known'] or r['kind'] == 'vest' or who not in r['who'] or h in in_kits:
            continue
        slot = int(r['slot'], 16)
        if any(i == h and sl == slot and f for i, sl, f in ev.rows):
            out.append(x)
    return out


def read(b):
    """For the page (GET /api/outfit-editor): per character the outfit it has on ('current': its slot, the preferred
    slot, its garments, the wardrobe rows flagged worn that aren't among them, which the game keeps elsewhere, and
    'takeOff', those of them equip.py can take off), its 11
    outfit slots in the game's order (garments, label and its name where known, flag, empty, 'listed': False for
    outfits.HIDDEN, the slot the game's wardrobe doesn't list), the labels it may use,
    the StateNames the page offers (every one seen for this character and every one with a known word), 'shown' (each
    garment's StateNames in the evidence), and 'problem'/'problemDetail' when PlayerSavedOutfits can't be edited."""
    s = fl.Save(b)
    try:
        t = s.text(SEC)
    except money.SaveError:
        t = None
    inv = s.text(money.SEC_INV)
    problem = detail = None
    try:
        if t is None:
            raise O._bad('the PlayerAppearance section (9653b39d) is missing from this save')
        O._layout(t)
    except fl.FeatureError as e:
        problem, detail = 'outfits_layout', getattr(e, 'detail', None)
    chars = []
    for who in WHO:
        c = {'key': who, 'problem': problem, 'problemDetail': detail, 'current': None, 'slots': [], 'labels': [], 'states': [], 'shown': {}}
        if t is None:
            chars.append(c)
            continue
        try:
            ev = _Evidence(t, inv, who)
        except (KeyError, ValueError, TypeError, StopIteration, IndexError):
            c['problem'] = c['problem'] or 'outfits_layout'
            chars.append(c)
            continue
        act = int(ev.entry[equip.K_ACTIVE]['$data'], 16)
        pref = int(ev.entry['$0x8272bc03']['$data'], 16)
        kits = ev.recs.get(act, ([], 0, 0))[0]
        c['current'] = {'slot': _hex(act), 'preferred': _hex(pref), 'kits': [ev.component(g, st) for g, st in kits],
                        'wornElsewhere': [_hex(i) for i, _, f in ev.rows if f and i not in {g for g, _ in kits}]}
        c['current']['takeOff'] = _take_off(t, ev, who, c['current']['wornElsewhere'])
        for slot in O.SLOTS:
            if slot not in O.OUTFIT_SLOTS:
                continue
            k, label, flag = ev.recs[slot]
            c['slots'].append({'slot': _hex(slot), 'empty': not k and not label and not flag, 'label': _hex(label),
                               'labelName': ev.labels.get(label) if label else None, 'flag': flag,
                               'kits': [ev.component(g, st) for g, st in k], 'listed': slot != O.HIDDEN})
        c['labels'] = [{'hash': _hex(h), 'name': n} for h, n in sorted(ev.labels.items(), key=lambda x: (x[1] is None, x[1] or '', x[0]))]
        seen = {s for x in ev.states.values() for s in x} | set(equip.STATES)
        c['states'] = [{'hash': _hex(s), 'name': equip.STATES.get(s)} for s in sorted(seen, key=lambda s: (s != BASE, equip.STATES.get(s) or '~', s))]
        c['shown'] = ev.shown()
        chars.append(c)
    return {'feature': FEATURE, 'characters': chars, 'maxKits': MAX_KITS, 'generic': _hex(GENERIC), 'risk': 'experimental'}


# ---------------------------------------------------------------- export / import
def export(b, who, slot):
    """One outfit slot as this editor's JSON export (import takes it back, here or in another save)."""
    if who not in WHO:
        raise fl.FeatureError('bad_request')
    si = equip.parse_hash(slot)
    if si not in O.OUTFIT_SLOTS:
        raise fl.FeatureError('not_offered')
    t = fl.Save(b).text(SEC)
    O._layout(t)
    kits, label, flag = _recs(_entry(json.loads(t), who))[si]
    return {'format': EXPORT_FORMAT, 'version': EXPORT_VERSION, 'character': who, 'slot': _hex(si), 'label': _hex(label),
            'labelName': BUNDLED_LABELS.get(label) or ('Outfit' if label == GENERIC else None), 'flag': flag,
            'kits': [[_hex(g), _hex(s)] for g, s in kits]}


def from_export(obj):
    """An export -> (character, slot hex, target), bad_export when it isn't one. The target still goes through every
    check of apply (the garments, states, label and flag against the save it is imported into)."""
    if not isinstance(obj, dict) or obj.get('format') != EXPORT_FORMAT or obj.get('version') != EXPORT_VERSION:
        raise fl.FeatureError('bad_export')
    who, slot, kits = obj.get('character'), obj.get('slot'), obj.get('kits')
    if who not in WHO or not isinstance(slot, str) or not isinstance(kits, list):
        raise fl.FeatureError('bad_export')
    try:
        target = _target({'kits': kits, 'label': obj.get('label'), 'flag': obj.get('flag')})
        si = equip.parse_hash(slot)
    except fl.FeatureError as e:
        raise fl.FeatureError('bad_export') from e
    return who, _hex(si), {'kits': [[_hex(g), _hex(s)] for g, s in target[0]], 'label': _hex(target[1]), 'flag': target[2]}


# ---------------------------------------------------------------- apply
def _target(x):
    """A slot's target {'kits': [[garment, state]], 'label': hex, 'flag': 0-999, 'allowUnwritten': bool (optional)} |
    None (empty) -> (kits, label, flag). allowUnwritten is read by _allowed."""
    if x is None:
        return (), 0, 0
    if not isinstance(x, dict) or set(x) - {'kits', 'label', 'flag', 'allowUnwritten'}:
        raise fl.FeatureError('bad_request')
    if not isinstance(x.get('allowUnwritten', False), bool):
        raise fl.FeatureError('bad_request')
    kits = x.get('kits', [])
    if not isinstance(kits, list):
        raise fl.FeatureError('bad_request')
    if len(kits) > MAX_KITS:
        raise fl.FeatureError('too_many_kits')
    out = []
    for k in kits:
        if not isinstance(k, (list, tuple)) or len(k) != 2:
            raise fl.FeatureError('bad_request')
        out.append((equip.parse_hash(k[0]), equip.parse_hash(k[1])))
    if len({g for g, _ in out}) != len(out):
        raise fl.FeatureError('bad_request')                    # one garment once
    label = x.get('label', '0')
    label = 0 if label in (0, '0', '00000000', '0x00000000', None) else equip.parse_hash(label)
    flag = x.get('flag', 0)
    if not isinstance(flag, int) or isinstance(flag, bool) or not 0 <= flag <= 999:
        raise fl.FeatureError('bad_request')
    if out and not label:
        raise fl.FeatureError('unnamed_outfit')
    if not out and flag:
        raise fl.FeatureError('bad_request')                    # a record without garments never has the flag (outfits._layout)
    return tuple(out), label, flag


def _norm(edit):
    """{who: {'slots': {slot hex: target | None}, 'acknowledgeUnverified': bool}} -> {who: ({slot int: target}, ack)}."""
    if not isinstance(edit, dict) or set(edit) - set(WHO):
        raise fl.FeatureError('bad_request')
    out = {}
    for who in WHO:
        c = edit.get(who)
        if c is None:
            continue
        if not isinstance(c, dict) or set(c) - {'slots', 'acknowledgeUnverified'} or not isinstance(c.get('slots', {}), dict):
            raise fl.FeatureError('bad_request')
        ack = c.get('acknowledgeUnverified', False)
        if not isinstance(ack, bool):
            raise fl.FeatureError('bad_request')
        slots = {}
        for sk, x in c.get('slots', {}).items():
            si = equip.parse_hash(sk) if isinstance(sk, str) else None
            if si is None:
                raise fl.FeatureError('bad_request')
            if si not in O.OUTFIT_SLOTS:
                raise fl.FeatureError('not_offered')
            slots[si] = _target(x)
        if slots:
            out[who] = (slots, ack)
    return out


def _allowed(edit):
    """{who: {slot int}} of the slots whose target has 'allowUnwritten': true (after _norm has checked the shapes)."""
    out = {}
    for who, c in (edit or {}).items():
        for sk, x in ((c or {}).get('slots') or {}).items():
            if isinstance(x, dict) and x.get('allowUnwritten') is True and (x.get('kits') or []):
                out.setdefault(who, set()).add(equip.parse_hash(sk))
    return out


def check(b, edit):
    """Every slot's problems, nothing written: {who: {slot hex: [codes]}} (an empty list: fine). Raises for what can
    never be written (bad shapes, layout, not_compatible, hides_outfit, unverified_garment, bad_state, slot_clash,
    bad_label, unverified_flag, garment_dropped): only ACK_CODES, and ALLOWED_CODES in a slot that allows them, are ever
    left in the lists."""
    plan = _norm(edit)
    allowed = _allowed(edit)
    s = fl.Save(b)
    t = s.text(SEC)
    O._layout(t)
    inv = s.text(money.SEC_INV)
    out = {}
    for who, (slots, ack) in plan.items():
        ev = _Evidence(t, inv, who)
        worn = equip.parse_hash(ev.entry[O.ENTRY_KEYS[2]]['$data'])         # ActiveOutfitSlot ($0x6a7e136d)
        res = {}
        for si, (kits, label, flag) in slots.items():
            if si == worn:
                raise fl.FeatureError('slot_worn')
            probs = []
            for g, st in kits:
                p = ev.garment(g, st, si in allowed.get(who, ()))
                for hard in HARD_CODES:
                    if hard in p:
                        raise fl.FeatureError(hard)
                probs += [x for x in p if x not in probs]
            at = [equip._kit_slot(g, ev.rowmap) for g, _ in kits]                # one garment a wardrobe slot (docstring)
            at = [x for x in at if x is not None]
            if len(at) != len(set(at)):
                raise fl.FeatureError('slot_clash')
            if label and label not in ev.labels:
                if label not in gamelabels.OWNER_LABELS:
                    raise fl.FeatureError('bad_label')
                probs.append('unknown_label')
            if flag and ev.recs[si][2] != flag and (tuple(kits), label, flag) not in ev.whole:
                raise fl.FeatureError('unverified_flag')
            res[_hex(si)] = probs
        out[who] = res
    return out


def apply(b, edit):
    """-> (new bytes, log). See the module docstring. Clears and edits alike are 'set this slot to this record'."""
    plan = _norm(edit)
    if not plan:
        return b, []
    problems = check(b, edit)
    for who, (slots, ack) in plan.items():
        for sk, probs in problems[who].items():
            acks = [p for p in probs if p not in ALLOWED_CODES]
            if acks and not ack:
                raise fl.FeatureError(acks[0])
    s0 = fl.Save(b)
    t0 = s0.text(SEC)
    spans0 = O._layout(t0)
    writes = {}
    for who, (slots, ack) in plan.items():
        for si, (kits, label, flag) in slots.items():
            rec = O.record_text(si, kits, label, flag)
            if t0[spans0[who][si][0]:spans0[who][si][1]] != rec:
                writes.setdefault(who, {})[si] = rec
    if not writes:
        return b, []
    # 1. catalogue wardrobe items the new records hold that the character lacks, through the Wardrobe's own add path
    log, b1 = [], b
    add = []
    inv = s0.text(money.SEC_INV)
    for who in WHO:
        if who not in writes:
            continue
        ev = _Evidence(t0, inv, who)
        want = []
        for si in writes[who]:
            for g, _ in plan[who][0][si][0]:
                if ev.catalog(g) == 'mine' and g not in want:
                    want.append(g)
        if want and not ev.inv_ok:
            raise fl.FeatureError('items_layout')
        add += [{'owner': who, 'item': _hex(g)} for g in want if g not in ev.owned]
    if add:
        b1, ilog = items.apply(b, {'add': add})
        for x in ilog:
            # not the unlock line weaponunlocks.after_edit adds (owned garments raised from state 0, no character):
            # 1.50.0 relabelled it too and failed with a KeyError, which reached the page as save_bad_request
            # (S1N1S73R, "the edit didn't match this save", 38 changes on a VCIA Takedown save), as outfits.py already knew
            if x.get('what') == 'items' and x.get('character') in O.NAME:
                x['label'] = 'Items added for edited outfits (%s)' % O.NAME[x['character']]
        log += ilog
    # 2. the records, last first, then re-parsed and compared with the original
    s = fl.Save(b1)
    t = s.text(SEC)
    if t != t0:
        raise fl.FeatureError('verify_failed')
    spans = O._layout(t)
    t2 = t
    for a, z, new in sorted((spans[who][si] + (rec,) for who, w in writes.items() for si, rec in w.items()), key=lambda x: -x[0]):
        t2 = t2[:a] + new + t2[z:]
    O._verify(t, t2, writes)
    s.set_text(SEC, t2)
    out = s.build()
    old = {who: _recs(_entry(json.loads(t), who)) for who in writes}
    for who in WHO:
        for si, rec in sorted(writes.get(who, {}).items()):
            k, label, flag = plan[who][0][si]
            ok, olabel, _ = old[who][si]
            what = 'cleared' if not k and not label else 'set' if not ok and not olabel else 'edited'
            log.append({'what': 'outfits', 'label': 'Outfit slot %s %s (%s)' % (_hex(si), what, O.NAME[who]),
                        'from': len(ok), 'to': len(k), 'character': who, 'slot': _hex(si), 'garments': len(k),
                        'unverified': problems[who][_hex(si)]})
    return out, log
