"""teleport.py: where the player loads in. Both copies of the position (PlayerPed and ScriptInitialSpawn) are set to
one spot, each number replaced in place as '%.6f'; a save already there is left alone; a zeroed PlayerPed and a
character that isn't LastPlayerCharacter are refused; a custom position is checked against the map and lifted 1 m."""
import json
import math
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import money
import savedit
import teleport
import teleportdata

LUCIA, JASON = fl.joaat('player_lucia'), fl.joaat('player_jason')


def signed(h):
    return h - (1 << 32) if h >= 1 << 31 else h


def make(pos=(-3170.608154, -6655.684082, 3.280289), last=(-3170.608154, -6655.684082, 3.280289), model=LUCIA,
         last_char=None):
    """A save with PlayerPed and ScriptInitialSpawn written the way the game writes them (compact, '%.6f')."""
    p = '{"$x":%.6f,"$y":%.6f,"$z":%.6f}'
    ped = ('{"$0x7a47cb05":{"$0xe528fe31":{"$0x4e97df33":%d,"$0x0c928991":%s,"$0x2b1468f0":true,"$0x0834e1d0":155.306183,'
           '"$0x4802abf7":100.000000,"$0x1ab99a0d":772601983,"$0x1b02caf4":[]}}}' % (model, p % pos)).encode()
    spawn = ('{"$0x24d043f2":{"$0xec2a7ce9":{"$0x45a134ec":{"$0xdee94c27":{"$0x2118c848":%s,"$0x72f469e2":%d,'
             '"$0xf9c3b122":0,"$0x353ff1e9":0,"$0xebc4f380":0.000000,"$0x98775f68":1568021826,"$0x6bc7b5af":false,'
             '"$0x5e5ae6ce":1795510198},"$0x9e1e8a1b":[{"$0x5f0b1a1e":0,"$0x0d9b8d5c":0}]}}}}'
             % (p % last, signed(model if last_char is None else last_char))).encode()
    other = synth.code_section(0x765fb4e3, {'$0xc8893d05': 9})
    persist = synth.code_section(0x5399d3f4, {})           # world.apply looks for it, as every save has it
    return synth.container([(0x765fb4e3, other), (0x5399d3f4, persist), (teleport.PED, ped), (teleport.SPAWN, spawn)])


def positions(b):
    ents, secs, _, _, _ = money._load(b)
    ped = json.loads(secs[money._sec(ents, teleport.PED)])['$0x7a47cb05']['$0xe528fe31']['$0x0c928991']
    sp = json.loads(secs[money._sec(ents, teleport.SPAWN)])['$0x24d043f2']['$0xec2a7ce9']['$0x45a134ec']['$0xdee94c27']['$0x2118c848']
    return tuple((d['$x'], d['$y'], d['$z']) for d in (ped, sp))


class Read(unittest.TestCase):
    def test_reads_both_copies_and_the_character(self):
        r = teleport.read(make(last=(-3171.0, -6656.0, 3.3)))
        self.assertIsNone(r['problem'])
        self.assertEqual(r['character'], 'lucia')
        self.assertEqual(r['position'], {'x': -3171.0, 'y': -6656.0, 'z': 3.3})       # where the spawn script puts the player
        self.assertAlmostEqual(r['apart'], math.dist((-3170.608154, -6655.684082, 3.280289), (-3171.0, -6656.0, 3.3)), 2)
        self.assertEqual(r['area'], 'Leonida Keys')
        self.assertEqual(len(r['spots']), len(teleportdata.SPOTS))
        self.assertIn('distance', r['nearest'])
        self.assertEqual(r['risk'], 'experimental')

    def test_jason(self):
        self.assertEqual(teleport.read(make(model=JASON))['character'], 'jason')

    def test_zeroed_ped_is_refused(self):
        b = make(pos=(0, 0, 0), model=0)
        self.assertEqual(teleport.read(b)['problem'], 'teleport_no_player')
        with self.assertRaises(fl.FeatureError) as e:
            teleport.apply(b, {'spot': teleportdata.SPOTS[0][0]})
        self.assertEqual(str(e.exception), 'teleport_no_player')

    def test_other_character_is_refused(self):
        b = make(model=LUCIA, last_char=JASON)
        self.assertEqual(teleport.read(b)['problem'], 'teleport_character')
        with self.assertRaises(fl.FeatureError) as e:
            teleport.apply(b, {'spot': teleportdata.SPOTS[0][0]})
        self.assertEqual(str(e.exception), 'teleport_character')
        self.assertEqual(teleport.read(make(model=12345))['problem'], 'teleport_character')


class Apply(unittest.TestCase):
    def test_spot_sets_both_copies_in_place(self):
        b = make()
        spot = teleportdata.SPOTS[3]
        out, log = teleport.apply(b, {'spot': spot[0]})
        want = (spot[5], spot[6], spot[7])
        self.assertEqual(positions(out), (want, want))
        self.assertEqual(log[0]['label'], 'Load-in position')
        # only the six numbers changed: put the old ones back and the sections are as they were
        ents, secs, _, _, _ = money._load(b)
        ents2, secs2, _, _, _ = money._load(out)
        for h in (teleport.PED, teleport.SPAWN):
            old, new = secs[money._sec(ents, h)], secs2[money._sec(ents2, h)]
            for tok in (b'%.6f' % v for v in want):
                self.assertIn(tok, new)
            self.assertEqual(old.replace(b'-3170.608154', b'X').replace(b'-6655.684082', b'Y').replace(b'3.280289', b'Z'),
                             new.replace(b'%.6f' % want[0], b'X', 1).replace(b'%.6f' % want[1], b'Y', 1).replace(b'%.6f' % want[2], b'Z', 1))
        self.assertEqual(secs[0], secs2[0])

    def test_second_run_changes_nothing(self):
        out, _ = teleport.apply(make(), {'spot': teleportdata.SPOTS[0][0]})
        again, log = teleport.apply(out, {'spot': teleportdata.SPOTS[0][0]})
        self.assertIs(again, out)
        self.assertEqual(log, [])

    def test_only_one_copy_there_is_still_written(self):
        s = teleportdata.SPOTS[0]
        b = make(pos=(s[5], s[6], s[7]))                # the ped is there, the spawn position isn't
        out, log = teleport.apply(b, {'spot': s[0]})
        self.assertEqual(len(log), 1)
        self.assertEqual(positions(out)[1], (s[5], s[6], s[7]))

    def test_custom_is_lifted_one_metre(self):
        out, log = teleport.apply(make(), {'custom': {'x': -1000, 'y': 250.5, 'z': 4.25}})
        self.assertEqual(positions(out), ((-1000.0, 250.5, 5.25),) * 2)
        self.assertIn('Custom position', log[0]['to'])

    def test_custom_limits(self):
        b = make()
        for bad in ({'x': -7000.5, 'y': 0, 'z': 1}, {'x': 2000.1, 'y': 0, 'z': 1}, {'x': 0, 'y': -7401, 'z': 1},
                    {'x': 0, 'y': 5800.5, 'z': 1}, {'x': 0, 'y': 0, 'z': -21}, {'x': 0, 'y': 0, 'z': 1001}):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.apply(b, {'custom': bad})
            self.assertEqual(str(e.exception), 'out_of_range', bad)
        out, _ = teleport.apply(b, {'custom': {'x': -7000, 'y': 5800, 'z': 0}})     # the limits themselves are allowed
        self.assertEqual(positions(out)[0], (-7000.0, 5800.0, 1.0))

    def test_bad_requests(self):
        b = make()
        for bad in (None, 'spot', {}, {'spot': 'nowhere'}, {'spot': 3}, {'spot': teleportdata.SPOTS[0][0], 'custom': {}},
                    {'custom': {'x': 1, 'y': 2}}, {'custom': {'x': 1, 'y': 2, 'z': '3'}}, {'custom': {'x': True, 'y': 2, 'z': 3}},
                    {'custom': {'x': float('nan'), 'y': 2, 'z': 3}}, {'custom': {'x': 1, 'y': 2, 'z': 3, 'h': 0}}):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.apply(b, bad)
            self.assertEqual(str(e.exception), 'bad_request', bad)

    @unittest.skipUnless(savedit.TELEPORT, 'Teleport is held back from 1.49.0 (savedit.TELEPORT is off)')
    def test_through_savedit_world(self):
        spot = teleportdata.SPOTS[-1]
        out, log = savedit.apply(make(), {'world': {'teleport': {'spot': spot[0]}}})
        self.assertEqual(positions(out)[0], (spot[5], spot[6], spot[7]))
        self.assertTrue(any(x['label'] == 'Load-in position' for x in log))
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(make(pos=(0, 0, 0), model=0), {'world': {'teleport': {'spot': spot[0]}}})
        self.assertEqual(str(e.exception), 'teleport_no_player')


class Data(unittest.TestCase):
    def test_spots(self):
        ids = [s[0] for s in teleportdata.SPOTS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreater(sum(1 for s in teleportdata.SPOTS if s[4] == 'save'), 20)
        self.assertGreater(sum(1 for s in teleportdata.SPOTS if s[4] == 'ground'), 60)
        names = set()
        for sid, area, what, n, kind, x, y, z in teleportdata.SPOTS:
            self.assertIn(kind, ('save', 'ground'))
            self.assertEqual(area, teleportdata.area_of(x, y))
            self.assertTrue(-7500 < x < 2100 and -7500 < y < 7200 and 0 < z < 200, sid)
            if kind == 'ground':
                self.assertTrue(what and 1.5 <= z <= 31, sid)
            label = (area, teleport.label((sid, area, what, n, kind)))
            self.assertNotIn(label, names)                # every name in an area is different
            names.add(label)

    def test_labels(self):
        self.assertEqual(teleport.label(('a', 'Vice City', 'Hidden Charges', 0, 'save')), 'Save spot: Hidden Charges')
        self.assertEqual(teleport.label(('a', 'Vice City', '', 2, 'save')), 'Save spot 2')
        self.assertEqual(teleport.label(('a', 'Vice City', 'Bank', 3, 'ground')), 'Bank 3')

    def test_world_key(self):
        import app
        self.assertEqual('teleport' in app.WORLD_KEYS, savedit.TELEPORT)


class HeldBack(unittest.TestCase):
    """1.49.0 leaves Teleport out: the page doesn't draw it and the API refuses it, while teleport.py stays."""
    @unittest.skipIf(savedit.TELEPORT, 'Teleport is on')
    def test_refused_and_not_drawn(self):
        spot = teleportdata.SPOTS[-1]
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(make(), {'world': {'teleport': {'spot': spot[0]}}})
        self.assertEqual(str(e.exception), 'bad_request')
        js = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('const TELEPORT = false;', js)
        self.assertIn("${TELEPORT ? teleportGroup(s) : ''}", js)


if __name__ == '__main__':
    unittest.main()
