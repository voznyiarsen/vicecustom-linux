# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagemods.py: per car model, the visible mod slots the Garage's mod editor offers (garage.py MODS,
EXPERIMENTAL), each slot's options (part words) with the mod-shop item that goes with each, and the words the model's
own configurations use in that slot (its stock).

    python3 -I tools/gen_garagemods.py <vehicles.json> <liveries.json> <catalog_sp.json> [--check]

vehicles.json and liveries.json are what SixNG (GPL-3.0) reads from the owner's copy of the game (the `vehicles`
command, data.rpf and packs.rpf); catalog_sp.json is the game's own item catalogue (catalog_sp.zmt in the game's data,
converted to JSON on the development machine). They stay on the development machine; only the hashes below come out
of them, as for tools/gen_policevariants.py. Nothing in them is run.
--check  build and compare with engine/garagemods.py; exit 1 when they differ (nothing written)

WHAT A MOD SLOT IS (vehicles.json "mods"): each part with a model names its slot, joaat(<slot suffix>) (joaat('bumper_f')
= e7a4b1f5, 'livery' 805d8f10, ...). The same suffix names the slot the game keeps a bought mod in under the car:
slotid_vmod_<model>_base_<suffix>. Only the slots in SLOTS below (bumpers, spoilers, skirts, bonnet, exhaust, splitter,
diffuser, roof parts, aerials, rims, livery, intakes, grille, bull bars, towing, truck bed, roof lights, skid plate,
snorkel, mirrors, wings) are offered: the body shell, chassis, engine, brakes, interior, tyres, paint and the tracker
are not.

THE OPTIONS OF A SLOT, per model: the parts vehicles.json lists in that slot for the model; for the livery slot also the
parts liveries.json says carry the model's livery stickers (slot 805d8f10: a livery is a part, e.g. the '19 Buffalo's
888559ca, the police livery of its configuration 3); and the items the catalogue sells for exactly that slot of that
model. Left out everywhere: the tracker words (advanced_tracker bcd8a25f, integrated_tracker 3a402c7e), their
vehiclemod items, the non-spawnable marker 41c9fac3 and joaat('null') (3adb3357, the "no part" choice of a part group),
and a word that would fall in two slots of the same model.

THE ITEM OF AN OPTION (the row the game writes under a car for a bought mod): the catalogue's vehicle mod entries
(table 0622eda3) each give an item (e9806307), the part word it fits (6c42f444), its category (7a5c560d, one per slot)
and the inventory slots it may be held in (bb4d7354: slotid_vmod_<model>_base_<suffix>, or d7e2d44a, the slot every
shared part lists: rims, generic liveries, aerials). An option's item is the one entry with its word whose slots hold
that model's slot, else the one entry with its word that lists d7e2d44a; none (0) when there is no such entry or more
than one. The item is joaat('vehiclemod_' + <part name>) wherever the part's name is known (checked below).

STOCK: the option words each of the model's configurations uses in the slot; NULLABLE when at least one configuration
has no word in the slot (the car then shows the body's own part: the stock state a game-written save shows before a
mod is bought, garage.py MODS).

LOOSE: per slot, the words of shared shop items (listed only in d7e2d44a) whose category is that slot's: words a car's
record may hold in that slot without the model's own data naming them (a rim or livery bought from the shared list).
garage.py uses them only to tell which slot a record's word is in (and ITEMS gives their items, to recognise the row).
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garage  # noqa: E402
import money  # noqa: E402

J = money.joaat
M32 = 0xffffffff
OUT = ROOT / 'engine' / 'garagemods.py'
MARKER = 0x41c9fac3
NULL_PART = J('null')                                   # 3adb3357: a part group's "no part" choice
SHARED_SLOT = 0xd7e2d44a                                 # the inventory slot every shared shop item lists
LIVERY_SLOT = J('livery')
DROP_WORDS = {MARKER, NULL_PART, 0} | set(garage.TRACKER_WORDS)
DROP_ITEMS = set(garage.TRACKER_ITEMS)
# the slots offered, in the editor's order, with the label the page shows
SLOTS = (
    ('bumper_f', 'Front bumper'),
    ('bumper_r', 'Rear bumper'),
    ('splitter', 'Splitter'),
    ('skirts', 'Side skirts'),
    ('skirt_splitter', 'Skirt splitter'),
    ('spoiler', 'Spoiler'),
    ('roof_spoiler', 'Roof spoiler'),
    ('diffuser', 'Diffuser'),
    ('bonnet', 'Hood'),
    ('intakes', 'Intakes'),
    ('exhaust', 'Exhaust'),
    ('grill', 'Grille'),
    ('bullbars', 'Bull bar'),
    ('skidplate', 'Skid plate'),
    ('snorkel', 'Snorkel'),
    ('wings', 'Wings'),
    ('wing_mirrors', 'Mirrors'),
    ('roof', 'Roof'),
    ('roof_attachments', 'Roof rack'),
    ('roof_accessories', 'Roof accessories'),
    ('lights_roof', 'Roof lights'),
    ('aerials', 'Aerial'),
    ('aerial_mounts', 'Aerial mount'),
    ('towing', 'Towing'),
    ('truckbed_accessories', 'Truck bed'),
    ('rims', 'Rims'),
    ('livery', 'Livery'),
)
SLOT_OF_HASH = {J(s): s for s, _ in SLOTS}
# names checked: the item is joaat('vehiclemod_' + part name) (game-written saves hold these items under cars)
NAME_CHECKS = (('rim_uni_10_suv_013', 0xede91087), ('impaler6_bumf_01', 0x64b218ac), ('ganado_spoiler_mu_20', 0xbc77d50a),
               ('ganado_bumf_01', 0xfbcf55c8), ('ganado_splitter_01', 0xe6334935), ('brakedisc_std_001', 0x2ab90bcf))


def _h(name):
    """A part as vehicles.json gives it: a resolved name (joaat) or 8 hex digits."""
    if len(name) == 8 and all(c in '0123456789abcdef' for c in name):
        return int(name, 16)
    return J(name)


def load_catalogue(path):
    d = json.load(open(path, encoding='utf-8'))
    ents = {}
    for e in d['0622eda3']['c53812ff']:
        x = e['063fa3f2']
        ents[x['e9806307'] & M32] = {'word': x.get('6c42f444', 0) & M32, 'cat': x.get('7a5c560d', 0) & M32,
                                     'slots': [s['ac2f285c'] & M32 for s in x.get('bb4d7354', [])]}
    return ents


def build(vehicles_path, liveries_path, catalogue_path):
    ents = load_catalogue(catalogue_path)
    for name, item in NAME_CHECKS:
        if J('vehiclemod_' + name) != item or ents.get(item, {}).get('word') != J(name):
            raise SystemExit('the catalogue does not give %s for vehiclemod_%s' % (hex(item), name))
    by_word = defaultdict(list)
    by_slot = defaultdict(list)
    for i, e in ents.items():
        if i in DROP_ITEMS or e['word'] in DROP_WORDS:
            continue
        by_word[e['word']].append(i)
        for s in e['slots']:
            by_slot[s].append(i)
    V = {v['model']: v for v in json.load(open(vehicles_path, encoding='utf-8'))['vehicles'] if v.get('model')}
    L = json.load(open(liveries_path, encoding='utf-8'))['vehicles']
    models = sorted((m for m in garage.MODELS.values() if m['name'] and m['name'] in V), key=lambda m: m['name'])
    # each category's slot, from the items held in a model's own slot
    inv_suffix = {}
    for m in models:
        for s, _ in SLOTS:
            inv_suffix[J('slotid_vmod_%s_base_%s' % (m['name'], s))] = s
    cat_votes = defaultdict(Counter)
    for i, e in ents.items():
        for s in e['slots']:
            if s in inv_suffix:
                cat_votes[e['cat']][inv_suffix[s]] += 1
    # shared-only categories: by the slot vehicles.json gives their words
    word_slot = defaultdict(Counter)
    for v in V.values():
        for md in v.get('mods') or []:
            sl = SLOT_OF_HASH.get(int(md['slot'], 16))
            if sl:
                word_slot[_h(md['name'])][sl] += 1
    for i, e in ents.items():
        if e['slots'] and all(s == SHARED_SLOT for s in e['slots']) and e['word'] in word_slot:
            cat_votes[e['cat']][word_slot[e['word']].most_common(1)[0][0]] += 1
    cat_slot = {c: v.most_common(1)[0][0] for c, v in cat_votes.items() if v and v.most_common(1)[0][1] * 10 >= 9 * sum(v.values())}
    loose = defaultdict(set)
    for i, e in ents.items():
        if i in DROP_ITEMS or e['word'] in DROP_WORDS or e['cat'] not in cat_slot:
            continue
        if e['slots'] and all(s == SHARED_SLOT for s in e['slots']):
            loose[cat_slot[e['cat']]].add(e['word'])

    def item_for(word, inv):
        own = [i for i in by_word.get(word, ()) if inv in ents[i]['slots']]
        if len(own) == 1:
            return own[0]
        if own:
            return 0
        shared = [i for i in by_word.get(word, ()) if SHARED_SLOT in ents[i]['slots']]
        return shared[0] if len(shared) == 1 else 0

    out, items, stats = {}, {}, Counter()
    loose_all = {w: s for s, ws in loose.items() for w in ws}
    for m in models:
        name, v = m['name'], V[m['name']]
        opts = defaultdict(set)
        for md in v.get('mods') or []:
            sl = SLOT_OF_HASH.get(int(md['slot'], 16))
            if sl:
                opts[sl].add(_h(md['name']))
        for b in L.get(name, ()):
            for st in b.get('stickers') or ():
                if st.get('slot') == '%08x' % LIVERY_SLOT and st.get('part'):
                    opts['livery'].add(_h(st['part']))
        for s, _ in SLOTS:
            for i in by_slot.get(J('slotid_vmod_%s_base_%s' % (name, s)), ()):
                opts[s].add(ents[i]['word'])
        for s in opts:
            opts[s] -= DROP_WORDS
        seen = Counter(w for ws in opts.values() for w in ws)
        twice = {w for w, n in seen.items() if n > 1}
        stats['twice'] += len(twice)
        slot_of = {}
        for s, ws in opts.items():
            ws -= twice
            for w in ws:
                slot_of[w] = s
        configs = [[_h(p) for p in c.get('parts') or ()] for c in v.get('configurations') or ()]
        entry = {}
        for s, _ in SLOTS:
            ws = opts.get(s)
            if not ws:
                continue
            inv = J('slotid_vmod_%s_base_%s' % (name, s))
            listed = []
            for w in sorted(ws):
                it = item_for(w, inv)
                listed.append((w, it))
                stats['with_item' if it else 'word_only'] += 1
                if it:
                    if items.get(w, it) != it:
                        raise SystemExit('word %08x has two items' % w)
                    items[w] = it
            in_slot = [[p for p in c if slot_of.get(p, loose_all.get(p)) == s and p not in DROP_WORDS] for c in configs]
            stock = sorted({p for c in in_slot for p in c if p in ws})
            nullable = bool(configs) and any(not c for c in in_slot)
            entry[s] = ([w for w, _ in listed], stock, nullable)
        if entry:
            out[m['hash']] = entry
            stats['models'] += 1
            stats['slots'] += len(entry)
            stats['options'] += sum(len(x[0]) for x in entry.values())
    for s, ws in loose.items():                         # a shared part's item too, so a bought one is recognised
        for w in ws:
            it = item_for(w, SHARED_SLOT)
            if it and items.setdefault(w, it) != it:
                raise SystemExit('word %08x has two items' % w)
    return out, items, {s: sorted(ws) for s, ws in loose.items()}, stats


def _hexs(ws):
    return ''.join('%08x' % w for w in ws)


def render(mods, items, loose, stats):
    L = []
    w = L.append
    w('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.')
    w('# Generated by tools/gen_garagemods.py from the game\'s own vehicle data and item catalogue; do not edit by hand.')
    w('"""The mod slots of the Garage\'s mod editor (garage.py MODS; EXPERIMENTAL, not tested on a PS5). Data only: what')
    w('each table holds and where it comes from is in tools/gen_garagemods.py.')
    w('')
    w('SLOTS: (suffix, label), the editor\'s order; a slot is joaat(<suffix>) in the game\'s vehicle data and a bought mod')
    w('of it is held under the car at slotid_vmod_<model>_base_<suffix>.')
    w('MODS: {model hash: {suffix: (options, stock, nullable)}}: options and stock are strings of 8-hex part words (the')
    w('words a car\'s record holds), nullable whether a configuration of the model has no word there (the stock state).')
    w('ITEMS: 16-hex pairs (part word, item): the mod-shop item of a part, the row the game writes for it under the car.')
    w('A word without one is written without a row (as a configuration\'s part is).')
    w('LOOSE: {suffix: words}: shared shop parts of that slot (rims, liveries, aerials) a record may hold.')
    w('%d models, %d slots, %d options (%d with an item, %d without)."""' % (
        stats['models'], stats['slots'], stats['options'], stats['with_item'], stats['word_only']))
    w('')
    w('SLOTS = (')
    for s, lab in SLOTS:
        w('    (%r, %r),' % (s, lab))
    w(')')
    w('MODS = {')
    for mh in sorted(mods):
        w('    0x%08x: {' % mh)
        for s, (opts, stock, nullable) in mods[mh].items():
            w('        %r: (%r, %r, %s),' % (s, _hexs(opts), _hexs(stock), nullable))
        w('    },')
    w('}')
    pairs = ''.join('%08x%08x' % kv for kv in sorted(items.items()))
    w('ITEMS = (')
    for k in range(0, len(pairs), 112):
        w('    %r' % pairs[k:k + 112])
    w(')')
    w('LOOSE = {')
    for s in sorted(loose):
        x = _hexs(loose[s])
        w('    %r: (' % s)
        for k in range(0, len(x), 112):
            w('        %r' % x[k:k + 112])
        w('    ),')
    w('}')
    w('')
    w('')
    w('def words(x):')
    w('    """The words of a hex string of MODS or LOOSE."""')
    w('    return tuple(int(x[k:k + 8], 16) for k in range(0, len(x), 8))')
    w('')
    w('')
    w('ITEM = {int(ITEMS[k:k + 8], 16): int(ITEMS[k + 8:k + 16], 16) for k in range(0, len(ITEMS), 16)}')
    w('LOOSE_SLOT = {wd: s for s, x in LOOSE.items() for wd in words(x)}')
    w('LABELS = dict(SLOTS)')
    w('')
    w('')
    w('def slots(mh):')
    w('    """{suffix: {"options": (word, ...), "stock": (word, ...), "nullable": bool}} of a model, in SLOTS order; {} for')
    w('    a model without mod slots."""')
    w('    m = MODS.get(mh) or {}')
    w('    return {s: {"options": words(m[s][0]), "stock": words(m[s][1]), "nullable": m[s][2]} for s, _ in SLOTS if s in m}')
    return '\n'.join(L) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 3:
        raise SystemExit(__doc__)
    mods, items, loose, stats = build(*args)
    text = render(mods, items, loose, stats)
    if '--check' in argv:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    print(dict(stats), 'loose', {s: len(x) for s, x in loose.items()}, '%d bytes' % len(text))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
