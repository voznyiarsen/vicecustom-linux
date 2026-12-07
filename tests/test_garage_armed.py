# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Armed builds of called vehicles (garage.py ARMED BUILDS; engine/garagearmed.py from tools/gen_garagearmed.py;
1.54.0, EXPERIMENTAL, NOT TESTED ON A PS5).

The game keeps the Buzzard's gun and rocket pods as parts (buzzard_weap_lf1/rf1/lf2/rf2 in slot 9a9019bc), and the
build a call wrote for it (its configuration 1) has none of them; the P-996 LAZER has no weapon part at all. Checked
here: the generated table (its builds against the game's data when the development machine has it, the shape of
every build otherwise); an add with "armed": true on a call (its record, log, read-back, the same add again) and its
refusals; "untrack" on the armed Buzzard, which takes the military tracker out and keeps the weapon mounts; the
catalogue's 'armed'."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
import garagearmed as garm
import money
from test_garage_aircraft_call import Synthetic, _record_model_of

ROOT = Path(__file__).resolve().parents[1]
VEHICLES = '/home/helm/sandbox/gamefiles/out/vehicles/vehicles/vehicles.json'
LAZER, BANSHEE, BUZZARD = 0xb39b0ae6, 0xc1e908d2, 0x2f03547b
PODS = (0xd0675fd2, 0xde2dfb5f, 0x0f8dde1e, 0xf988b214, 0xebcb1699)       # the Buzzard's 9a9019bc weapon-mount parts
MILITARY_TRACKER, MARKER = 0x6cfddd3e, 0x41c9fac3


def words(d):
    b = bytes.fromhex(d['parts_hex'])
    return struct.unpack('<%dI' % (len(b) // 4), b)


def record_of(out, key):
    recs = fl.payload(fl.Save(out).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    hit, = [r for r in recs if r[g.K_REC_ID] & g.M32 == int(key, 16)]
    return g._record_raw(hit)


class Table(unittest.TestCase):
    def test_builds(self):
        self.assertNotIn(LAZER, garm.ARMED)                 # no weapon part in any LAZER configuration
        self.assertEqual(garm.ARMED[BUZZARD]['configNumber'], 8)
        self.assertEqual(set(garm.ARMED), {g.J(n) for n in ('buzzard', 'valkyrie', 'seasparrow', 'apc', 'patriot3')})
        for mh, d in garm.ARMED.items():
            w = words(d)
            self.assertIn(mh, g.CALLABLE)
            self.assertEqual((d['kind'], d['model'], d['spec'], d['preset'], d['source'], d['words'], d['bytes']),
                             ('stock', mh, g.J(g.MODELS[mh]['name'] + '_base_spec'), 0, 'gamedata-armed', len(w),
                              42 + 4 * len(w) + 12 + g.PLATE_LEN + 12))
            self.assertFalse(set(w) & g.OMITTED_PARTS)      # no marker, no advanced or integrated tracker
            self.assertTrue(d['weapons'] and set(d['weapons']) <= set(w))
            self.assertEqual(len(set(w)), len(w))
            own = set(words(g._donor(mh, False))) if g._donor(mh, False)['kind'] == 'stock' else \
                set(g.record_words(bytes.fromhex(g._donor(mh, False)['hex'])))
            self.assertFalse(set(d['weapons']) <= own)      # more weapon mounts than the build a plain call writes
            raw, _ = g._stock_record_raw(d, key=0x12345678)
            self.assertEqual((g._record_model(raw), tuple(g.record_words(raw))), (mh, w))
        buz = words(garm.ARMED[BUZZARD])
        self.assertIn(0xd0675fd2, buz)                      # both pod pairs, the stub wings and the ammo box
        self.assertIn(MILITARY_TRACKER, buz)                # every armed Buzzard configuration lists it; untrack takes it
        self.assertFalse(set(PODS) & set(words(g._donor(BUZZARD, False))))   # the plain call's build has no pod

    @unittest.skipUnless(os.path.exists(VEHICLES), 'the game\'s vehicle data is only on the development machine')
    def test_generator_up_to_date(self):
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_garagearmed.py'), VEHICLES, '--check'],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Armed(Synthetic):
    model = BUZZARD

    def test_armed_add(self):
        out, log = g.apply(self.base, self.call(armed=True))
        line, = [x for x in log if x.get('step') == 'vehicle']
        self.assertIn('called with ScooterBrothers as Banshee, armed', line['label'])
        self.assertTrue(line['armed'] and line['experimental'])
        self.assertEqual(line['donor']['source'], 'gamedata-armed')
        car, = [c for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(BUZZARD)]
        self.assertEqual((car['slotModel'], car['trackerKind']), ('Banshee', 'military'))
        raw = record_of(out, car['key'])
        self.assertEqual(tuple(g.record_words(raw)), words(garm.ARMED[BUZZARD]))
        v = g._view(fl.Save(out).text(money.SEC_INV))
        row, = [r for r in v['vehicles'] if r['cols'][g.V_KEY] & g.M32 == int(car['key'], 16)]
        self.assertEqual(row['item'], g.MODELS[BANSHEE]['item'])
        self.assertEqual(_record_model_of(out, row), BUZZARD)
        self.assertEqual(g.apply(out, self.call(armed=True)), (out, []))      # the same add again changes nothing
        # a plain call of the Buzzard still writes its old build (configuration 1, no pods)
        plain, _ = g.apply(self.base, self.call())
        pcar, = [c for c in g.read(plain)['vehicles'] if c['model'] == fl.hexid(BUZZARD)]
        self.assertFalse(set(PODS) & set(g.record_words(record_of(plain, pcar['key']))))

    def test_untrack_keeps_the_weapons(self):
        out, _ = g.apply(self.base, self.call(armed=True))
        car, = [c for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(BUZZARD)]
        self.assertTrue(car['trackerEdit'])
        out2, log = g.apply(out, {'experimental': True, 'untrack': [car['key']]})
        self.assertEqual([x['step'] for x in log], ['untrack'])
        after = tuple(g.record_words(record_of(out2, car['key'])))
        self.assertEqual(after, tuple(w for w in words(garm.ARMED[BUZZARD]) if w != MILITARY_TRACKER))
        self.assertTrue(set(garm.ARMED[BUZZARD]['weapons']) <= set(after))
        car2, = [c for c in g.read(out2)['vehicles'] if c['model'] == fl.hexid(BUZZARD)]
        self.assertIsNone(car2['trackerKind'])

    def test_armed_refusals(self):
        def refused(choice, code):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.base, choice)
            self.assertEqual(str(e.exception), code)
        refused(self.call(armed=True, model=fl.hexid(LAZER)), 'no_armed_build')
        refused(self.call(armed='yes'), 'bad_request')
        refused({'experimental': True, 'add': [{'model': fl.hexid(BUZZARD), 'spot': self.spot, 'armed': True}]}, 'bad_request')
        refused(self.call({'experimental': False}, armed=True), 'model_not_garageable')

    def test_catalogue_armed(self):
        cat = {c['model']: c for c in g.read(self.base)['catalogue']}
        self.assertEqual(cat[fl.hexid(BUZZARD)]['armed'],
                         {'config': 8, 'weapons': [fl.hexid(w) for w in garm.ARMED[BUZZARD]['weapons']]})
        self.assertIsNone(cat[fl.hexid(LAZER)]['armed'])
        self.assertIsNone(cat[fl.hexid(BANSHEE)]['armed'])


del Synthetic       # its own tests run in test_garage_aircraft_call


if __name__ == '__main__':
    unittest.main()
