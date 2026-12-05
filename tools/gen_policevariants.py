# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagepolicevariants.py, the game's own police standouts (the "Law & Order" set) as police looks the
Garage can add, from someasshole's research data.

    python3 -I tools/gen_policevariants.py <standout recipes .json> <vehicle catalogue .json> [--check]

The two files are the TwistIt research handoff's gta-vi-standout-native-269-recipes-2026-11-24.json and
game-vehicle-catalog.json (someasshole). They are read as data, nothing in them is run, and only these values come out
of them, each checked here: the preset names of the game's PROG_VEHICLES_UNIQUE_LAW collection, and per car its model,
variation, preset and ordered part list. Nothing else is copied (no paths, names of people, ids or saves).
--check  build and compare with engine/garagepolicevariants.py; exit 1 when they differ (nothing written)

WHAT IS CHECKED, PER CAR
  * the preset name is in the game's LAW collection, joaat(<name less "vehiclepreset_">) is the recipe's preset hash,
    and Save Garage's own game text table (gamelabels.QUALIFIER_LABELS) gives the car's English name for joaat(<full name>);
  * the model is the preset name's first word, joaat(model) is the recipe's model and it is in garagedata.MODELS;
  * only land cars a garage holds are kept: the Lacewing Maverick (helicopter) and the Cold Case L35P (boat) are left
    out, as the Garage places no aircraft or boats (garage.py);
  * the recipe's variation is joaat(<model>_police_spec) (the game builds these cars on the police spec);
  * the part list has no repeats and holds the recipe's own standout part.
WHAT IS LEFT OUT OF THE PARTS: the marker 0x41c9fac3 and the tracker words advanced_tracker (0xbcd8a25f) and
integrated_tracker (0x3a402c7e), and the vehiclemod_*_tracker items should one ever appear as a word. Which ones a
car lost is kept in its entry ('stripped').
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import gamelabels  # noqa: E402
import garage  # noqa: E402
import garagedata  # noqa: E402
import garagepolice as gp  # noqa: E402
import garagestock  # noqa: E402
import money  # noqa: E402

J = money.joaat
M32 = 0xffffffff
OUT = ROOT / 'engine' / 'garagepolicevariants.py'
LAW = 'PROG_VEHICLES_UNIQUE_LAW'
MARKER = 0x41c9fac3
TRACKER_WORDS = {J('advanced_tracker'): 'advanced_tracker', J('integrated_tracker'): 'integrated_tracker',
                 J('vehiclemod_advanced_tracker'): 'vehiclemod_advanced_tracker',
                 J('vehiclemod_integrated_tracker'): 'vehiclemod_integrated_tracker'}
TRACKER_ITEMS = (J('vehiclemod_advanced_tracker'), J('vehiclemod_integrated_tracker'))
ROOF_BARS = {J(t): t for t in ('cmn_siren_roofbar1_01', 'cmn_siren_roofbar1_02', 'cmn_siren_roofbar1_02_tinted_rb')}
NO_GARAGE = ('Aircraft', 'Watercraft', 'Trains', 'Trailers')
# What a PS5 showed of each car, by preset name: someasshole's handoff lists the Enforcer Coquette among ten standouts
# confirmed in the game on a PS5 (HANDOFF.md, "Standout variants"), built TwistIt's way (a standout record listed under
# a borrowed inventory id with a nickname), not Save Garage's. The other two have no PS5 report.
PS5 = {'coquette4_excon_police_capri_preset1': 'someasshole'}
SIGNATURE_SHARE = 0.8          # read-back: this share of a car's own parts makes a record that car (garage.py)


def words_of(mh):
    """The civilian build's parts of a model Save Garage adds (its stock build or donor record), as a set."""
    s = garagestock.STOCK.get(mh)
    if s:
        b = bytes.fromhex(s['parts_hex'])
        return {int.from_bytes(b[i:i + 4], 'little') for i in range(0, len(b), 4)}
    d = garagedata.DONORS.get(mh)
    if d:
        raw = bytes.fromhex(''.join(d['hex']) if isinstance(d['hex'], tuple) else d['hex'])
        return set(garage.record_words(raw) or ())
    return set()


def build(recipes_path, catalogue_path):
    recipes = json.loads(Path(recipes_path).read_text(encoding='utf-8'))['recipes']
    catalogue = json.loads(Path(catalogue_path).read_text(encoding='utf-8'))
    law = [c for c in catalogue['collections'] if c.get('category') == LAW]
    if len(law) != 1:
        raise SystemExit('no %s collection' % LAW)
    by_preset = {int(r['presetHash'], 16): r for r in recipes}
    labels = gamelabels.QUALIFIER_LABELS        # the game's text, keyed by joaat(<full preset name>)
    out, skipped = [], []
    for full, _ in law[0]['items']:
        if not full.startswith('vehiclepreset_'):
            raise SystemExit('not a preset: %r' % full)
        name = full[len('vehiclepreset_'):]
        preset = J(name)
        r = by_preset.get(preset)
        if r is None:
            raise SystemExit('no recipe for %s' % name)
        label = labels.get(J(full))
        if not label:
            raise SystemExit('no game text for %s' % full)
        model_name = name.split('_')[0]
        mh = J(model_name)
        if int(r['modelHash'], 16) != mh or mh not in garage.MODELS:
            raise SystemExit('model mismatch for %s' % name)
        m = garage.MODELS[mh]
        if m['class'] in NO_GARAGE:
            skipped.append((name, label, m['class']))
            continue
        if int(r['variationHash'], 16) != J(model_name + '_police_spec'):
            raise SystemExit('%s is not on the police spec' % name)
        parts = [int(x, 16) & M32 for x in r['partIds']]
        special = [int(x, 16) & M32 for x in r['linkedStandoutPartIds']]
        if len(set(parts)) != len(parts) or not special or not all(x in parts for x in special):
            raise SystemExit('bad part list for %s' % name)
        drop = [MARKER] + list(TRACKER_WORDS)
        kept = [p for p in parts if p not in drop]
        stripped = tuple(('marker' if p == MARKER else TRACKER_WORDS[p], p) for p in parts if p in drop)
        roof = [ROOF_BARS[p] for p in kept if p in ROOF_BARS]
        out.append({'preset': preset, 'preset_name': name, 'label': label, 'model': mh, 'model_name': model_name,
                    'police_spec': J(model_name + '_police_spec'), 'standout_part': special[0], 'source_parts': len(parts),
                    'stripped': stripped, 'roof_bar': roof, 'ps5': PS5.get(name), 'parts': kept})
    # read-back: each car's own parts, the ones neither the model's civilian build nor any other police list of it has
    for v in out:
        others = words_of(v['model']) | set(gp.police_parts(v['model']) or ())
        for w in out:
            if w is not v and w['model'] == v['model']:
                others |= set(w['parts'])
        v['signature'] = [p for p in v['parts'] if p not in others]
        if len(v['signature']) < 4:
            raise SystemExit('too few parts of its own to name %s' % v['preset_name'])
    return out, skipped


def render(cars, skipped):
    L = []
    w = L.append
    w('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.')
    w('# Generated by tools/gen_policevariants.py from research data by someasshole (the TwistIt handoff); do not edit by hand.')
    w('"""The game\'s own police standouts (its "Law & Order" set) as police looks for the Garage (garage.py POLICE')
    w('VARIANTS). Data only: the checks, the sources and what is left out are in tools/gen_policevariants.py.')
    w('')
    w('Each car is keyed by its preset hash, joaat(<preset name>), the value the game writes in a standout\'s vehicle row')
    w('(V_PRESET) and the key any standout picker would share. Parts: the recipe\'s, in the game\'s order, less the marker')
    w('and the tracker words (\'stripped\' says which). \'signature\': the parts of its own read() names it by.')
    w('Left out (no garage holds them): %s.' % ', '.join('%s (%s)' % (lab, cls) for _, lab, cls in skipped))
    w('"""')
    w('')
    w('TRACKER_ITEMS = (%s)   # vehiclemod_advanced_tracker, vehiclemod_integrated_tracker: never a row under a variant' %
      ', '.join('0x%08x' % x for x in TRACKER_ITEMS))
    w('SIGNATURE_SHARE = %r' % SIGNATURE_SHARE)
    w('')
    w('VARIANTS = (')
    for v in cars:
        w('    {')
        for k in ('preset', 'model', 'police_spec', 'standout_part'):
            w('        %r: 0x%08x,' % (k, v[k]))
        for k in ('preset_name', 'label', 'model_name', 'source_parts', 'roof_bar', 'ps5'):
            val = tuple(v[k]) if isinstance(v[k], list) else v[k]
            w('        %r: %r,' % (k, val))
        w('        %r: (%s),' % ('stripped', ', '.join("('%s', 0x%08x)" % s for s in v['stripped']) + (',' if len(v['stripped']) == 1 else '')))
        for k in ('parts', 'signature'):
            w('        %r: (' % k)
            xs = v[k]
            for i in range(0, len(xs), 8):
                w('            ' + ' '.join('0x%08x,' % x for x in xs[i:i + 8]))
            w('        ),')
        w('    },')
    w(')')
    w('BY_PRESET = {v[\'preset\']: v for v in VARIANTS}')
    w('')
    w('')
    w('def of_model(model_hash):')
    w('    """The variants of a model, in the order above."""')
    w('    return [v for v in VARIANTS if v[\'model\'] == model_hash]')
    w('')
    w('')
    w('def named(model_hash, words):')
    w('    """The variant a record of the model is, by its own parts (SIGNATURE_SHARE of its signature), or None."""')
    w('    have = set(words)')
    w('    for v in of_model(model_hash):')
    w('        sig = v[\'signature\']')
    w('        if sum(1 for p in sig if p in have) >= SIGNATURE_SHARE * len(sig):')
    w('            return v')
    w('    return None')
    return '\n'.join(L) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 2:
        raise SystemExit(__doc__)
    cars, skipped = build(*args)
    text = render(cars, skipped)
    if '--check' in argv:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    for v in cars:
        print('%-20s %08x %3d parts (from %d, stripped %s) signature %d ps5 %s' % (
            v['label'], v['preset'], len(v['parts']), v['source_parts'], [s[0] for s in v['stripped']],
            len(v['signature']), v['ps5']))
    for name, lab, cls in skipped:
        print('left out: %s (%s)' % (lab, cls))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
