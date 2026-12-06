"""Tattoos the parlours no longer sell (engine/tattoos.py): Jason's Wreath. The choice checks run everywhere; the writes
run on players' game-written saves on the development machine (skipped where they aren't): saves/SARC0005 (1), whose
Jason owns the Wreath (Colored) as the game wrote it, and saves/SARC0000 (2), whose Jason has 16 other tattoos."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import guns
import money
import tattoos as TT

SAVES = '/home/helm/projects/gta-6-save/saves/'
OWNS = SAVES + 'SARC0005 (1)'          # Jason owns f2fb1fc8 (game-written)
OTHER = SAVES + 'SARC0000 (2)'         # Jason owns 16 tattoos, not the Wreath
COLORED, SHADED, LABEL = 'f2fb1fc8', '444bc268', '82b672d2'


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)


def tattoo_rows(b, who='jason'):
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    inv = invs[guns.NTH[who]]
    L = inv[guns.LISTS[0]]
    col = lambda k: L[k]['$data'] if isinstance(L[k], dict) else L[k]
    return [(i & fl.M32, q, f) for i, s, q, f in zip(col(money.K_ITEM), col(money.K_SLOT), col(money.K_QTY), col(money.K_FLAG))
            if s & fl.M32 == TT.SLOT]


def look_kits(b, who='jason'):
    pl = fl.payload(fl.Save(b).text(TT.LOOKS), TT.LOOKS)
    e = next(x for x in pl[TT.K_OUTFITS] if int((x['$key']['$data'] if isinstance(x['$key'], dict) else x['$key']), 16) == TT.P.OUTFIT_KEY[who])
    return {int((r['$key']['$data'] if isinstance(r['$key'], dict) else r['$key']), 16): r[TT.K_KITS] for r in e[TT.K_SAVED]}


class Choice(unittest.TestCase):
    def test_only_the_wreath_for_jason(self):
        self.assertEqual(TT._choice({'add': [{'owner': 'jason', 'item': COLORED}]}), [('jason', 0xf2fb1fc8)])
        self.assertEqual(code(lambda: TT._choice({'add': [{'owner': 'lucia', 'item': COLORED}]})), 'not_offered')
        self.assertEqual(code(lambda: TT._choice({'add': [{'owner': 'jason', 'item': 'daf5130d'}]})), 'not_offered')   # Vice Wreath, still sold
        self.assertEqual(code(lambda: TT._choice({'add': [{'owner': 'jason', 'item': 'zz'}]})), 'bad_request')
        self.assertEqual(code(lambda: TT._choice({'add': [{'owner': 'jason'}]})), 'bad_request')
        self.assertEqual(code(lambda: TT._choice([])), 'bad_request')

    def test_the_players_hash_is_the_text_label_not_an_item(self):
        # 0x82B672D2 is the "Wreath" text label of all three items: never written as a tattoo
        self.assertEqual(code(lambda: TT._choice({'add': [{'owner': 'jason', 'item': LABEL}]})), 'not_offered')
        self.assertNotIn(0x82b672d2, TT.OFFER)

    def test_three_styles_one_seen(self):
        self.assertEqual({o['style'] for o in TT.OFFER.values()}, {'Colored', 'Shaded', 'Outline'})
        self.assertEqual([o['id'] for o in TT.OFFER.values() if o['seen']], [COLORED])


@unittest.skipUnless(os.path.exists(OWNS) and os.path.exists(OTHER), "the players' saves aren't on this machine")
class GameSaves(unittest.TestCase):
    def test_read_matches_the_game_written_save(self):
        r = TT.read(open(OWNS, 'rb').read())
        self.assertIsNone(r['problem'])
        o = {x['id']: x for x in r['offer']}
        self.assertTrue(o[COLORED]['owned'] and o[COLORED]['worn'])
        self.assertFalse(o[SHADED]['owned'] or o[SHADED]['worn'])

    def test_written_as_the_game_writes_its_own(self):
        b = open(OTHER, 'rb').read()
        before = tattoo_rows(b)
        out, log = TT.apply(b, {'add': [{'owner': 'jason', 'item': COLORED}]})
        after = tattoo_rows(out)
        self.assertEqual(after[:len(before)], before)
        self.assertEqual(after[len(before):], [(0xf2fb1fc8, 1, False)])          # qty 1, not equipped
        kits = look_kits(out)
        for rec in TT.LOOK_RECORDS:
            ids = [int(k[TT.K_KIT]['$data'], 16) for k in kits[rec]]
            self.assertEqual(ids.count(0xf2fb1fc8), 1)
            k = next(k for k in kits[rec] if int(k[TT.K_KIT]['$data'], 16) == 0xf2fb1fc8)
            self.assertEqual(int(k[TT.K_STATE]['$data'], 16), TT.BASE)
        self.assertNotIn(0xf2fb1fc8, [int(k[TT.K_KIT]['$data'], 16) for k in kits.get(0xa714bf1a, [])])
        # Lucia, the unlock lists and every other section are untouched
        s0, s1 = fl.Save(b), fl.Save(out)
        for e, t0, t1 in zip(s0.ents, s0.secs, s1.secs):
            if e[0] & fl.M32 not in (money.SEC_INV, TT.LOOKS):
                self.assertEqual(t0, t1)
        self.assertEqual(tattoo_rows(b, 'lucia'), tattoo_rows(out, 'lucia'))
        self.assertEqual(log[0]['looks'], ['%08x' % r for r in TT.LOOK_RECORDS])

    def test_again_changes_nothing(self):
        b = open(OTHER, 'rb').read()
        out, _ = TT.apply(b, {'add': [{'owner': 'jason', 'item': COLORED}]})
        self.assertEqual(TT.apply(out, {'add': [{'owner': 'jason', 'item': COLORED}]}), (out, []))
        b2 = open(OWNS, 'rb').read()                                             # owned in the game already
        self.assertEqual(TT.apply(b2, {'add': [{'owner': 'jason', 'item': COLORED}]}), (b2, []))

    def test_savedit_takes_it(self):
        import savedit
        b = open(OTHER, 'rb').read()
        out, log = savedit.apply(b, {'tattoos': {'add': [{'owner': 'jason', 'item': SHADED}]}})
        self.assertTrue(any(x.get('step') == 'tattoos' for x in log))
        self.assertTrue(next(o for o in TT.read(out)['offer'] if o['id'] == SHADED)['worn'])
