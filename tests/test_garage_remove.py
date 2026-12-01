"""Removing and replacing a parked car in the Garage (engine/garage.py). Removing a car is the exact inverse of adding
one: only that car's own rows go (its vehicle row and the parts under it) and its vehicle record, nothing else; the
Items array and ParentGuids are re-numbered, a freed ParentGuids entry dropped, every kept value left as the game
wrote it. Replacing one takes it out and adds a chosen model in the freed spot (the add path). Synthetic saves for the
mechanics and refusals; the real decrypted saves (when present) for a whole-save check of remove, replace and the
add-then-remove round trip."""
import json
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import featurelib as fl
import garage
import money

M32 = 0xffffffff
H = {m['name']: mh for mh, m in garage.MODELS.items()}
REAL = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_sce_sdmemory/memory.dat'


def keys(b):
    v = garage._view(fl.Save(b).text(money.SEC_INV))
    return sorted('%08x' % (r['cols'][garage.V_KEY] & M32) for r in v['vehicles'])


def records(b):
    recs = fl.payload(fl.Save(b).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
    return sorted('%08x' % (r[garage.K_REC_ID] & M32) for r in recs)


def sections(b):
    ents, secs, _, _, _ = money._load(b)
    return {e[0]: s for e, s in zip(ents, secs)}


TRUNK = (garage.J('slotid_trunk'), garage.J('vehicle_trunk_storage_2'))


class RemoveMechanics(unittest.TestCase):
    def three(self):
        return tu._make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'kids': [TRUNK]},
            {'model': 'tulip', 'spot': 1, 'key': 0x1002, 'kids': [TRUNK]},
            {'model': 'comet7', 'spot': 2, 'key': 0x1003}])

    def test_remove_frees_the_spot_and_drops_exactly_that_car(self):
        b = self.three()
        before = garage.read(b)
        out, log = garage.apply(b, {'remove': ['00001002']})
        self.assertEqual([x['step'] for x in log], ['remove'])
        self.assertEqual(keys(out), ['00001001', '00001003'])        # only the tulip is gone
        self.assertEqual(records(out), ['00001001', '00001003'])     # and only its record
        after = garage.read(out)
        self.assertEqual(len(after['vehicles']), len(before['vehicles']) - 1)
        self.assertEqual(after['freeSpots'], before['freeSpots'] + 1)  # the spot it stood in is free
        garage._view(fl.Save(out).text(money.SEC_INV))               # the result still parses and passes every rule

    def test_everything_else_is_byte_stable(self):
        b = self.three()
        a, c = sections(b), sections(garage.apply(b, {'remove': ['00001002']})[0])
        changed = {h for h in a if a[h] != c.get(h)}
        self.assertEqual(changed, {money.SEC_INV, garage.SEC_VEH})   # only the inventory and the vehicle records
        self.assertEqual(a[money.SEC_STAT], c[money.SEC_STAT])       # stats (ownednow, propertiesowned) untouched

    def test_remove_takes_the_whole_subtree(self):
        # the tulip carries a trunk child; removing it drops the vehicle row and the child, nothing of the others
        b = self.three()
        v0 = garage._view(fl.Save(b).text(money.SEC_INV))
        tulip = next(r for r in v0['vehicles'] if (r['cols'][garage.V_KEY] & M32) == 0x1002)
        sub = {r['guid'] for r in garage._subtree(v0, tulip['guid'])}
        self.assertEqual(len(sub), 2)                                # the vehicle and its trunk
        out, _ = garage.apply(b, {'remove': ['00001002']})
        v1 = garage._view(fl.Save(out).text(money.SEC_INV))
        self.assertFalse(sub & {r['guid'] for r in v1['rows']})      # none of the subtree's guids remain
        # the chavos (also has a trunk) is wholly intact
        chavos = next(r for r in v1['vehicles'] if (r['cols'][garage.V_KEY] & M32) == 0x1001)
        self.assertEqual(sum(1 for r in v1['rows'] if r['parent_guid'] == chavos['guid']), 1)

    def test_idempotent(self):
        b = self.three()
        # a key no car has: a clean no-op
        self.assertEqual(garage.apply(b, {'remove': ['0000dead']}), (b, []))
        out, _ = garage.apply(b, {'remove': ['00001002']})
        again, log = garage.apply(out, {'remove': ['00001002']})     # removing it a second time changes nothing
        self.assertEqual(again, out)
        self.assertEqual(log, [])

    def test_remove_by_spot_id_for_a_car_with_no_record(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0}])   # SaveKey 0: no record
        sid = garage.read(b)['vehicles'][0]['spotId']
        self.assertIn(':', sid)
        out, log = garage.apply(b, {'remove': [sid]})
        self.assertEqual(keys(out), [])
        self.assertEqual(records(out), [])
        self.assertEqual([x['step'] for x in log], ['remove'])
        garage._view(fl.Save(out).text(money.SEC_INV))

    def test_removing_a_middle_car_renumbers_parents_and_items(self):
        b = self.three()
        out, _ = garage.apply(b, {'remove': ['00001001']})           # the first car, in the middle of ParentGuids
        v = garage._view(fl.Save(out).text(money.SEC_INV))           # passes: Items multiset and parent indices consistent
        self.assertEqual(keys(out), ['00001002', '00001003'])
        # the kept cars still point at their own garage rows
        for r in v['vehicles']:
            self.assertIsNotNone(v['by_guid'].get(r['parent_guid']))


class RoundTrip(unittest.TestCase):
    """At the inventory-text level (no stats/compendium): adding rows then removing that car returns the exact bytes."""
    def _add_then_remove(self, cars, model):
        b = tu._make_garage_save(cars)
        s = fl.Save(b)
        t = s.text(money.SEC_INV)
        v = garage._view(t)
        ctx = garage._context(s, v)
        before = {r['guid'] for r in v['vehicles']}
        req = garage._choice({'add': [{'model': '%08x' % H[model]}]})
        gives, adds = garage._plan(req, v, ctx)
        rows, recs, objects = garage._build(v, ctx, gives, adds)
        t2, *_ = garage._write_inventory(t, v, rows)
        v2 = garage._view(t2)
        added = next(r for r in v2['vehicles'] if r['guid'] not in before)
        lay = garage._remove_layout(v2, garage._subtree(v2, added['guid']))
        t3 = garage._remove_inventory(t2, v2, lay)
        return t, t3

    def test_add_then_remove_restores_the_inventory_bytes(self):
        for cars in ([{'model': 'chavosxs', 'spot': 0, 'key': 0x2001}],
                     [{'model': 'chavosxs', 'spot': 0, 'key': 0x2001, 'kids': [TRUNK]},
                      {'model': 'comet7', 'spot': 2, 'key': 0x2003}]):
            t, t3 = self._add_then_remove(cars, 'tulip')
            self.assertEqual(t3, t)


class Refusals(unittest.TestCase):
    def test_a_shared_record_is_refused(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x5001},
                                  {'model': 'tulip', 'spot': 1, 'key': 0x5001}])   # two rows, one SaveKey
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'remove': ['00005001']})
        self.assertEqual(str(e.exception), 'record_shared')

    def test_a_part_outside_the_main_and_vehicle_lists_is_refused(self):
        # inject a weapon-list (list 3) row under the car: no game save has one, so remove refuses rather than touch it
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x6001, 'kids': [TRUNK]}])
        s = fl.Save(b)
        payload = fl.payload(s.text(money.SEC_INV), money.SEC_INV)
        inv0 = payload[garage.K_INVS][0]
        vg = inv0[garage.K_VEH][garage.G]['$data'][0]                 # the vehicle guid (already a parent: it has a trunk)
        pidx = inv0[money.K_PARENTS]['$data'].index(vg)
        L3 = inv0[money.K_SUBLISTS[1]]
        n3 = len(L3[garage.G]['$data'])
        L3[garage.G]['$data'].append((0x1122334400000000) | 0xBEEF)
        L3[garage.P]['$data'].append(pidx)
        L3[garage.I]['$data'].append(garage.J('weapon_pistol'))
        L3[garage.S]['$data'].append(garage.J('slotid_trunk'))
        L3[garage.Q]['$data'].append(1)
        L3[garage.F].append(False)
        inv0[money.K_ITEMS]['$data'].append((n3 << 4) | 3)
        s.set_text(money.SEC_INV, synth.code_section(money.SEC_INV, payload))
        bad = s.build()
        garage._view(fl.Save(bad).text(money.SEC_INV))               # the crafted save itself is well-formed
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(bad, {'remove': ['00006001']})
        self.assertEqual(str(e.exception), 'remove_unsupported')

    def test_a_damaged_inventory_is_refused(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x7001}])
        s = fl.Save(b)
        t = s.text(money.SEC_INV)
        mark = b'"%s":{"$content":"int_array","$data":[' % money.K_ITEMS.encode()
        s.set_text(money.SEC_INV, t.replace(mark, mark + b'9999999,', 1))   # a stray Items entry
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(s.build(), {'remove': ['00007001']})
        self.assertIn(str(e.exception), ('inventory_damaged', 'garage_layout'))

    def test_bad_requests(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x8001}])
        for bad in ({'remove': 'notalist'}, {'remove': [123.5]}, {'remove': ['zzzzzzzz']},
                    {'remove': ['abcd:9']}, {'replace': [{'key': '00008001'}]},
                    {'replace': [{'model': '16186345'}]}, {'replace': 'x'}):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(b, bad)
            self.assertEqual(str(e.exception), 'bad_request', repr(bad))
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'replace': [{'key': '00008001', 'model': 'ffffffff'}]})
        self.assertEqual(str(e.exception), 'unknown_model')

    def test_remove_and_replace_naming_the_same_car_is_refused(self):
        b = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x9001}])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'remove': ['00009001'], 'replace': [{'key': '00009001', 'model': '16186345'}]})
        self.assertEqual(str(e.exception), 'bad_request')


@unittest.skipUnless(os.path.exists(REAL), 'the real decrypted save is not on this machine')
class RealSave(unittest.TestCase):
    """A whole-save check on one of the owner's decrypted saves (every section present), as the dev test does."""
    def setUp(self):
        self.b = open(REAL, 'rb').read()
        self.r = garage.read(self.b)
        self.gar = [v for v in self.r['vehicles'] if v['where'] == 'garage' and v['key']]
        self.model = next(c['model'] for c in self.r['catalogue']
                          if not c['owned'] and c['donor'] and not c['donor']['upgrades'] and c['tag'] == 'garage_seen')

    def test_remove_changes_only_the_inventory_and_records(self):
        target = self.gar[0]
        out, log = garage.apply(self.b, {'remove': [target['key']]})
        a, c = sections(self.b), sections(out)
        self.assertEqual({h for h in a if a[h] != c.get(h)}, {money.SEC_INV, garage.SEC_VEH})
        r2 = garage.read(out)
        self.assertNotIn(target['key'], [v['key'] for v in r2['vehicles']])
        self.assertEqual(len(r2['vehicles']), len(self.r['vehicles']) - 1)
        for other in self.gar[1:]:                                   # every other garage car and its record intact
            self.assertIn(other['key'], [v['key'] for v in r2['vehicles']])
        self.assertEqual([x['key'] for x in log if x['step'] == 'remove'], [target['key']])
        garage._view(fl.Save(out).text(money.SEC_INV))
        self.assertEqual(garage.apply(out, {'remove': [target['key']]}), (out, []))   # idempotent

    def test_add_then_remove_restores_the_inventory_and_records(self):
        # self.model is garage_seen, so auto now writes no record (the game rebuilds the car); ask for the donor record
        # explicitly so this still exercises the record round trip -- add writes the record, remove takes it back out
        addout, _ = garage.apply(self.b, {'add': [{'model': self.model, 'record': 'donor'}]})
        added = [v['key'] for v in garage.read(addout)['vehicles'] if v['key'] not in [x['key'] for x in self.r['vehicles']]]
        self.assertEqual(len(added), 1)
        rmout, _ = garage.apply(addout, {'remove': [added[0]]})
        a, c = sections(self.b), sections(rmout)
        self.assertEqual(a[money.SEC_INV], c[money.SEC_INV])         # the inventory returns to the exact bytes
        self.assertEqual(a[garage.SEC_VEH], c[garage.SEC_VEH])       # and so do the records

    def test_replace_puts_the_model_in_the_freed_spot(self):
        target = self.gar[0]
        out, log = garage.apply(self.b, {'replace': [{'key': target['key'], 'model': self.model}]})
        r2 = garage.read(out)
        self.assertNotIn(target['key'], [v['key'] for v in r2['vehicles']])
        self.assertEqual(len(r2['vehicles']), len(self.r['vehicles']))   # one out, one in
        new = [v for v in r2['vehicles'] if v['model'] == self.model and v['spotId'] == target['spotId']]
        self.assertTrue(new, 'the replacement should stand in the freed spot')
        self.assertEqual([x.get('step') for x in log if x.get('step') in ('remove', 'vehicle')], ['remove', 'vehicle'])
        garage._view(fl.Save(out).text(money.SEC_INV))


if __name__ == '__main__':
    unittest.main()
