# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Adds the wardrobe pieces Save Garage takes from the game's own outfit data: ready-made saved outfits (outfitdata
OUTFITS rows, src 'game') and wardrobe items (itemcatalog ITEMS rows, tag 'gamedata', with the TAGS entry).

    python3 -I tools/gen_gamewardrobe.py <peds dir> [--check]

<peds dir> holds what SixNG (GPL-3.0) reads from the owner's copy of the game (pack wardrobe resources of the two
player characters, player_story000_00 = Lucia, fr1, and player_story000_01 = Jason, mr1); it stays on the development
machine and only the values below come out of it:
  lucia_variations.json, jason_variations.json  `sixng ped-variations <resource>`: the game's wardrobe outfits, each
                 an id and its items, every item with the state (StateName) the game wears it in;
  player_story000_0N.look.json                    `sixng ped-look`: the same outfits as a ped look, each part with its
                 slot and the layer it is drawn on;
  player_story000_0N/parts.json                   `sixng ped-parts`: every part, its kind (clothing, accessory, hair,
                 body) and the outfits it is in.
--check  build and compare with engine/outfitdata.py and engine/itemcatalog.py; exit 1 when they differ (nothing written)

Run it again after any regeneration of outfitdata.py or itemcatalog.py: it takes out its own rows (src 'game', tag
'gamedata') and puts them back from OUTFITS and ITEMS below, and rewrites its paragraph of each module's docstring.

WHAT A GAME OUTFIT GIVES (the checks)
  The outfit is looked up by its id in the character's wardrobe variations (the game's wardrobe definition, the record a
  saved outfit copies: Lucia's PS5-tested Mall Rats is variation 487d0965's kits, state for state, less a hair colour
  item). Its kits are the variation's garments in its order, each with the variation's state: an item whose part is
  clothing or an accessory (parts.json), and not hair, a hair colour, body hair, nails or a body part (BODY_SLOTS, and
  every item on the appearance layer c31870ed). Each must also be in the ped look of the same outfit. The other items
  (hair, its colour, the body) are left out, as in every bundled outfit's record but those that carry the hair.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import featurelib as fl  # noqa: E402
import gamelabels  # noqa: E402

OUTFITDATA = ROOT / 'engine' / 'outfitdata.py'
CATALOG = ROOT / 'engine' / 'itemcatalog.py'
MODEL = {'lucia': 'player_story000_00', 'jason': 'player_story000_01'}
VARIATIONS = {'lucia': 'lucia_variations.json', 'jason': 'jason_variations.json'}
APPEARANCE_LAYER = 'c31870ed'        # hair colour and look settings: never a garment
BODY_SLOTS = re.compile(r'^(hair|brows|lashes|eyes|head|teeth|beard|body .*|.*hair.*|fingernails.*|toenails.*|legacy.*)$')
BASE = '44e21c90'
MARK_OUTFITS = 'GAME OUTFITS:'
MARK_ITEMS = 'GAME DATA ITEMS:'

# ready-made outfits from the game's own wardrobe definition: (id, who, game outfit id, its index in the ped look, label,
# variant, slot, notes, tested). The label must be one the game shows (gamelabels.OWNER_LABELS or outfitdata.SHOWN_LABELS).
# tested: confirmed on a PS5 (listed under Saved Outfits and wearable).
OUTFITS = (
    # Lucia's bunny pyjamas: her outfit 217 (fe59f3f4), the T-shirt 0db60faf and shorts eb09bc87 with the socks, the
    # chain bracelet and the hoop earrings. Labelled as the four hidden builds were (Overnight Charges, the label of the
    # game's preset outfit captured with the Leonida mod menu); docs/outfit-notes.md says what is different. Tested on
    # the owner's PS5 (5 Dec 2026, the 1.50.0 build): listed as Overnight Charges and wearable.
    ('l-bunny-pyjamas-game', 'lucia', 'fe59f3f4', 217, 'e5de4b4d', 'bunny_pyjamas', 'e251a9c6',
     ['Built from the game’s own outfit, without the hair'], True),
    # Lucia's light blue crop top from Chapter 1 (1.52.0, presidentsdaughter: "this blue top she got from Andy in
    # chapter 1", unrecognised before): her outfits 6 (93b26265, with the light jeans 0e60a265) and 127 (f9f1502a, with
    # denim shorts), both with the prison ankle monitor 843b3916 of her house arrest. The top 936336fd and the jeans have
    # no item-database entry and the owner's PS5 dropped both as wardrobe items (garmentdrops.DROPPED), so they can only
    # be worn as the game's whole outfit, as the PS5-tested Day Release wears those jeans. Labelled Coming Home, as the
    # waitress look of Lucia's clothes at the start of the story is. Not tested on a PS5 yet.
    ('l-ch1-blue-crop-jeans-game', 'lucia', '93b26265', 6, '97628e9f', 'blue_crop_jeans', '9c0b9d3b',
     ['Built from the game’s own outfit, without the hair', 'Includes her ankle monitor'], False),
    ('l-ch1-blue-crop-shorts-game', 'lucia', 'f9f1502a', 127, '97628e9f', 'blue_crop_shorts', '9dc7a0b3',
     ['Built from the game’s own outfit, without the hair', 'Includes her ankle monitor'], False),
)


# wardrobe items from the game's outfits (tag 'gamedata'): (item, who, the game outfit id it is worn in). Its slot is the
# one every catalogue garment on the same layer has (LAYER_SLOT, from the game's looks and the catalogue: a layer is
# taken only when all its catalogue garments share one slot, ten at least); its name is outfitdata.NAMES's where known.
ITEMS = (
    # Police uniforms (1.50.0). Jason's Police outfit in the game's data (outfit 43, e9687b60) is the bundled "Police"
    # (j-fd375f91) kit for kit and state for state (checked below); its cap and duty shirt go in the Wardrobe. Its belt
    # 03b49e0f (layer db8e40fc) has no catalogue garment to give its slot, so it stays in the outfit only.
    ('c8d69f59', 'jason', 'e9687b60'),       # uniform cap (hatuniform mr1 002), also Officer XXX's
    ('24323a74', 'jason', 'e9687b60'),       # police duty shirt
    ('ac6b0b9b', 'jason', '59735d5e'),       # police cap of the game's sheriff looks (outfits 184, 185, 214)
    # Jason Blue Surgeon Gloves (1.51.0, .pedro22 on Discord, from Fresh Evidence): the blue disposable gloves
    # glovesdisposable_mr1_000 (colour tag blue), worn in two of his game outfits (a88c7397 and dea6e463, a zipped hoodie
    # with cargo trousers; the second adds a balaclava). In no save on the development machine; not tested on a PS5.
    ('8c8642bf', 'jason', 'a88c7397'),
)
# bundled outfits that are a game outfit kit for kit (a check: the generator stops when one isn't)
SAME = (('j-fd375f91', 'jason', 'e9687b60', 43),)
MIN_LAYER = 10
# a part slot whose layer has too few catalogue garments to give a slot (layer_slots): the wardrobe slot and page category
# of the catalogue's own garments of that kind. Gloves: the catalogue's two (51a1206f, d63d6549) sit at
# joaat('slotid_wardrobe_gloves') f5da1b9e, filed under bags, as equip.NAMED_SLOT puts the chemical gloves
PART_SLOT = {'gloves': ('f5da1b9e', 'bags')}


def load_peds(peds):
    peds = Path(peds)
    out = {}
    for who in MODEL:
        var = json.loads((peds / VARIATIONS[who]).read_text(encoding='utf-8'))
        (vs,) = var.values()
        look = json.loads((peds / (MODEL[who] + '.look.json')).read_text(encoding='utf-8'))['look']['outfits']
        parts = json.loads((peds / MODEL[who] / 'parts.json').read_text(encoding='utf-8'))['parts']
        kind = {}
        for p in parts:
            for v in p['variants']:
                kind.setdefault(v['item'], (p['kind'], p['slot']))
        out[who] = {'var': {v['id']: v for v in vs}, 'look': look, 'kind': kind}
    return out


def garments(data, who, oid, index):
    """The kits [[garment, state], ...] of a game outfit (module notes), checked against its ped look."""
    d = data[who]
    v = d['var'].get(oid)
    look = d['look'][index]
    if v is None or look['id'] != oid:
        raise SystemExit('%s outfit %s is not variation %s' % (who, index, oid))
    in_look = {p['item'] for p in look['parts']}
    kits = []
    for it in v['items']:
        k = d['kind'].get(it['item'])
        if it.get('layer') == APPEARANCE_LAYER or k is None or k[0] not in ('clothing', 'accessory') or BODY_SLOTS.match(k[1]):
            continue
        if it['item'] not in in_look:
            raise SystemExit('%s: %s is not in the ped look of %s' % (who, it['item'], oid))
        kits.append([it['item'], it.get('state') or BASE])
    if not kits:
        raise SystemExit('no garments in %s' % oid)
    return kits


def outfit_rows(data, shown):
    rows = []
    for oid_, who, game_id, index, label, variant, slot, notes, tested in OUTFITS:
        name = gamelabels.OWNER_LABELS.get(int(label, 16)) or (shown.get(label) or (None,))[0]
        if not name:
            raise SystemExit('label %s is not one the game shows' % label)
        row = {'id': oid_, 'who': who, 'slot': slot, 'label': label, 'name': name, 'variant': variant, 'flag': 0, 'src': 'game',
               'gameOutfit': game_id}
        if tested:
            row['tested'] = True
        if notes:
            row['notes'] = list(notes)
        row['kits'] = garments(data, who, game_id, index)
        rows.append(row)
    return rows


def layer_slots(data, catalog):
    """{layer: (slot, cat, examples)} for the layers whose catalogue garments all sit at one slot (MIN_LAYER at least)."""
    seen = {}
    for who in MODEL:
        for o in data[who]['look']:
            for p in o['parts']:
                e = catalog.get(p['item'])
                if e and e['l'] == 4 and p.get('layer'):
                    seen.setdefault(p['layer'], {}).setdefault((e['s'], e['cat']), set()).add(p['item'])
    out = {}
    for layer, by in seen.items():
        if len({s for s, _ in by}) == 1:
            (s, cat), ids = max(by.items(), key=lambda kv: len(kv[1]))
            n = sum(len(v) for v in by.values())
            if n >= MIN_LAYER:
                out[layer] = (s, cat, n)
    return out


def item_rows(data, catalog, names):
    slots = layer_slots(data, catalog)
    rows = []
    for item, who, oid in ITEMS:
        d = data[who]
        v = d['var'].get(oid)
        if v is None or item not in {i['item'] for i in v['items']}:
            raise SystemExit('%s is not in %s outfit %s' % (item, who, oid))
        layer = next(i.get('layer') for i in v['items'] if i['item'] == item)
        k = d['kind'].get(item)
        if k is None or k[0] not in ('clothing', 'accessory') or BODY_SLOTS.match(k[1]):
            raise SystemExit('%s is not a garment' % item)
        if layer in slots:
            s, cat, n = slots[layer]
        elif k[1] in PART_SLOT and any(e['s'] == PART_SLOT[k[1]][0] and e['l'] == 4 for e in catalog.values()):
            s, cat = PART_SLOT[k[1]]
        else:
            raise SystemExit('no slot known for layer %s (%s)' % (layer, item))
        if item in catalog and 'gamedata' not in catalog[item]['tg']:
            raise SystemExit('%s is in the catalogue already' % item)
        e = {'id': item, 'k': 'clothing', 'l': 4, 'c': 'L' if who == 'lucia' else 'J', 's': s, 'cat': cat, 'tg': ['gamedata']}
        if names.get(item):
            if '%08x' % fl.joaat(names[item]) != item:
                raise SystemExit('name of %s fails joaat' % item)
            e['n'] = names[item]
        rows.append(e)
    return rows


def check_same(data, outfits):
    by = {o['id']: o for o in outfits}
    for oid, who, game_id, index in SAME:
        if by[oid]['kits'] != garments(data, who, game_id, index):
            raise SystemExit('%s is not the game outfit %s' % (oid, game_id))


def build_catalog(text, rows):
    lines = text.split('\n')
    keep, story = [], {}
    for x in lines:
        if x.startswith('    {"id":') and x.endswith('},'):
            e = json.loads(x[4:-1])
            if 'gamedata' in e['tg']:
                if 'sn' in e:                           # tools/gen_storyitems.py's tag and note, kept (it runs after this)
                    story[e['id']] = e['sn']
                continue
        keep.append(x)
    lines = paragraph(keep, MARK_ITEMS, [
        MARK_ITEMS + ' %d garments worn in the game\'s own outfits (tag gamedata, 1.50.0, tools/gen_gamewardrobe.py): ' % len(rows)
        + ', '.join(r['id'] for r in rows) + '.',
        '  Their slot is the one every catalogue garment on the same layer of the game\'s looks has (gloves: the catalogue\'s',
        '  gloves slot, PART_SLOT). No game-written save holds them as wardrobe items, so the game may drop them; not tested',
        '  on a PS5.'], before='STORY GARMENTS:')
    tags = next(i for i, x in enumerate(lines) if x.startswith('TAGS = '))
    t = json.loads(lines[tags][len('TAGS = '):])
    t['gamedata'] = 'from the game\'s own outfits, never seen as a wardrobe item in a save: the game may drop it'
    lines[tags] = 'TAGS = ' + lit(t)
    start = lines.index('ITEMS = (')
    end = lines.index(')', start)
    body = lines[start + 1:end]
    for r in rows:                                      # into the clothing block, in id order
        if r['id'] in story:
            r = {**r, 'tg': r['tg'] + ['story'], 'sn': story[r['id']]}
        cl = [i for i, x in enumerate(body) if x.startswith('    {"id":"') and '"k":"clothing"' in x]
        pos = next((i for i in cl if body[i][11:19] > r['id']), cl[-1] + 1)
        body.insert(pos, '    ' + lit(r) + ',')
    return '\n'.join(lines[:start + 1] + body + lines[end:])


def lit(x):
    # JSON, but a Python literal: the one boolean a row has ('tested') written as the other rows have it
    return json.dumps(x, ensure_ascii=False, separators=(',', ':')).replace('"tested":true', '"tested":True')


def paragraph(lines, mark, para, before=None):
    """lines with the paragraph that starts with mark replaced by para, at the end of the docstring, or before the
    paragraph that starts with `before` (another generator's, which puts its own last)."""
    out, skip = [], False
    for line in lines:
        if line.startswith(mark):
            skip = True
            continue
        if skip:
            if line.startswith('  '):
                continue
            skip = False
        out.append(line)
    end = out.index('"""', 1)
    if before:
        end = next((i for i, x in enumerate(out[:end]) if x.startswith(before)), end)
    return out[:end] + para + out[end:]


def build_outfitdata(text, rows):
    lines = [x for x in text.split('\n') if not (x.startswith('    {') and '"src":"game"' in x)]
    lines = paragraph(lines, MARK_OUTFITS, [
        MARK_OUTFITS + ' %d outfit%s built from the game\'s own wardrobe definition by tools/gen_gamewardrobe.py (src' % (
            len(rows), '' if len(rows) == 1 else 's'),
        '  \'game\', 1.50.0): the garments of one of the character\'s outfits in the game\'s data, each in the state the game',
        '  gives it, with \'gameOutfit\' its id there; hair and body items left out. Tested on a PS5 (listed and wearable): '
        + (', '.join('%s: %s' % (r['who'], r['id']) for r in rows if r.get('tested')) or 'none') + '; not tested yet: '
        + (', '.join('%s: %s' % (r['who'], r['id']) for r in rows if not r.get('tested')) or 'none') + '.'])
    start = lines.index('OUTFITS = (')
    end = lines.index(')', start)
    lines[end:end] = ['    ' + lit(r) + ',' for r in rows]
    return '\n'.join(lines)


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        raise SystemExit(__doc__)
    data = load_peds(args[0])
    import itemcatalog
    import outfitdata
    old_o, old_c = OUTFITDATA.read_text(encoding='utf-8'), CATALOG.read_text(encoding='utf-8')
    check_same(data, outfitdata.OUTFITS)
    rows = outfit_rows(data, outfitdata.SHOWN_LABELS)
    new_o = build_outfitdata(old_o, rows)
    items = item_rows(data, {e['id']: e for e in itemcatalog.ITEMS}, outfitdata.NAMES)
    new_c = build_catalog(old_c, items)
    if '--check' in argv:
        same = new_o == old_o and new_c == old_c
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUTFITDATA.write_text(new_o, encoding='utf-8')
    CATALOG.write_text(new_c, encoding='utf-8')
    for r in rows:
        print('%s %s: %s' % (r['who'], r['id'], ' '.join('%s/%s' % tuple(k) for k in r['kits'])))
    for e in items:
        print('item %s %s %s %s %s' % (e['id'], e['c'], e['s'], e['cat'], e.get('n', '')))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
