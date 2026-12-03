"""A garment hash looked up (engine/equip.py), on the vest test's small synthetic save (nothing here comes from a real save):
hash parsing and resolution (0xD63D6549 is Jason's gloves: the slot hash is joaat('slotid_wardrobe_gloves')), what a save
says of it, and the state a garment is written with."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth
import equip as E
import featurelib as fl
import money as M
import player as P
import test_vest_state as V

J = M.joaat
GLOVES, GLOVE_SLOT = 0xd63d6549, J('slotid_wardrobe_gloves')
LUCIA_GLOVES = 0x51a1206f
LEG_SLOT = J('slotid_wardrobe_lower_layer_02')                # every garment seen worn at this slot is BASE
LEGS = [e for e in E.items.ITEMS.values() if e['k'] == 'clothing' and int(e['s'], 16) == LEG_SLOT and e['c'] == 'J'][:2]
LEG_A, LEG_B = (int(e['id'], 16) for e in LEGS)


def make(jason_rows, jason_outfit=(), lucia_rows=()):
    return V.save(V.character('lucia'), V.character('jason', outfit=jason_outfit), list(lucia_rows), list(jason_rows))


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


def parts(b):
    s = fl.Save(b)
    return s.text(P.LOOKS), s.text(M.SEC_INV)


class Resolve(unittest.TestCase):
    def test_hash_parsing(self):
        for x in ('0xD63D6549', 'd63d6549', ' 0xd63d6549 ', GLOVES):
            self.assertEqual(E.parse_hash(x), GLOVES)
        for bad in ('', '0x', 'xyz', '0x1FFFFFFFF', 0, -1, 1 << 32, None, True, 1.5, '0xd63d65490'):
            self.assertEqual(code(lambda: E.parse_hash(bad)), 'bad_hash', bad)

    def test_the_gloves(self):
        r = E.resolve(GLOVES)
        self.assertTrue(r['known'])
        self.assertEqual((r['slot'], r['slotName'], r['who'], r['cat']), ('f5da1b9e', 'slotid_wardrobe_gloves', ['jason'], 'bags'))
        self.assertIn('edited', r['tags'])                      # only seen in edited saves: no game-written save shows it
        self.assertEqual(r['name'], 'garment_s01_glovessports_mr1_001_002')   # joaat(name) == the hash
        self.assertEqual(E.resolve(LUCIA_GLOVES)['name'], 'garment_s01_glovessports_fr1_001_001')
        self.assertFalse(r['verified'])
        self.assertEqual(E.resolve(LUCIA_GLOVES)['who'], ['lucia'])

    def test_unknown_and_vest(self):
        self.assertFalse(E.resolve(0x12345678)['known'])
        v = E.resolve(P.VEST['jason'])
        self.assertTrue(v['verified'] and v['who'] == ['jason'])


class Inspect(unittest.TestCase):
    def test_status(self):
        b = make([(GLOVES, GLOVE_SLOT, False)])
        r = E.inspect(b, 'jason', '0xD63D6549')
        self.assertEqual((r['owned'], r['status'], r['compatible']), (True, 'owned', True))
        self.assertEqual(E.inspect(b, 'lucia', GLOVES)['compatible'], False)
        self.assertEqual(E.inspect(make([]), 'jason', GLOVES)['status'], 'not_owned')
        half = make([(GLOVES, GLOVE_SLOT, False)], jason_outfit=(GLOVES,))       # in the kits, row not flagged: one mark
        self.assertEqual(E.inspect(half, 'jason', GLOVES)['status'], 'half')
        # flagged with no kit: what a game-written save does for a slot it keeps elsewhere (Lucia's hat and glasses,
        # in $0xcabbe057): worn, and equip refuses the slot
        elsewhere = E.inspect(make([(GLOVES, GLOVE_SLOT, True)]), 'jason', GLOVES)
        self.assertEqual((elsewhere['status'], elsewhere['keptElsewhere']), ('worn', True))

    def test_a_save_it_cant_read(self):
        s = fl.Save(make([]))
        s.set_text(M.SEC_INV, synth.code_section(M.SEC_INV, {}))
        self.assertEqual(code(lambda: E.inspect(s.build(), 'jason', GLOVES)), 'equip_layout')


class State(unittest.TestCase):
    def test_state_name_comes_from_evidence(self):
        s = fl.Save(make([(GLOVES, GLOVE_SLOT, False)], jason_outfit=(GLOVES,)))
        t = s.text(P.LOOKS)
        self.assertEqual(E.state_for(t, 'jason', GLOVES, GLOVE_SLOT, {})[0], P.KIT_BASE)          # its own state in the save
        self.assertEqual(E.state_for(t, 'jason', LEG_A, LEG_SLOT, {})[0], P.KIT_BASE)             # every garment there is BASE
        shoes = J('slotid_wardrobe_footwear_02')
        self.assertIsNone(E.state_for(t, 'jason', 0x12345678, shoes, {})[0])                      # other states there: no guess


if __name__ == '__main__':
    unittest.main()
