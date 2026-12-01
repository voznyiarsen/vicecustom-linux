"""The 1.40.2 car-rebuild fix (engine/garage.py). Two parts:

Part 1 (gate): a per-car add of a non-edition "garage_unseen" model -- aircraft, boats, trains, military, emergency,
industrial, off-road: the game keeps no story-mode way to own one, so it can't build the car's component subtree and the
car spawns with no tyres and unregistered -- is refused with model_not_garageable unless the request carries
experimental: true. garage_seen models stay freely addable, edition cars keep their own path, and the curated
SPECIAL_VEHICLES (Rhino/Pumper/Stockade) stay exempt (their own opt-in section), as today.

Part 2 (record mode): for record: 'auto', a non-edition garage_seen civilian model now resolves to 'none' -- it writes
NO foreign vehicle record (SaveKey 0, VehicleBitSets 0), the "undelivered" shape the game rebuilds complete and
registered (the reporter's one clean added car, a Jugular, went this way). A donor or none asked for explicitly is still
honoured; edition cars, and garage_unseen / SPECIAL autos, are unchanged. The replace path uses the same resolved mode,
so a replaced-in civilian car is rebuilt clean too.

Synthetic saves for the mechanics and refusals; the real decrypted save (when present) for the whole-save add/replace."""
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import featurelib as fl
import garage
import garagedata as gd
import money

M32 = 0xffffffff
REAL = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_sce_sdmemory/memory.dat'

# Catalogue picks by tag; the hashes are fixed so each test's intent is explicit (verified against garagedata.MODELS).
GS_DONOR = 0x08852855     # Allander: garage_seen WITH a donor record that carries no upgrade words (auto was 'donor')
GS_NODONOR = 0xf38c4245   # Jugular: garage_seen with NO donor (the reporter's one clean added car)
GU_SPECIAL = 0x2ea68690   # Rhino Tank: garage_unseen, a curated SPECIAL vehicle (the PS5-confirmed donor route)
GU_PLAIN = next((m[1] for m in gd.MODELS                       # a garage_unseen model that is neither SPECIAL nor has a donor
                 if m[6] == 'garage_unseen' and m[1] not in garage.SPECIAL_VEHICLES and m[1] not in gd.DONORS), None)


def records(b):
    recs = fl.payload(fl.Save(b).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
    return ['%08x' % (r[garage.K_REC_ID] & M32) for r in recs]


def sections(b):
    ents, secs, _, _, _ = money._load(b)
    return {e[0]: s for e, s in zip(ents, secs)}


def _add_rows(base, model_hex, record=None, experimental=False):
    """Plan + build + write one add into base's inventory by the low-level path (so no vehicles-compendium section is
    needed), then re-parse. Returns (resolved record mode, number of vehicle records built, the new vehicle view row)."""
    s = fl.Save(base)
    t = s.text(money.SEC_INV)
    v = garage._view(t)
    ctx = garage._context(s, v)
    before = {r['guid'] for r in v['vehicles']}
    add = {'model': model_hex}
    if record:
        add['record'] = record
    choice = {'add': [add]}
    if experimental:
        choice['experimental'] = True
    req = garage._choice(choice)
    gives, adds = garage._plan(req, v, ctx)
    rows, recs, objects = garage._build(v, ctx, gives, adds)
    t2, *_ = garage._write_inventory(t, v, rows)
    v2 = garage._view(t2)
    nv = next(r for r in v2['vehicles'] if r['guid'] not in before)
    return adds[0]['mode'], len(recs), nv


class RecordMode(unittest.TestCase):
    """_record_mode: the 'auto' resolution (Part 2) and that explicit records are untouched."""
    def mode(self, mh, rec='auto', ed=False):
        return garage._record_mode({'model': mh, 'edition': ed, 'record': rec, 'spot': None, 'plate': None})

    def test_every_garage_seen_auto_is_none(self):
        self.assertEqual(self.mode(GS_DONOR), 'none')              # has a donor, yet 'none' now (was 'donor')
        self.assertEqual(self.mode(GS_NODONOR), 'none')            # no donor, 'none' as before
        for m in gd.MODELS:
            if m[6] == 'garage_seen':
                self.assertEqual(self.mode(m[1]), 'none', '%08x' % m[1])

    def test_garage_unseen_edition_and_special_auto_are_unchanged(self):
        self.assertEqual(self.mode(GU_SPECIAL), 'donor')          # Rhino keeps its donor route (must not regress)
        for m in gd.MODELS:                                       # garage_unseen keeps the old rule: donor iff a clean donor
            if m[6] == 'garage_unseen':
                want = 'donor' if m[1] in gd.DONORS and not gd.DONORS[m[1]]['upgrades'] else 'none'
                self.assertEqual(self.mode(m[1]), want, '%08x' % m[1])
        for name in gd.EDITION_CARS:                              # edition cars: delivered by the game, so none
            self.assertEqual(self.mode(garage.J(name), 'auto', True), 'none')

    def test_explicit_record_is_honoured_both_ways(self):
        self.assertEqual(self.mode(GS_DONOR, 'donor'), 'donor')   # a donor add still works when asked for (req c)
        self.assertEqual(self.mode(GS_DONOR, 'none'), 'none')
        self.assertEqual(self.mode(GU_SPECIAL, 'donor'), 'donor')
        with self.assertRaises(fl.FeatureError) as e:
            self.mode(GS_NODONOR, 'donor')                        # no donor record to use
        self.assertEqual(str(e.exception), 'no_donor')


@unittest.skipUnless(GU_PLAIN is not None, 'no non-special garage_unseen model without a donor in the catalogue')
class Gate(unittest.TestCase):
    """Part 1: the per-car add refuses garage_unseen (non-special) without experimental; the others are untouched."""
    def save(self):
        return tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])   # spots 1 & 2 free

    def test_garage_unseen_refused_without_experimental(self):
        b = self.save()
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'add': [{'model': '%08x' % GU_PLAIN}]})
        self.assertEqual(str(e.exception), 'model_not_garageable')
        with self.assertRaises(fl.FeatureError) as e:             # the refusal lives in validation (_choice)
            garage._choice({'add': [{'model': '%08x' % GU_PLAIN}]})
        self.assertEqual(str(e.exception), 'model_not_garageable')

    def test_garage_unseen_allowed_with_experimental(self):
        req = garage._choice({'add': [{'model': '%08x' % GU_PLAIN}], 'experimental': True})
        self.assertEqual([a['model'] for a in req['add']], [GU_PLAIN])

    def test_garage_seen_is_freely_addable(self):
        req = garage._choice({'add': [{'model': '%08x' % GS_DONOR}]})          # no experimental needed
        self.assertEqual([a['model'] for a in req['add']], [GS_DONOR])

    def test_special_vehicles_are_exempt(self):
        req = garage._choice({'add': [{'model': '%08x' % GU_SPECIAL}]})        # Rhino: garage_unseen but curated -> no gate
        self.assertEqual([a['model'] for a in req['add']], [GU_SPECIAL])

    def test_edition_add_is_not_gated(self):
        name = next(iter(gd.EDITION_CARS))
        req = garage._choice({'add': [{'model': '%08x' % garage.J(name), 'edition': True}]})
        self.assertTrue(req['add'][0]['edition'])


class BuildShape(unittest.TestCase):
    """Part 2 at the inventory level: a garage_seen auto add writes the rebuild shape (no record, SaveKey 0, bits 0)."""
    def setUp(self):
        self.base = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])

    def test_garage_seen_auto_writes_no_record_and_zero_key_and_bits(self):
        for mh in (GS_DONOR, GS_NODONOR):                         # with a donor, and without one: both 'none' now
            mode, nrec, nv = _add_rows(self.base, '%08x' % mh)
            self.assertEqual(mode, 'none', '%08x' % mh)
            self.assertEqual(nrec, 0, '%08x' % mh)                # no foreign vehicle record written
            self.assertEqual(nv['cols'][garage.V_KEY] & M32, 0)  # SaveKey 0
            self.assertEqual(nv['cols'][garage.V_BITS], 0)       # VehicleBitSets 0 -- the undelivered shape

    def test_explicit_donor_still_writes_a_record(self):          # regression guard for req (c)
        mode, nrec, nv = _add_rows(self.base, '%08x' % GS_DONOR, record='donor')
        self.assertEqual(mode, 'donor')
        self.assertEqual(nrec, 1)
        self.assertNotEqual(nv['cols'][garage.V_KEY] & M32, 0)
        self.assertEqual(nv['cols'][garage.V_BITS], garage.PARKED_BITS)


@unittest.skipUnless(os.path.exists(REAL), 'the real decrypted save is not on this machine')
class RealSave(unittest.TestCase):
    """Whole-save add/replace on one of the owner's decrypted saves (every section present)."""
    def setUp(self):
        self.b = open(REAL, 'rb').read()
        self.r = garage.read(self.b)
        self.model = next(c['model'] for c in self.r['catalogue']
                          if not c['owned'] and c['tag'] == 'garage_seen' and c['donor'] and not c['donor']['upgrades'])
        self.gar = [v for v in self.r['vehicles'] if v['where'] == 'garage' and v['key']]

    def test_garage_seen_add_is_rebuilt_clean(self):
        # auto: no record, so the game rebuilds the car complete and registered (the clean Jugular case)
        out, _ = garage.apply(self.b, {'add': [{'model': self.model}]})
        self.assertEqual(records(out), records(self.b))             # no vehicle record added
        a, c = sections(self.b), sections(out)
        self.assertNotIn(garage.SEC_VEH, {h for h in a if a[h] != c.get(h)})   # the records section is byte-stable
        new = [v for v in garage.read(out)['vehicles'] if v['model'] == self.model]
        self.assertEqual(len(new), 1)
        self.assertFalse(new[0]['record'])                         # read() marks the added car record-free
        self.assertIsNone(new[0]['key'])

    def test_explicit_donor_add_still_writes_a_record(self):       # req (c): a donor add works when asked for
        out, _ = garage.apply(self.b, {'add': [{'model': self.model, 'record': 'donor'}]})
        self.assertEqual(len(records(out)), len(records(self.b)) + 1)
        new = [v for v in garage.read(out)['vehicles'] if v['model'] == self.model]
        self.assertTrue(new and new[0]['record'] and new[0]['key'])

    def test_replace_with_a_garage_seen_car_is_rebuilt_clean(self):
        target = self.gar[0]
        out, _ = garage.apply(self.b, {'replace': [{'key': target['key'], 'model': self.model}]})
        r2 = garage.read(out)
        self.assertNotIn(target['key'], [v['key'] for v in r2['vehicles']])
        self.assertEqual(len(r2['vehicles']), len(self.r['vehicles']))          # one out, one in
        new = [v for v in r2['vehicles'] if v['model'] == self.model and v['spotId'] == target['spotId']]
        self.assertTrue(new, 'the replacement stands in the freed spot')
        self.assertFalse(new[0]['record'])                         # rebuilt clean: no record in the freed spot
        self.assertNotIn(target['key'], records(out))              # the removed car's record went, none added
        self.assertEqual(len(records(out)), len(records(self.b)) - 1)

    @unittest.skipUnless(GU_PLAIN is not None, 'no suitable garage_unseen model')
    def test_garage_unseen_refused_then_allowed_with_experimental(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'add': [{'model': '%08x' % GU_PLAIN}]})
        self.assertEqual(str(e.exception), 'model_not_garageable')
        out, _ = garage.apply(self.b, {'add': [{'model': '%08x' % GU_PLAIN}], 'experimental': True})
        self.assertTrue([v for v in garage.read(out)['vehicles'] if v['model'] == '%08x' % GU_PLAIN])

    def test_special_add_keeps_its_donor_record(self):             # regression: the Rhino route is unchanged
        if '%08x' % GU_SPECIAL not in [c['model'] for c in self.r['catalogue'] if c['special']]:
            self.skipTest('the Rhino has no donor in this save')
        out, _ = garage.apply(self.b, {'add': [{'model': '%08x' % GU_SPECIAL}]})   # SPECIAL: exempt, auto -> donor
        self.assertEqual(len(records(out)), len(records(self.b)) + 1)
        new = [v for v in garage.read(out)['vehicles'] if v['model'] == '%08x' % GU_SPECIAL]
        self.assertTrue(new and new[0]['record'])


if __name__ == '__main__':
    unittest.main()
