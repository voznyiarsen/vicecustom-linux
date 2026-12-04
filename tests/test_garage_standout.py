"""Standout adds through the normal Garage path, using synthetic saves."""

import struct
import unittest
from unittest.mock import patch

import synth
import copyedits
import featurelib as fl
import garage as g
import standout
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save


VALIANT = 0x1044926f, 0x1f500350
DUBSTA = 0x462fe277, 0x25520c8f


class Standout(unittest.TestCase):
    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        compendium = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(entry[0], data) for entry, data in zip(compendium.ents, compendium.secs)])
        self.garage = g.read(self.base)
        self.spot = next(o['id'] for o in self.garage['spots'] if o['free'] and not o['experimental'])

    def pick(self, model, preset):
        return {'model': fl.hexid(model), 'standout': fl.hexid(preset), 'spot': self.spot}

    def test_all_recipes_round_trip(self):
        self.assertEqual(len(self.garage['standouts']), 55)
        self.assertTrue(all('status' not in row for row in self.garage['standouts']))
        for (model, preset), recipe in standout.RECIPES.items():
            with self.subTest(vehicle=recipe['name']):
                choice = {'experimental': True, 'add': [self.pick(model, preset)]}
                out, log = g.apply(self.base, choice)
                save = fl.Save(out)
                view = g._view(save.text(g.SEC_INV))
                car, = view['vehicles']
                self.assertEqual(car['item'], recipe['item'])
                self.assertEqual(car['cols'][g.V_PRESET] & g.M32, recipe['saved_preset'])
                self.assertEqual(car['cols'][g.V_BITS], g.PARKED_BITS)
                children = tuple((r['item'], r['slot'], r['eq']) for r in view['kids'].get(car['guid'], ()))
                self.assertEqual(children, recipe['children'])
                record, = fl.payload(save.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
                key = car['cols'][g.V_KEY] & g.M32
                self.assertEqual(record[g.K_REC_ID], key)
                raw = g._record_raw(record)
                self.assertEqual(struct.unpack_from('<IIH', raw, 16), (recipe['spec'], model, g._record_number(key)))
                self.assertEqual(g.record_words(raw), recipe['parts'])
                self.assertFalse(standout.TRACKER_PARTS.intersection(recipe['parts']))
                self.assertFalse(standout.TRACKER_ITEMS.intersection(item for item, _, _ in children))
                self.assertTrue(all(slot != standout.tracker_slot(g.MODELS[model]['name']) for _, slot, _ in children))
                expected_plate = g.plate_bytes('VAL CIV') if (model, preset) == VALIANT else g.DONOR_BYTES
                self.assertEqual(g.record_plate(raw)[2], expected_plate)
                self.assertTrue(next(e for e in log if e.get('step') == 'vehicle')['experimental'])
                self.assertEqual(g.apply(out, choice), (out, []))
        self.assertEqual(standout.RECIPES[VALIANT]['saved_preset'], 0)
        self.assertEqual(standout.RECIPES[DUBSTA]['saved_preset'], DUBSTA[1])
        self.assertIn((0x4f10b237, 0xe5dea054, False), standout.RECIPES[DUBSTA]['children'])

    def test_experimental_and_explicit_spot_are_required(self):
        pick = self.pick(*VALIANT)
        with self.assertRaisesRegex(fl.FeatureError, '^experimental_only$'):
            g.apply(self.base, {'add': [pick]})
        for spot in (None, self.spot.rsplit(':', 1)[0], self.spot.replace(':', ':ambient:')):
            with self.subTest(spot=spot), self.assertRaisesRegex(fl.FeatureError, '^bad_spot$'):
                g.apply(self.base, {'experimental': True, 'add': [dict(pick, spot=spot)]})
        for extra in ({'record': 'none'}, {'police': True}):
            with self.subTest(extra=extra), self.assertRaisesRegex(fl.FeatureError, '^bad_request$'):
                g.apply(self.base, {'experimental': True, 'add': [dict(pick, **extra)]})

    def test_occupied_spot_requires_same_variant(self):
        pick = self.pick(*VALIANT)
        normal = {'model': pick['model'], 'spot': pick['spot']}
        out, _ = g.apply(self.base, {'add': [normal]})
        with self.assertRaisesRegex(fl.FeatureError, '^spot_taken$'):
            g.apply(out, {'experimental': True, 'add': [pick]})
        out, _ = g.apply(self.base, {'experimental': True, 'add': [pick]})
        self.assertEqual(g.apply(out, {'add': [normal]}), (out, []))
        with self.assertRaisesRegex(fl.FeatureError, '^spot_taken$'):
            g.apply(out, {'experimental': True, 'add': [self.pick(VALIANT[0], 0x6a3806d9)]})

    def test_only_ordinary_garages_already_in_the_save_are_eligible(self):
        ordinary = next(p for p in self.garage['properties'] if p['kind'] == 'garage' and not p['owned'])
        edition = next(p for p in self.garage['properties'] if p['kind'] == 'edition' and not p['owned'])
        opts = {'experimental': True}
        grant = {'give': [ordinary['id']]}
        pick = dict(self.pick(*VALIANT), spot=ordinary['id'] + ':0')
        with self.assertRaisesRegex(fl.FeatureError, '^bad_spot$'):
            g.apply(self.base, dict(opts, properties=grant, add=[pick]))
        owned, _ = g.apply(self.base, dict(opts, properties=grant))
        self.assertNotEqual(g.apply(owned, dict(opts, add=[pick]))[0], owned)

        owned, _ = g.apply(self.base, dict(opts, properties={'give': [edition['id']]}))
        spot = next(s['id'] for s in g.read(owned)['spots'] if s['property'] == edition['id'] and not s['ambient'])
        with self.assertRaisesRegex(fl.FeatureError, '^bad_spot$'):
            g.apply(owned, dict(opts, add=[dict(pick, spot=spot)]))
        self.assertNotEqual(g.apply(owned, dict(opts, add=[{'model': pick['model'], 'spot': spot}]))[0], owned)

    def test_invalid_recipe_fails_before_edits(self):
        recipe = standout.RECIPES[VALIANT]
        invalid = (
            {'item': 0}, {'spec': 0x11112222}, {'saved_preset': True},
            {'parts': ()}, {'parts': (-1,)}, {'parts': (0x100000000,)}, {'parts': (0xbcd8a25f,)},
            {'children': (recipe['children'][0],) * 2}, {'children': ((1, g.S_TRUNK, 0),)},
            {'children': ((1, g.S_PROPERTY, False),)}, {'children': ((0x24532939, 1, False),)},
            {'children': recipe['children'] + ((1, 2, False),)}, {'hex': ''},
        )
        with patch.object(g, '_apply_removes') as remove, patch.object(g, '_write_inventory') as write:
            for changes in invalid:
                with self.subTest(changes=changes):
                    with patch.dict(standout.RECIPES, {VALIANT: dict(recipe, **changes)}):
                        with self.assertRaisesRegex(fl.FeatureError, '^invalid_standout$'):
                            g.apply(self.base, {'experimental': True, 'add': [self.pick(*DUBSTA), self.pick(*VALIANT)],
                                                'remove': ['12345678']})
            remove.assert_not_called()
            write.assert_not_called()

    def test_copy_edits_leaves_the_standout_spot_for_the_player(self):
        normal = {'model': fl.hexid(DUBSTA[0]), 'spot': self.spot}
        skipped = []
        copied = copyedits._garage(self.base, {'experimental': True, 'add': [self.pick(*VALIANT), normal]}, skipped)
        self.assertEqual(copied, {'add': [{'model': normal['model']}]})
        self.assertEqual(skipped, [{'part': 'garage', 'label': 'Standout Vehicles', 'why': 'standout_needs_spot'}])
