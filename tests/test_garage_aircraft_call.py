# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""An aircraft called with ScooterBrothers from a road car's inventory slot (garage.py AIRCRAFT CALLED WITH
SCOOTERBROTHERS; PS5-tested by a community tester, 6 Dec 2026: a P-996 LAZER in a Banshee's slot showed as "Banshee" and
came as a flyable LAZER). Only the row's ItemId is the road car's; the record keeps the aircraft's model and build."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest

import synth
import featurelib as fl
import garage as g
import money
from test_garage_upgrades import _make_garage_save
from test_garage_rebuild import REAL
from test_vehicles_all_discovered import veh_save

ROOT = Path(__file__).resolve().parents[1]
LAZER, BANSHEE = 0xb39b0ae6, 0xc1e908d2


def _record_model_of(out, row):
    recs = fl.payload(fl.Save(out).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
    hits = [r for r in recs if r[g.K_REC_ID] & g.M32 == row['cols'][g.V_KEY] & g.M32]
    assert len(hits) == 1
    return g._record_model(g._record_raw(hits[0]))


class Mixin:
    def call(self, extra=None, **a):
        pick = dict({'model': fl.hexid(LAZER), 'slotModel': fl.hexid(BANSHEE), 'spot': self.spot}, **a)
        return dict({'experimental': True, 'add': [pick]}, **(extra or {}))

    def check_round_trip(self):
        before = {v['guid'] for v in g.read(self.base)['vehicles']}
        out, log = g.apply(self.base, self.call())
        line, = [x for x in log if x.get('step') == 'vehicle']
        self.assertIn('called with ScooterBrothers as Banshee', line['label'])
        self.assertEqual(line['slotModel'], fl.hexid(BANSHEE))
        self.assertTrue(line['experimental'])
        self.assertEqual(line['record'], 'donor')
        v = g._view(fl.Save(out).text(money.SEC_INV))
        row, = [r for r in v['vehicles'] if '%016x' % (r['guid'] & g.M64) not in before]
        self.assertEqual(row['item'], g.MODELS[BANSHEE]['item'])        # the road car's ItemId on the row
        self.assertEqual(_record_model_of(out, row), LAZER)              # the aircraft's model in its record
        self.assertEqual(row['cols'][g.V_BITS], g.PARKED_BITS)
        self.assertEqual(list(v['kids'].get(row['guid'], ())), [])       # the aircraft's stock build: no rows under it
        car, = [c for c in g.read(out)['vehicles'] if c['guid'] not in before]
        self.assertEqual((car['model'], car['label'], car['modded'], car['slotModel'], car['item']),
                         (fl.hexid(LAZER), 'P-996 LAZER', True, 'Banshee', fl.hexid(g.MODELS[BANSHEE]['item'])))
        out2, log2 = g.apply(out, self.call())                           # the same add again changes nothing
        self.assertEqual((out2, log2), (out, []))
        return out


class Synthetic(Mixin, unittest.TestCase):
    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        comp = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(e[0], d) for e, d in zip(comp.ents, comp.secs)])
        self.spot = next(o['id'] for o in g.read(self.base)['spots'] if o['free'] and not o['experimental'])

    def test_round_trip(self):
        self.check_round_trip()

    def test_without_a_spot_not_skipped_as_owned(self):
        out, _ = g.apply(self.base, self.call(spot=None) | {})
        out2, log2 = g.apply(out, {'experimental': True, 'add': [{'model': fl.hexid(LAZER), 'slotModel': fl.hexid(BANSHEE)}]})
        self.assertEqual(len([x for x in log2 if x.get('step') == 'vehicle']), 1)   # a second one goes in

    def test_refusals(self):
        def refused(choice, code):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.base, choice)
            self.assertEqual(str(e.exception), code)
        refused(self.call({'experimental': False}), 'model_not_garageable')           # an aircraft, as before
        self.assertRaisesRegex(fl.FeatureError, 'experimental_only', g._choice, self.call({'experimental': False}, model=fl.hexid(g.J('rhino'))))
        refused(self.call(record='none'), 'bad_request')
        refused(self.call(slotModel='zzzz'), 'bad_slot_model')
        refused(self.call(slotModel=fl.hexid(LAZER)), 'bad_slot_model')                  # not a road car
        refused(self.call(slotModel=fl.hexid(g.J('bati'))), 'bad_slot_model')            # a bike
        refused(self.call(slotModel='deadbeef'), 'bad_slot_model')                         # no such model
        refused(self.call(model=fl.hexid(g.J('comet7'))), 'bad_slot_model')              # not an aircraft
        refused(self.call(model=fl.hexid(g.J('rhino'))), 'bad_slot_model')               # military, not an aircraft
        no_rec = next(mh for mh in g.AIRCRAFT if g._donor(mh, False) is None)
        refused(self.call(model=fl.hexid(no_rec)), 'no_donor')

    def test_catalogue(self):
        r = g.read(self.base)
        cat = {c['model']: c for c in r['catalogue']}
        self.assertEqual(r['slotDefault'], fl.hexid(BANSHEE))
        self.assertTrue(cat[fl.hexid(LAZER)]['callable'] and cat[fl.hexid(BANSHEE)]['slotCar'])
        self.assertFalse(cat[fl.hexid(BANSHEE)]['callable'] or cat[fl.hexid(LAZER)]['slotCar'])
        self.assertTrue(all(cat[fl.hexid(mh)]['callable'] == (g._donor(mh, False) is not None) for mh in g.AIRCRAFT))
        self.assertFalse(any(g.MODELS[mh]['class'] == 'Bikes' for mh in g.SLOT_CARS))

    def test_ui_text_translated(self):
        en = ['Call it with ScooterBrothers (experimental)', 'Road car’s slot', 'Called as {0}',
              'ScooterBrothers lists it under this name.',
              'It shows in ScooterBrothers under the road car’s name. Call it outside in an open area. Don’t open the garage door where it’s parked: it can explode.',
              'Only an aircraft can be called with ScooterBrothers, and only in a road car’s slot. Nothing was written.']
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for s in en:
            self.assertIn(s.split('{')[0], app)
            self.assertNotIn('—', s)
        self.assertIn('slotModel: a.slotModel', app)
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
                self.assertEqual(re.findall(r'\{\d\}', s), re.findall(r'\{\d\}', d[s]), (f.name, s))


UI_SCRIPT = r'''
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const S = {drafts: {}, garage: {}};
const draftOf = file => (S.drafts[file] ||= {});
const esc = x => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = x => x;
const models = [{model: 'c1e908d2', label: 'Banshee', slotCar: true}, {model: '66666666', label: 'Comet', slotCar: true},
                {model: 'b39b0ae6', label: 'P-996 LAZER', callable: true}];
const gaIndex = () => ({models, byId: new Map(models.map(m => [m.model, m]))});
const geModsOk = () => null, gaSirenOk = () => null, gaParsePlate = () => ({error: true}), gaPlateText = x => x;
eval(take('  const gaDraft =', '  // a plate as read()') + take('  const gaCallOk', '  // the cars picked to add') + `
  const edit = {experimental: true, add: [{model: 'b39b0ae6', spot: '00000040:0', record: 'donor', slotModel: 'c1e908d2'}]};
  const d = {};
  gaMerge(d, edit, true);
  assert.deepEqual(gaEdit(d.garage), edit);
  const d2 = {};
  gaMerge(d2, {add: edit.add});                       // not experimental: the slot is dropped
  assert.equal(gaEdit(d2.garage).add[0].slotModel, undefined);
  const G = {slotDefault: 'c1e908d2'};
  assert.equal(gaSlotDefault(G), 'c1e908d2');
  assert.equal(gaSlotDefault({slotDefault: 'deadbeef'}), 'c1e908d2');
  const m = models[2], a = {uid: 1, model: 'b39b0ae6'};
  assert.ok(gaCallOk(true, a, m, null) && !gaCallOk(false, a, m, null) && !gaCallOk(true, a, models[0], null));
  assert.ok(gaCallSelect(gaIndex(), 's:x', a).includes('Call it with ScooterBrothers (experimental)'));
  assert.ok(!gaCallSelect(gaIndex(), 's:x', a).includes('<select'));
  const html = gaCallSelect(gaIndex(), 's:x', {...a, slotModel: '66666666'});
  assert.ok(html.includes('<option value="66666666" selected>Comet</option>') && html.includes('data-ga-call-slot="s:x"'));
  assert.ok(gaCalledAs({modded: true, slotModel: 'Banshee'}).includes('>Called as Banshee<'));
  assert.equal(gaCalledAs({modded: false, slotModel: null}), '');
`);
'''


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    def test_pick_round_trip_and_controls(self):
        result = subprocess.run(['node', '-e', UI_SCRIPT, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True,
                                timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(os.path.exists(REAL), 'the real decrypted save is not on this machine')
class RealSave(Mixin, unittest.TestCase):
    def setUp(self):
        self.base = open(REAL, 'rb').read()
        self.spot = next(o['id'] for o in g.read(self.base)['spots'] if o['free'] and not o['experimental'])

    def test_round_trip(self):
        self.check_round_trip()


if __name__ == '__main__':
    unittest.main()
