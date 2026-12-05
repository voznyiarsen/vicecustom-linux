# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Adds the wardrobe pieces Save Garage takes from the game's own outfit data: ready-made saved outfits (outfitdata
OUTFITS rows, src 'game') and wardrobe items (itemcatalog ITEMS rows, tag 'gamedata').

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
# variant, slot, notes). The label must be one the game shows (gamelabels.OWNER_LABELS or outfitdata.SHOWN_LABELS).
OUTFITS = (
    # Lucia's bunny pyjamas: her outfit 217 (fe59f3f4), the T-shirt 0db60faf and shorts eb09bc87 with the socks, the
    # chain bracelet and the hoop earrings. Labelled as the four hidden builds were (Overnight Charges, the label of the
    # game's preset outfit captured with the Leonida mod menu); docs/outfit-notes.md says what is different.
    ('l-bunny-pyjamas-game', 'lucia', 'fe59f3f4', 217, 'e5de4b4d', 'bunny_pyjamas', 'e251a9c6',
     ['Built from the game’s own outfit, without the hair']),
)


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
    for oid_, who, game_id, index, label, variant, slot, notes in OUTFITS:
        name = gamelabels.OWNER_LABELS.get(int(label, 16)) or (shown.get(label) or (None,))[0]
        if not name:
            raise SystemExit('label %s is not one the game shows' % label)
        row = {'id': oid_, 'who': who, 'slot': slot, 'label': label, 'name': name, 'variant': variant, 'flag': 0, 'src': 'game',
               'gameOutfit': game_id}
        if notes:
            row['notes'] = list(notes)
        row['kits'] = garments(data, who, game_id, index)
        rows.append(row)
    return rows


def lit(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':'))


def paragraph(lines, mark, para):
    """lines with the paragraph that starts with mark replaced by para (put at the end of the docstring if absent)."""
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
    return out[:end] + para + out[end:]


def build_outfitdata(text, rows):
    lines = [x for x in text.split('\n') if not (x.startswith('    {') and '"src":"game"' in x)]
    lines = paragraph(lines, MARK_OUTFITS, [
        MARK_OUTFITS + ' %d outfit%s built from the game\'s own wardrobe definition by tools/gen_gamewardrobe.py (src' % (
            len(rows), '' if len(rows) == 1 else 's'),
        '  \'game\', 1.50.0): the garments of one of the character\'s outfits in the game\'s data, each in the state the game',
        '  gives it, with \'gameOutfit\' its id there; hair and body items left out. None is tested on a PS5 (' + ', '.join(
            '%s: %s' % (r['who'], r['id']) for r in rows) + ').'])
    start = lines.index('OUTFITS = (')
    end = lines.index(')', start)
    lines[end:end] = ['    ' + lit(r) + ',' for r in rows]
    return '\n'.join(lines)


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        raise SystemExit(__doc__)
    data = load_peds(args[0])
    import outfitdata
    old_o = OUTFITDATA.read_text(encoding='utf-8')
    rows = outfit_rows(data, outfitdata.SHOWN_LABELS)
    new_o = build_outfitdata(old_o, rows)
    if '--check' in argv:
        same = new_o == old_o
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUTFITDATA.write_text(new_o, encoding='utf-8')
    for r in rows:
        print('%s %s: %s' % (r['who'], r['id'], ' '.join('%s/%s' % tuple(k) for k in r['kits'])))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
