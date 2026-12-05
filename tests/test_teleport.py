"""teleport.py: where the player loads in. Both copies of the position (PlayerPed and ScriptInitialSpawn) are set to
one spot, each number replaced in place as '%.6f'; a save already there is left alone; a zeroed PlayerPed and a
character that isn't LastPlayerCharacter are refused. A marker on the map takes its height from the 16 m ground grid
(ui/map/ground.bin.gz): the lowest walkable surface + 1 m, or the highest with 'upper'; water and places with no
walkable surface are refused. A custom position is checked against the same grid and lifted 1 m."""
import json
import math
import pathlib
import re
import shutil
import subprocess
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
        b, B = make(), teleport.bounds()
        self.assertEqual(B, {'x': (-9840.0, 2576.0), 'y': (-8192.0, 9712.0), 'z': (-100.0, 1000.0)})
        for bad in ({'x': B['x'][0] - 0.5, 'y': 0, 'z': 1}, {'x': B['x'][1] + 0.1, 'y': 0, 'z': 1}, {'x': -1000, 'y': B['y'][0] - 1, 'z': 1},
                    {'x': -1000, 'y': B['y'][1] + 0.5, 'z': 1}, {'x': -1000, 'y': 0, 'z': -101}, {'x': -1000, 'y': 0, 'z': 1001}):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.apply(b, {'custom': bad})
            self.assertEqual(str(e.exception), 'out_of_range', bad)

    def test_custom_needs_walkable_ground_and_a_height_above_it(self):
        b = make()
        x, y = Grid.find(lambda lo, hi: lo == teleport.WATER and hi == 0)
        with self.assertRaises(fl.FeatureError) as e:
            teleport.apply(b, {'custom': {'x': x, 'y': y, 'z': 5}})
        self.assertEqual(str(e.exception), 'teleport_water')
        g = teleport.ground(-1000.0, 250.5)
        with self.assertRaises(fl.FeatureError) as e:                    # more than 3 m under the lowest walkable surface
            teleport.apply(b, {'custom': {'x': -1000.0, 'y': 250.5, 'z': g['low'] - teleport.BELOW_M - 0.1}})
        self.assertEqual(str(e.exception), 'teleport_below_ground')
        out, _ = teleport.apply(b, {'custom': {'x': -1000.0, 'y': 250.5, 'z': g['low'] - teleport.BELOW_M}})   # the limit itself
        self.assertAlmostEqual(positions(out)[0][2], g['low'] - teleport.BELOW_M + teleport.LIFT, 5)

    def test_bad_requests(self):
        b = make()
        for bad in (None, 'spot', {}, {'spot': 'nowhere'}, {'spot': 3}, {'spot': teleportdata.SPOTS[0][0], 'custom': {}},
                    {'custom': {'x': 1, 'y': 2}}, {'custom': {'x': 1, 'y': 2, 'z': '3'}}, {'custom': {'x': True, 'y': 2, 'z': 3}},
                    {'custom': {'x': float('nan'), 'y': 2, 'z': 3}}, {'custom': {'x': 1, 'y': 2, 'z': 3, 'h': 0}},
                    {'marker': None}, {'marker': {'x': 1}}, {'marker': {'x': 1, 'y': 2, 'z': 3}}, {'marker': {'x': '1', 'y': 2}},
                    {'marker': {'x': -1000, 'y': 0, 'upper': 1}}, {'pin': {'x': -1000, 'y': 0}}):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.apply(b, bad)
            self.assertEqual(str(e.exception), 'bad_request', bad)

    @unittest.skipUnless(savedit.TELEPORT, 'Teleport is off (savedit.TELEPORT)')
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
            B = teleport.bounds()
            self.assertTrue(B['x'][0] < x < B['x'][1] and B['y'][0] < y < B['y'][1] and 0 < z < 200, sid)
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


class Grid(unittest.TestCase):
    """The ground grid (ui/map/ground.bin.gz, tools/gen_teleportmap.py) and ground() on it."""
    @staticmethod
    def find(test, step=1):
        """The middle of the first cell whose (low, high) codes pass test."""
        g = teleport.grid()
        for i in range(0, g['w'] * g['h'], step):
            if test(g['low'][i], g['high'][i]):
                r, c = divmod(i, g['w'])
                return g['x_min'] + c * g['cell'] + 8.0, g['y_max'] - r * g['cell'] - 8.0
        raise AssertionError('no such cell')

    def test_the_grid(self):
        g = teleport.grid()
        self.assertEqual((g['cell'], g['w'], g['h'], g['x_min'], g['y_max']), (16, 776, 1119, -9840, 9712))
        self.assertEqual(len(g['low']), g['w'] * g['h'])
        land = sum(1 for v in g['low'] if v > teleport.WATER)
        water = sum(1 for v in g['low'] if v == teleport.WATER)
        self.assertGreater(land, 250000)                  # about 80 square km of walkable ground ...
        self.assertGreater(water, 400000)                 # ... and more sea
        self.assertTrue(all(v == 0 or v > teleport.WATER for v in g['high'][:50000]))
        size = teleport.GRID_FILE.stat().st_size
        self.assertLess(size, 1000000)

    def test_ground_is_the_lowest_plus_one_metre(self):
        x, y = self.find(lambda lo, hi: lo > 1 and hi > 1 and hi - lo >= 100)       # a cell with a roof 10 m up or more
        g = teleport.grid()
        i = int((g['y_max'] - y) // 16) * g['w'] + int((x - g['x_min']) // 16)
        low, high = (g['low'][i] - 4000) / 10, (g['high'][i] - 4000) / 10
        r = teleport.ground(x, y)
        self.assertEqual((r['x'], r['y'], r['low'], r['high'], r['surface'], r['z'], r['upper'], r['same']),
                         (x, y, round(low, 1), round(high, 1), round(low, 1), round(low + 1.0, 2), False, False))
        self.assertIn(r['confidence'], ('ground', 'shore'))
        self.assertEqual(r['span'], round(high - low, 1))
        u = teleport.ground(x, y, True)                  # Upper floor or roof: the highest + 1 m
        self.assertEqual((u['surface'], u['z'], u['confidence'], u['same']), (round(high, 1), round(high + 1.0, 2), 'upper', False))

    def test_upper_with_nothing_above_is_the_ground(self):
        x, y = self.find(lambda lo, hi: lo > 1 and hi > 1 and hi - lo < 5)
        u, d = teleport.ground(x, y, True), teleport.ground(x, y)
        self.assertTrue(u['same'])
        self.assertEqual((u['z'], u['confidence']), (d['z'], d['confidence']))

    def test_water_and_piers(self):
        x, y = self.find(lambda lo, hi: lo == teleport.WATER and hi == 0)
        for upper in (False, True):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.ground(x, y, upper)
            self.assertEqual(str(e.exception), 'teleport_water')
        x, y = self.find(lambda lo, hi: lo == teleport.WATER and hi > 1)       # a pier, a deck or a bridge over water
        with self.assertRaises(fl.FeatureError) as e:
            teleport.ground(x, y)
        self.assertEqual(str(e.exception), 'teleport_water')
        u = teleport.ground(x, y, True)
        self.assertEqual((u['confidence'], u['low']), ('upper', None))
        self.assertGreater(u['surface'], 1.5)

    def test_shore(self):
        """Walkable ground at most 1 m up next to a water cell is 'shore' (maybe the beach, maybe shallow water)."""
        g = teleport.grid()
        seen = {}
        for i in range(0, g['w'] * g['h'], 7):
            if 2 <= g['low'][i] <= 4010:
                r, c = divmod(i, g['w'])
                k = teleport.ground(g['x_min'] + c * 16 + 8.0, g['y_max'] - r * 16 - 8.0)['confidence']
                seen.setdefault(k, 0)
                seen[k] += 1
                self.assertEqual(k, 'shore' if teleport._near_water(g, c, r) else 'ground')
        self.assertGreater(seen.get('shore', 0), 1000)

    def test_refusals(self):
        x, y = self.find(lambda lo, hi: lo == 0 and hi == 0)
        with self.assertRaises(fl.FeatureError) as e:
            teleport.ground(x, y)
        self.assertEqual(str(e.exception), 'teleport_no_ground')
        B = teleport.bounds()
        for x, y, code in ((B['x'][0] - 0.1, 0.0, 'out_of_range'), (B['x'][1], 0.0, 'out_of_range'), (-1000.0, B['y'][0], 'out_of_range'),
                           (-1000.0, B['y'][1] + 0.1, 'out_of_range'), (float('nan'), 0.0, 'bad_request'), (True, 0.0, 'bad_request'),
                           ('1', 0.0, 'bad_request'), (float('inf'), 0.0, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.ground(x, y)
            self.assertEqual(str(e.exception), code, (x, y))
        with self.assertRaises(fl.FeatureError) as e:
            teleport.ground(-1000.0, 0.0, 1)
        self.assertEqual(str(e.exception), 'bad_request')

    def test_real_places(self):
        """The heights against where the game saved players: half within about 2 m; the PS5-tested spot is water."""
        import statistics
        diffs, water = [], []
        for sid, area, what, n, kind, x, y, z in teleportdata.SPOTS:
            try:
                diffs.append(abs(z - teleport.ground(x, y)['z']))
            except fl.FeatureError as e:
                water.append((sid, str(e)))
        self.assertGreater(len(diffs), 105)
        self.assertLess(statistics.median(diffs), 2.5)
        self.assertIn(('s-6237_5785', 'teleport_water'), water)     # "Save spot: Slam Dunk", which the owner's PS5 test asked for
        self.assertEqual(teleport.ground(-1000.0, 250.5)['confidence'], 'ground')     # Vice City

    def test_marker_writes_both_copies(self):
        r = teleport.ground(-1000.0, 250.5)
        out, log = teleport.apply(make(), {'marker': {'x': -1000.0, 'y': 250.5}})
        want = (-1000.0, 250.5, r['z'])
        self.assertEqual(positions(out), (want, want))
        self.assertIn('Map marker on the ground', log[0]['to'])
        again, log2 = teleport.apply(out, {'marker': {'x': -1000.0, 'y': 250.5, 'upper': False}})   # a second run finds it there
        self.assertIs(again, out)
        self.assertEqual(log2, [])
        up, log3 = teleport.apply(make(), {'marker': {'x': -1000.0, 'y': 250.5, 'upper': True}})
        self.assertEqual(positions(up)[0], (-1000.0, 250.5, r['high'] + teleport.LIFT))
        self.assertIn('upper floor or roof', log3[0]['to'])

    def test_marker_refusals_write_nothing(self):
        b = make()
        wx, wy = self.find(lambda lo, hi: lo == teleport.WATER and hi == 0)
        for m, code in (({'x': wx, 'y': wy}, 'teleport_water'), ({'x': 3000.0, 'y': 0.0}, 'out_of_range'),
                        ({'x': 1.0}, 'bad_request'), ({'x': 1.0, 'y': 2.0, 'z': 3.0}, 'bad_request'), (None, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                teleport.apply(b, {'marker': m})
            self.assertEqual(str(e.exception), code, m)
        with self.assertRaises(fl.FeatureError) as e:                                # no player: refused before writing
            teleport.apply(make(pos=(0, 0, 0), model=0), {'marker': {'x': -1000.0, 'y': 250.5}})
        self.assertEqual(str(e.exception), 'teleport_no_player')

    def test_marker_through_savedit(self):
        out, log = savedit.apply(make(), {'world': {'teleport': {'marker': {'x': -1000.0, 'y': 250.5}}}})
        self.assertEqual(positions(out)[1], (-1000.0, 250.5, teleport.ground(-1000.0, 250.5)['z']))
        self.assertTrue(any(x['label'] == 'Load-in position' for x in log))
        wx, wy = self.find(lambda lo, hi: lo == teleport.WATER and hi == 0)
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(make(), {'world': {'teleport': {'marker': {'x': wx, 'y': wy}}}})
        self.assertEqual(str(e.exception), 'teleport_water')

    def test_read(self):
        r = teleport.read(make())
        self.assertEqual(r['bounds'], teleport.bounds())
        self.assertEqual((r['lift'], r['belowM'], r['sameM'], r['shoreZ']), (1.0, teleport.BELOW_M, teleport.SAME_M, teleport.SHORE_Z))


class PageAgrees(unittest.TestCase):
    """The page works out a marker's height with ui/teleport-map.js groundAt(); it must give what ground() writes."""
    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_same_heights_as_the_engine(self):
        import random
        rnd = random.Random(150)
        B = teleport.bounds()
        pts = [(round(rnd.uniform(*B['x']), 1), round(rnd.uniform(*B['y']), 1), rnd.random() < 0.3) for _ in range(3000)]
        pts += [(s[5], s[6], False) for s in teleportdata.SPOTS] + [(B['x'][0] - 1, 0, False), (-1000.0, 250.5, True)]
        root = pathlib.Path(__file__).resolve().parent.parent
        js = """
const fs = require('fs'), zlib = require('zlib');
(async () => {
  const m = await import(%s);
  const raw = zlib.gunzipSync(fs.readFileSync(%s));
  const G = m.parseGround(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length));
  const pts = JSON.parse(fs.readFileSync(0, 'utf8'));
  console.log(JSON.stringify(pts.map(([x, y, u]) => { const r = m.groundAt(G, x, y, u); return r.problem ? r.problem : [r.z, r.confidence, r.same]; })));
})();""" % (json.dumps((root / 'ui' / 'teleport-map.js').as_uri()), json.dumps(str(root / 'ui' / 'map' / 'ground.bin.gz')))
        res = subprocess.run(['node', '-e', js], input=json.dumps(pts), capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr[-2000:])
        got = json.loads(res.stdout)
        for (x, y, u), j in zip(pts, got):
            try:
                r = teleport.ground(float(x), float(y), u)
                want = [r['z'], r['confidence'], r['same']]
            except fl.FeatureError as e:
                want = str(e)
            self.assertEqual(j, want, (x, y, u))


class MapFiles(unittest.TestCase):
    """ui/map/: small, made by tools/gen_teleportmap.py, nothing else in the folder."""
    def test_sizes_and_names(self):
        d = pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'map'
        files = sorted(f.name for f in d.iterdir())
        self.assertEqual(files, ['ground.bin.gz', 'leonida.json', 'relief.webp', 'world.bin.gz'])
        self.assertLess(sum((d / f).stat().st_size for f in files), 3 * 1024 * 1024)
        meta = json.loads((d / 'leonida.json').read_text('utf-8'))
        for f, n in meta['files'].items():
            self.assertEqual((d / f).stat().st_size, n, f)
        self.assertEqual([a['name'] for a in meta['areas']], list(teleportdata.AREA_ORDER))
        self.assertEqual((meta['ground']['xMin'], meta['ground']['yMax']), (teleport.grid()['x_min'], teleport.grid()['y_max']))

    def test_three_js_vendored(self):
        v = pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'vendor' / 'three'
        for f in ('build/three.module.min.js', 'examples/jsm/controls/OrbitControls.js', 'examples/jsm/loaders/GLTFLoader.js',
                  'examples/jsm/utils/BufferGeometryUtils.js', 'LICENSE'):
            self.assertTrue((v / f).is_file(), f)
        self.assertIn('const t="170"', (v / 'build' / 'three.module.min.js').read_text('utf-8')[:400])
        self.assertIn('MIT License', (v / 'LICENSE').read_text('utf-8'))


class Page(unittest.TestCase):
    """The page's Content-Security-Policy (models3d.page_csp): scripts from this computer only, the import map by its
    hash, no inline code; the import map names the vendored three.js both 3D features use."""
    def test_csp(self):
        import models3d                                   # the page's one policy, shared with View in 3D
        root = pathlib.Path(__file__).resolve().parent.parent
        html = (root / 'ui' / 'index.html').read_bytes()
        csp = models3d.page_csp(html, {})
        maps = re.findall(rb'<script type="importmap">(.*?)</script>', html, re.S)
        self.assertEqual(len(maps), 1)
        import base64, hashlib
        self.assertIn("'sha256-%s'" % base64.b64encode(hashlib.sha256(maps[0]).digest()).decode(), csp)
        for part in ("default-src 'self'", "connect-src 'self'", "object-src 'none'", "frame-ancestors 'none'", "base-uri 'none'"):
            self.assertIn(part, csp)
        script_src = next(p for p in csp.split(';') if p.strip().startswith('script-src'))
        self.assertNotIn('unsafe-inline', script_src)
        self.assertNotIn('unsafe-eval', script_src)
        self.assertNotIn('http', csp)
        # no other inline script, and no inline event handlers in the page or the code that writes it
        self.assertEqual(len(re.findall(rb'<script(?![^>]*\bsrc=)', html)), 1)
        for f in ('index.html', 'app.js', 'teleport-map.js'):
            self.assertIsNone(re.search(r'<[^>]+\son[a-z]+="', (root / 'ui' / f).read_text('utf-8')), f)


class Tab(unittest.TestCase):
    """1.50.0 turns Teleport on, in its own tab with the 3D map; the World tab no longer draws it."""
    def test_on_and_in_its_own_tab(self):
        self.assertTrue(savedit.TELEPORT)
        js = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("['teleport', 'Teleport', 'pin']", js)
        self.assertIn('function panelTeleport(s)', js)
        self.assertNotIn('teleportGroup', js)
        self.assertIn("import('./teleport-map.js')", js)

if __name__ == '__main__':
    unittest.main()
