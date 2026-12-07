# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Moving and swapping parked cars between owned garage spots (garage.py MOVING CARS: _plan_moves / _write_moves; pull
request #171 by huoadf). A move names the car (record id or row GUID) and the spot it goes to; a car standing there
takes the moved car's old spot. Only the vehicle row's Parent, SlotIds, ParkingSpots and Properties change, with
ParentGuids and every list's parent indices kept consistent; experimental only."""
import copy
import os
import unittest

import synth
import featurelib as fl
import garage as g
import money
from test_garage_upgrades import _make_garage_save, PREFIX
from test_vehicles_all_discovered import veh_save

M32 = 0xffffffff
EXP = {'experimental': True}
SARC5 = ('/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
         'sdimg_SAVEDATASARC0005/SARC0005')


def sections(b):
    s = fl.Save(b)
    return {e[0]: d for e, d in zip(s.ents, s.secs)}


def _with_parts(b):
    """The synthetic save with every section a whole save has for the garage (the compendium and stats too)."""
    gs, comp = fl.Save(b), fl.Save(veh_save())
    return synth.container([(h, gs.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] + [(e[0], d) for e, d in zip(comp.ents, comp.secs)])


def _patch_inv(b, fn):
    """The save with Lucia's parsed inventory changed by fn(inv), the rest as it was."""
    s = fl.Save(b)
    p = copy.deepcopy(fl.payload(s.text(g.SEC_INV), g.SEC_INV))
    fn(p[g.K_INVS][0])
    s.set_text(g.SEC_INV, synth.code_section(g.SEC_INV, p))
    return s.build()


def _add_wardrobe_row(inv):
    """A main-list container under the root and one wardrobe (list 4) row under it: a parent index after the garages',
    so a garage left empty shifts it."""
    main, ward = inv[money.K_MAIN], inv[money.K_SUBLISTS[2]]
    n = len(main[g.G]['$data'])
    cont, row = PREFIX | 900, PREFIX | 901
    for key, val in ((g.G, cont), (g.P, 0), (g.I, g.J('wardrobe_storage_test')), (g.S, g.J('slotid_storage')), (g.Q, 1)):
        main[key]['$data'].append(val)
    main[g.F].append(False)
    inv[money.K_PARENTS]['$data'].append(cont)
    pi = len(inv[money.K_PARENTS]['$data']) - 1
    for key, val in ((g.G, row), (g.P, pi), (g.I, g.J('outfit_test')), (g.S, g.J('slotid_outfit_test')), (g.Q, 1)):
        ward[key]['$data'].append(val)
    ward[g.F].append(False)
    inv[money.K_ITEMS]['$data'] += [(n << 4) | 1, (len(ward[g.G]['$data']) - 1) << 4 | 4]


def _set_bits(key, bits):
    def fn(inv):
        veh = inv[g.K_VEH]
        i = [x & M32 for x in veh[g.V_KEY]['$data']].index(key)
        veh[g.V_BITS]['$data'][i] = bits
    return fn


def car(info, key):
    return next(v for v in info['vehicles'] if v['key'] == key)


class Moves(unittest.TestCase):
    """A 2-spot garage (spots 0 and 1) and a 1-spot garage (spot 2 of the helper)."""
    def setUp(self):
        self.base = _with_parts(_make_garage_save([
            {'model': 'chavosxs', 'spot': 0, 'key': 0x1001},
            {'model': 'comet7', 'spot': 2, 'key': 0x1003}]))
        self.info = g.read(self.base)
        self.a, self.c = car(self.info, '00001001'), car(self.info, '00001003')
        self.g2, self.g1 = self.a['property'], self.c['property']

    def test_read_offers_parked_cars(self):
        self.assertTrue(self.a['moveEdit'])
        self.assertIsNone(self.a['moveWhy'])

    def test_move_into_a_free_spot_of_another_garage(self):
        out, log = g.apply(self.base, dict(EXP, moves=[{'key': '00001003', 'to': self.g2 + ':1'}]))
        self.assertEqual([(x['step'], x['from'], x['to'], x['experimental'], x['tested']) for x in log],
                         [('move', self.g1 + ':0', self.g2 + ':1', True, False)])
        moved = car(g.read(out), '00001003')
        self.assertEqual((moved['spotId'], moved['property'], moved['guid'], moved['plate']),
                         (self.g2 + ':1', self.g2, self.c['guid'], self.c['plate']))
        a, b = sections(self.base), sections(out)
        self.assertEqual({h for h in a if a[h] != b.get(h)}, {money.SEC_INV})    # nothing else in the save changes
        v0, v1 = g._view(a[money.SEC_INV]), g._view(b[money.SEC_INV])
        changed = {k for r0, r1 in zip(v0['vehicles'], v1['vehicles']) for k in r0['cols'] if r0['cols'][k] != r1['cols'][k]}
        self.assertLessEqual(changed, {g.P, g.S, g.V_PARK, g.V_PROP})

    def test_swap_with_the_car_in_that_spot(self):
        out, log = g.apply(self.base, dict(EXP, moves=[{'key': '00001001', 'to': self.g1 + ':0'}]))
        self.assertEqual(len(log), 2)
        info = g.read(out)
        self.assertEqual((car(info, '00001001')['spotId'], car(info, '00001003')['spotId']), (self.g1 + ':0', self.g2 + ':0'))

    def test_same_moves_again_change_nothing(self):
        for moves in ([{'key': '00001001', 'to': self.g1 + ':0'}],                       # a swap
                      [{'key': '00001003', 'to': self.g2 + ':1'}],                       # a move
                      [{'key': '00001001', 'to': self.g2 + ':1'}, {'key': '00001003', 'to': self.g2 + ':0'}]):   # a chain
            out, _ = g.apply(self.base, dict(EXP, moves=moves))
            self.assertEqual(g.apply(out, dict(EXP, moves=moves)), (out, []))
        self.assertEqual(g.apply(self.base, dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':0'}])), (self.base, []))

    def test_by_guid(self):
        out, _ = g.apply(self.base, dict(EXP, moves=[{'key': 'guid:' + self.a['guid'], 'to': self.g2 + ':1'}]))
        self.assertEqual(car(g.read(out), '00001001')['spotId'], self.g2 + ':1')

    def test_a_garage_left_empty_leaves_parent_guids_and_every_list_is_renumbered(self):
        base = _patch_inv(self.base, _add_wardrobe_row)
        v0 = g._view(fl.Save(base).text(g.SEC_INV))
        gar1 = v0['by_guid'][next(r for r in v0['vehicles'] if r['cols'][g.V_KEY] == 0x1003)['parent_guid']]['guid']
        ward0 = [r for r in v0['rows'] if r['list'] == 4]
        out, _ = g.apply(base, dict(EXP, moves=[{'key': '00001003', 'to': self.g2 + ':1'}]))
        v1 = g._view(fl.Save(out).text(g.SEC_INV))
        self.assertNotIn(gar1, v1['parents'])
        ward1 = [r for r in v1['rows'] if r['list'] == 4]
        self.assertEqual([r['parent_guid'] for r in ward1], [r['parent_guid'] for r in ward0])
        self.assertEqual(ward1[0]['parent'], ward0[0]['parent'] - 1)
        # and back: the garage gets its first car again, appended to ParentGuids as an add does
        back, _ = g.apply(out, dict(EXP, moves=[{'key': '00001003', 'to': self.g1 + ':0'}]))
        v2 = g._view(fl.Save(back).text(g.SEC_INV))
        self.assertEqual(v2['parents'][-1], gar1)
        self.assertEqual(car(g.read(back), '00001003')['spotId'], self.g1 + ':0')

    def test_after_remove_into_the_freed_spot(self):
        out, log = g.apply(self.base, dict(EXP, remove=['00001003'], moves=[{'key': '00001001', 'to': self.g1 + ':0'}]))
        self.assertEqual([x['step'] for x in log], ['remove', 'move'])
        self.assertEqual(car(g.read(out), '00001001')['spotId'], self.g1 + ':0')

    def test_a_spot_another_change_fills_is_refused(self):
        refused = self.refused
        refused(dict(EXP, replace=[{'key': '00001003', 'model': 'c1e908d2'}], moves=[{'key': '00001001', 'to': self.g1 + ':0'}]), 'spot_taken')
        refused(dict(EXP, add=[{'model': 'c1e908d2', 'spot': self.g2 + ':1'}], moves=[{'key': '00001003', 'to': self.g2 + ':1'}]), 'spot_taken')
        refused(dict(EXP, remove=['00001003'], moves=[{'key': '00001003', 'to': self.g2 + ':1'}]), 'stale_item')

    def refused(self, choice, code):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.base, choice)
        self.assertEqual(str(e.exception), code)

    def test_refusals(self):
        to = self.g2 + ':1'
        self.refused({'moves': [{'key': '00001001', 'to': to}]}, 'experimental_only')
        self.refused(dict(EXP, moves=[{'key': '0000beef', 'to': to}]), 'stale_item')
        self.refused(dict(EXP, moves=[{'from': self.g2 + ':0', 'to': to}]), 'bad_request')
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': to}, {'key': '1001', 'to': to}]), 'bad_request')
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': 'bad'}]), 'bad_spot')
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g2}]), 'bad_spot')             # no spot number
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':2'}]), 'bad_spot')      # a garage_02 has 2
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': self.g2 + ':ambient:0'}]), 'bad_spot')
        impound = next(fl.hexid(p) for p, x in g.PROPERTIES.items() if x['kind'] == 'impound')
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': impound + ':0'}]), 'bad_spot')
        other = next(p['id'] for p in self.info['properties'] if p['kind'] == 'garage' and not p['owned'])
        self.refused(dict(EXP, moves=[{'key': '00001001', 'to': other + ':0'}]), 'not_owned')

    def test_a_car_out_of_its_garage_stays(self):
        base = _patch_inv(self.base, _set_bits(0x1003, 0x420))
        self.assertEqual(car(g.read(base), '00001003')['moveWhy'], 'car_out')
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(base, dict(EXP, moves=[{'key': '00001003', 'to': self.g2 + ':1'}]))
        self.assertEqual(str(e.exception), 'read_only')
        with self.assertRaises(fl.FeatureError) as e:                # nor is it swapped away
            g.apply(base, dict(EXP, moves=[{'key': '00001001', 'to': self.g1 + ':0'}]))
        self.assertEqual(str(e.exception), 'spot_taken')


class SpecialCars(unittest.TestCase):
    def setUp(self):
        self.base = _with_parts(_make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}]))
        self.info = g.read(self.base)
        self.g2 = car(self.info, '00001001')['property']
        self.g1 = next(s['property'] for s in self.info['spots'] if s['property'] != self.g2)

    def test_an_aircraft_in_a_road_cars_slot_stays(self):
        out, _ = g.apply(self.base, dict(EXP, add=[{'model': 'b39b0ae6', 'slotModel': 'c1e908d2', 'spot': self.g1 + ':0'}]))
        lazer = next(v for v in g.read(out)['vehicles'] if v['slotModel'])
        self.assertEqual((lazer['moveEdit'], lazer['moveWhy']), (False, 'called_car'))
        for moves, code in (([{'key': lazer['key'], 'to': self.g2 + ':1'}], 'read_only'),
                            ([{'key': '00001001', 'to': self.g1 + ':0'}], 'spot_taken')):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(out, dict(EXP, moves=moves))
            self.assertEqual(str(e.exception), code)

    def test_an_edition_cars_spot_is_taken_and_the_edition_car_stays(self):
        out, _ = g.apply(self.base, dict(EXP, add=[{'model': '2bd3b846', 'edition': True, 'record': 'donor'}]))
        info = g.read(out)
        ed = next(v for v in info['vehicles'] if v['where'] == 'exclusive')
        self.assertEqual((ed['moveEdit'], ed['moveWhy']), (False, 'not_parked'))
        for moves, code in (([{'key': '00001001', 'to': ed['spotId']}], 'spot_taken'),
                            ([{'key': ed['key'], 'to': self.g2 + ':1'}], 'read_only')):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(out, dict(EXP, moves=moves))
            self.assertEqual(str(e.exception), code)


@unittest.skipUnless(os.path.exists(SARC5), 'the decrypted test save is not on this machine')
class RealSave(unittest.TestCase):
    """SARC0005: three standard garages, a safehouse, three edition garages, edition cars holding spots (the '90 Elegy
    in the safehouse's spot 3), an impounded car and two cars in storage."""
    def setUp(self):
        self.b = open(SARC5, 'rb').read()

    def test_move_and_swap_change_only_the_inventory(self):
        for moves in ([{'key': '958e300a', 'to': 'bb1c2bf6:0'}],          # the Chavos XS's garage left empty
                      [{'key': '958e300a', 'to': '72254fb4:1'}],          # a swap with the '72 Tulip
                      [{'key': '958e300a', 'to': '01c675fb:0'}]):         # into the safehouse's garage
            out, log = g.apply(self.b, dict(EXP, moves=moves))
            a, b = sections(self.b), sections(out)
            self.assertEqual({h for h in a if a[h] != b.get(h)}, {money.SEC_INV})
            self.assertEqual(car(g.read(out), '958e300a')['spotId'], moves[0]['to'])
            self.assertEqual(g.apply(out, dict(EXP, moves=moves)), (out, []))

    def test_spots_and_cars_that_cant_move(self):
        for moves, code in (([{'key': '958e300a', 'to': '01c675fb:2'}], 'spot_taken'),        # the Elegy's
                            ([{'key': '958e300a', 'to': '3a65e599:0'}], 'spot_taken'),        # the Dominator Buggy's
                            ([{'key': '958e300a', 'to': '01c675fb:ambient:0'}], 'bad_spot'),
                            ([{'key': 'f01edcde', 'to': '72254fb4:0'}], 'read_only'),         # impounded
                            ([{'key': '190407df', 'to': '72254fb4:0'}], 'read_only'),         # in storage
                            ([{'key': 'ef9a0620', 'to': '72254fb4:0'}], 'read_only')):        # an edition car
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.b, dict(EXP, moves=moves))
            self.assertEqual(str(e.exception), code, moves)


if __name__ == '__main__':
    unittest.main()
