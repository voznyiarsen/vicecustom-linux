# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Moving and swapping parked cars between owned garage spots (garage.py _plan_moves / _write_moves)."""
import unittest

import synth
import featurelib as fl
import garage as g
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save


def _two_garage_save():
    """Synthetic save with two owned indoor garages and two parked cars."""
    gs = fl.Save(_make_garage_save([]))
    comp = fl.Save(veh_save())
    base = synth.container(
        [(h, gs.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
        [(e[0], d) for e, d in zip(comp.ents, comp.secs)]
    )
    info = g.read(base)
    # Give a second standard indoor garage if the synthetic save only owns one
    owned_g = [p for p in info['properties'] if p.get('owned') and p.get('kind') == 'garage']
    extra_prop = next(
        p['id'] for p in info['properties']
        if not p.get('owned') and p.get('kind') == 'garage' and not p.get('experimental')
    )
    if len(owned_g) < 2:
        base, _ = g.apply(base, {'properties': {'give': [extra_prop]}})
        info = g.read(base)
    # Ensure at least two parked cars in different garages and at least one empty indoor spot
    indoor_spots = [s for s in info['spots'] if not s.get('ambient') and s.get('free')]
    parked = [v for v in info['vehicles'] if v.get('where') == 'garage' and v.get('spotId') and ':ambient:' not in v['spotId']]
    if len(parked) < 2:
        spot0 = indoor_spots[0]
        spot1 = next(s for s in indoor_spots[1:] if s['property'] != spot0['property'])
        models = [m['model'] for m in info['catalogue'] if m.get('tag') == 'garage_seen' and not m.get('noRecord')][:2]
        adds = [{'model': models[0], 'spot': spot0['id']}, {'model': models[1], 'spot': spot1['id']}]
        base, _ = g.apply(base, {'add': adds})
        info = g.read(base)
    # Ensure at least one free indoor spot exists in a different garage than parked[0]
    parked = [v for v in info['vehicles'] if v.get('where') == 'garage' and v.get('spotId') and ':ambient:' not in v['spotId']]
    used = {v['spotId'] for v in parked}
    free_other = [s for s in info['spots'] if not s.get('ambient') and s['id'] not in used and s['property'] != parked[0]['property']]
    if not free_other:
        third = next(
            p['id'] for p in info['properties']
            if not p.get('owned') and p.get('kind') == 'garage' and not p.get('experimental')
        )
        base, _ = g.apply(base, {'properties': {'give': [third]}})
    return base


class GarageMoves(unittest.TestCase):
    def setUp(self):
        self.base = _two_garage_save()
        self.info = g.read(self.base)
        self.parked = [
            v for v in self.info['vehicles']
            if v.get('where') == 'garage' and v.get('spotId') and ':ambient:' not in v['spotId']
        ]
        used = {v['spotId'] for v in self.parked}
        self.car0 = self.parked[0]
        self.car1 = next(v for v in self.parked[1:] if v['property'] != self.car0['property'])
        self.empty = next(
            s['id'] for s in self.info['spots']
            if not s.get('ambient') and s['id'] not in used and s['property'] != self.car0['property']
        )

    def test_move_to_empty_spot(self):
        out, log = g.apply(self.base, {'moves': [{'from': self.car0['spotId'], 'to': self.empty}]})
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['step'], 'move')
        info = g.read(out)
        self.assertEqual(len(info['vehicles']), len(self.info['vehicles']))
        moved = [v for v in info['vehicles'] if v.get('spotId') == self.empty]
        self.assertEqual(len(moved), 1)
        self.assertEqual(moved[0]['guid'], self.car0['guid'])
        self.assertEqual(moved[0]['key'], self.car0['key'])
        self.assertFalse([v for v in info['vehicles'] if v.get('spotId') == self.car0['spotId']])

    def test_swap_two_parked_cars(self):
        out, log = g.apply(self.base, {'moves': [{'from': self.car0['spotId'], 'to': self.car1['spotId']}]})
        self.assertEqual(len(log), 2)
        info = g.read(out)
        self.assertEqual(len(info['vehicles']), len(self.info['vehicles']))
        at0 = [v for v in info['vehicles'] if v.get('spotId') == self.car0['spotId']]
        at1 = [v for v in info['vehicles'] if v.get('spotId') == self.car1['spotId']]
        self.assertEqual(len(at0), 1)
        self.assertEqual(len(at1), 1)
        self.assertEqual(at0[0]['guid'], self.car1['guid'])
        self.assertEqual(at1[0]['guid'], self.car0['guid'])

    def test_chained_moves(self):
        out, log = g.apply(self.base, {'moves': [
            {'from': self.car0['spotId'], 'to': self.empty},
            {'from': self.car1['spotId'], 'to': self.car0['spotId']},
        ]})
        self.assertEqual(len(log), 2)
        info = g.read(out)
        self.assertTrue(any(v.get('spotId') == self.empty and v['guid'] == self.car0['guid'] for v in info['vehicles']))
        self.assertTrue(any(v.get('spotId') == self.car0['spotId'] and v['guid'] == self.car1['guid'] for v in info['vehicles']))
        self.assertFalse(any(v.get('spotId') == self.car1['spotId'] for v in info['vehicles']))

    def test_same_spot_noop(self):
        out, log = g.apply(self.base, {'moves': [{'from': self.car0['spotId'], 'to': self.car0['spotId']}]})
        self.assertEqual(out, self.base)
        self.assertEqual(log, [])

    def test_refusals(self):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.base, {'moves': [{'from': self.empty, 'to': self.car0['spotId']}]})
        self.assertEqual(str(e.exception), 'stale_item')

        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.base, {'moves': [{'from': 'bad', 'to': self.empty}]})
        self.assertEqual(str(e.exception), 'bad_spot')

        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.base, {'moves': [{'from': self.car0['spotId'], 'to': f"{self.car0['property']}:ambient:0"}]})
        self.assertEqual(str(e.exception), 'experimental_only')


if __name__ == '__main__':
    unittest.main()
