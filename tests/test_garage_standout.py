"""Standout picks use the selected recipe and keep the ordinary add route."""

import struct
import unittest
from unittest.mock import patch
import zlib

import synth  # noqa: F401
import featurelib as fl
import garage as g
import standout
import test_garage_upgrades as fixtures
from test_vehicles_all_discovered import veh_save


MODEL = g.J('tempesta')
PRESET = 0x12345678
SPEC = 0x11112222
PARTS = (0x12345670, 0x12345671)
RECIPE = {
    'model': MODEL, 'item': g.MODELS[MODEL]['item'], 'preset': PRESET, 'spec': SPEC,
    'kind': 'stock', 'parts_hex': '7056341271563412', 'children': g._vehicle_child_rows(MODEL),
    'name': 'Test Tempesta', 'source': 'synthetic', 'upgrades': [], 'note': '',
}


class Standout(unittest.TestCase):
    def test_explicit_spot_and_identity(self):
        base = fixtures._make_garage_save([])
        s = fl.Save(base)
        t = s.text(g.SEC_INV)
        view = g._view(t)
        ctx = g._context(s, view)
        spot = next(o['id'] for o in g.read(base)['spots'] if o['free'] and not o['experimental'])
        pick = {'model': fl.hexid(MODEL), 'standout': fl.hexid(PRESET), 'spot': spot}
        with patch.object(standout, 'recipes', return_value={(MODEL, PRESET): RECIPE}):
            with self.assertRaisesRegex(fl.FeatureError, '^bad_spot$'):
                g._choice({'add': [dict(pick, spot=None)]})
            req = g._choice({'add': [pick]})
            gives, adds = g._plan(req, view, ctx)
            rows, recs, _ = g._build(view, ctx, gives, adds)
            self.assertEqual(len(recs), 1)
            key, donor, _ = recs[0]
            raw, _ = g._record_raw_bytes(donor)
            self.assertEqual(g.record_words(raw), PARTS)
            t2, *_ = g._write_inventory(t, view, rows)
            s.set_text(g.SEC_INV, t2)
            vt = s.text(g.SEC_VEH)
            s.set_text(g.SEC_VEH, g._write_records(vt, recs))
            stored = g._view(t2)
            stored_ctx = g._context(s, stored)
            self.assertEqual(g._plan(req, stored, stored_ctx), ([], []))
            self.assertEqual(stored['vehicles'][0]['cols'][g.V_KEY] & g.M32, key)
            self.assertEqual(stored['vehicles'][0]['cols'][g.V_PRESET] & g.M32, PRESET)
            for other in (dict(RECIPE, spec=0x33334444), dict(RECIPE, parts_hex='70563412')):
                with patch.object(standout, 'recipes', return_value={(MODEL, PRESET): other}):
                    with self.assertRaisesRegex(fl.FeatureError, '^spot_taken$'):
                        g._plan(g._choice({'add': [pick]}), stored, stored_ctx)
            normal = g._choice({'add': [{'model': fl.hexid(MODEL), 'spot': spot}]})
            self.assertEqual(g._plan(normal, stored, stored_ctx), ([], []))

    def test_local_recipe_can_keep_zero_saved_preset_and_its_own_plate(self):
        base = fixtures._make_garage_save([])
        save = fl.Save(base)
        view = g._view(save.text(g.SEC_INV))
        ctx = g._context(save, view)
        spot = next(o['id'] for o in g.read(base)['spots'] if o['free'] and not o['experimental'])
        pick = {'model': fl.hexid(MODEL), 'standout': fl.hexid(PRESET), 'spot': spot}
        recipe = dict(RECIPE, original_presets=0, plate='EXP  123')
        with patch.object(standout, 'recipes', return_value={(MODEL, PRESET): recipe}):
            req = g._choice({'add': [pick]})
            gives, adds = g._plan(req, view, ctx)
            rows, recs, _ = g._build(view, ctx, gives, adds)
            self.assertEqual(recs[0][2], b'EXP  123')
            text, *_ = g._write_inventory(save.text(g.SEC_INV), view, rows)
            self.assertEqual(g._view(text)['vehicles'][0]['cols'][g.V_PRESET], 0)

    def test_standout_add_removes_trackers_from_both_donor_formats(self):
        parts = (PARTS[0], 0x3a402c7e, PARTS[1], 0xbcd8a25f, PARTS[0])
        stock = dict(RECIPE, parts_hex=struct.pack('<5I', *parts).hex())
        raw, _ = g._stock_record_raw(stock, footer=0x12345678)
        raw = raw[:24] + b'\x12\x34' + raw[26:]
        donor = dict(RECIPE, kind='donor', hex=raw.hex(), crc=zlib.crc32(raw))
        garage = fl.Save(fixtures._make_garage_save([]))
        compendium = fl.Save(veh_save())
        base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                               [(entry[0], data) for entry, data in zip(compendium.ents, compendium.secs)])
        spot = next(o['id'] for o in g.read(base)['spots'] if o['free'] and not o['experimental'])
        pick = {'model': fl.hexid(MODEL), 'standout': fl.hexid(PRESET), 'spot': spot}
        for recipe in (stock, donor):
            with self.subTest(kind=recipe['kind']), patch.object(standout, 'recipes', return_value={(MODEL, PRESET): recipe}):
                original, _ = g._record_raw_bytes(recipe)
                saved, _ = g.apply(base, {'add': [pick]})
                entries = fl.payload(fl.Save(saved).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
                record, = (g._record_raw(entry) for entry in entries)
                self.assertEqual(g.record_words(record), PARTS + (PARTS[0],))
                self.assertEqual(record[4:30], original[4:30])
                self.assertEqual(record[g.record_plate(record)[1] - 12:], original[g.record_plate(original)[1] - 12:])
                self.assertEqual(g.record_words(g._record_raw_bytes(recipe)[0]), parts)
                self.assertEqual(g.apply(saved, {'add': [pick]}), (saved, []))
