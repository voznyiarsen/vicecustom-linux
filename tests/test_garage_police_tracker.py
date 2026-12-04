"""The advanced tracker on a police look (engine/garage.py POLICE LOOK, the tracker paragraph; 1.50.0).

Discord, mr.moony_ (1.48.0/1.49.0): "the police buffalo says it has a tracker but its registered so i cant go into any
workshop". The owner's PS5 test of the police cars (research_scratch/ps5test-145) was made on a save with Randy's
"¡Dale Mamba!" done, so tracker removal was unlocked there already. Before that mission the game shows an advanced
tracker on cars Save Garage adds (#95), and nothing Save Garage writes for the car is a tracker it could leave out: the
police add writes the same row, child rows and sections as the plain car, only the record's parts differ, and the game
kept those parts when it re-saved the tested cars. The cure is the save-wide tracker removal (garagetracker.py), which
the page now points to on a police look: read() marks one (policeLook)."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import featurelib as fl
import garage
import garagepolice as gp
import garagetracker as gt
import money

ROOT = pathlib.Path(__file__).resolve().parent.parent
M32 = 0xffffffff
TEMPESTA, BUFFALO6 = 0x1044926f, 0x36f2d2cf
GAME = '/home/helm/projects/gta-6-save/research_scratch/features/saves/A6a'     # game-written, end of story
FREE = '72254fb4:0'                                                              # a free spot in A6a
BACKUP = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
DIRTY_WORK = BACKUP + 'sdimg_SAVEDATASARC0003/SARC0003'                          # the last save before "¡Dale Mamba!"
# the game's own saves after the owner drove the PS5 test's police cars (3 Dec 2026)
REPLAYED = '/home/helm/projects/gta-6-save/research_scratch/player-model/saves-1737/dec/sdimg_SAVEDATASARC0001/SARC0001'
HAVE = {p: os.path.exists(p) for p in (GAME, DIRTY_WORK, REPLAYED)}


def police(mh, spot=FREE):
    return {'add': [{'model': '%08x' % mh, 'spot': spot, 'record': 'donor', 'police': True}]}


def cars(b):
    return garage.read(b)['vehicles']


def new_row(before, after):
    v0, v1 = (garage._view(fl.Save(x).text(money.SEC_INV)) for x in (before, after))
    old = {r['guid'] for r in v0['vehicles']}
    (r,) = [r for r in v1['vehicles'] if r['guid'] not in old]
    return r, sorted((k['item'], k['slot'], k['eq']) for k in v1['kids'].get(r['guid'], []))


def changed_sections(a, b):
    sa, sb = fl.Save(a), fl.Save(b)
    ta, tb = {e[0]: t for e, t in zip(sa.ents, sa.secs)}, {e[0]: t for e, t in zip(sb.ents, sb.secs)}
    return {k for k in set(ta) | set(tb) if ta.get(k) != tb.get(k)}


class PoliceLookFlag(unittest.TestCase):
    """read() marks a car whose record is a police look, and no other."""
    def test_synthetic(self):
        words = tuple(gp.police_parts(BUFFALO6))
        b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': words},                        # the police look
            {'model': 'buffalo6', 'spot': 1, 'key': 0x1002},                                        # a plain one
            {'model': 'chavosxs', 'spot': 2, 'key': 0x1003, 'words': (0x11111111,) + gp.POLICE_MARKERS},   # not a police model
        ])
        flags = {v['key']: v['policeLook'] for v in cars(b)}
        self.assertEqual(sorted(flags.values()), [False, False, True])
        one = tuple(w for w in words if w != gp.POLICE_MARKERS[0])                                  # a marker short
        b = tu._make_garage_save([{'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': one}])
        self.assertFalse(cars(b)[0]['policeLook'])

    @unittest.skipUnless(HAVE[GAME], 'the game-written save A6a is not on this machine')
    def test_added_cars(self):
        base = open(GAME, 'rb').read()
        self.assertFalse(any(v['policeLook'] for v in cars(base)))
        for mh in (TEMPESTA, BUFFALO6):
            out, _ = garage.apply(base, police(mh))
            hit = [v for v in cars(out) if v['policeLook']]
            self.assertEqual([(v['model'], v['spotId']) for v in hit], [('%08x' % mh, FREE)])
            plain, _ = garage.apply(base, {'add': [{'model': '%08x' % mh, 'spot': FREE, 'record': 'donor'}]})
            self.assertFalse(any(v['policeLook'] for v in cars(plain)))

    @unittest.skipUnless(HAVE[REPLAYED], "the game's saves after the PS5 test aren't on this machine")
    def test_the_game_kept_the_look_when_it_saved_the_cars(self):
        # the game re-saved the tested police cars in the street form (tags 2-9) after they were driven: same parts,
        # bits 32, no other row or part; read() still names them police looks
        b = open(REPLAYED, 'rb').read()
        s = fl.Save(b)
        recs = fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        by_id = {r[garage.K_REC_ID] & M32: garage._record_raw(r) for r in recs}
        v = garage._view(s.text(money.SEC_INV))
        seen = set()
        for r in v['vehicles']:
            raw = by_id.get(r['cols'][garage.V_KEY] & M32)
            mh = garage._record_model(raw)
            if mh not in (TEMPESTA, BUFFALO6):
                continue
            seen.add(mh)
            self.assertEqual(r['cols'][garage.V_BITS], garage.PARKED_BITS)
            self.assertEqual([t[0] for t in garage.record_tlvs(raw)], [2, 3, 4, 5, 6, 7, 8, 9])   # after the parts
            want = [p for p in gp.police_parts(mh) if p not in garage.OMITTED_PARTS]
            self.assertEqual(list(garage.record_words(raw)), want)
        self.assertEqual(seen, {TEMPESTA, BUFFALO6})
        self.assertEqual(sorted(v['label'] for v in cars(b) if v['policeLook']), ["'19 Buffalo", 'Tempesta'])
        self.assertEqual(gt.read(b)['state'], 'done')             # the test save had "¡Dale Mamba!" done


@unittest.skipUnless(HAVE[GAME], 'the game-written save A6a is not on this machine')
class NothingToLeaveOut(unittest.TestCase):
    """A police look writes what the plain car writes, but for the record's parts: no tracker row, column or section."""
    def test_same_row_rows_and_sections_as_the_plain_car(self):
        base = open(GAME, 'rb').read()
        pol, _ = garage.apply(base, police(BUFFALO6))
        plain, _ = garage.apply(base, {'add': [{'model': '%08x' % BUFFALO6, 'spot': FREE, 'record': 'donor'}]})
        (rp, kp), (rn, kn) = new_row(base, pol), new_row(base, plain)
        drop = (garage.G, garage.V_SERIAL, garage.V_KEY)
        self.assertEqual({k: x for k, x in rp['cols'].items() if k not in drop},
                         {k: x for k, x in rn['cols'].items() if k not in drop})
        self.assertEqual(rp['cols'][garage.V_BITS], garage.PARKED_BITS)
        self.assertEqual(kp, kn)                                   # the base wear rows and the trunk, nothing more
        self.assertEqual(changed_sections(base, pol), changed_sections(base, plain))
        self.assertNotIn(garage.SEC_TRACK, changed_sections(base, pol))
        self.assertFalse({gt.SEC_UNLOCK, gt.SEC_AO, gt.SEC_SCP} & changed_sections(base, pol))


@unittest.skipUnless(HAVE[DIRTY_WORK], "the owner's 24 Nov 2026 backup is not on this machine")
class BeforeTheMission(unittest.TestCase):
    """mr.moony_'s case: a police look on a save before "¡Dale Mamba!", and the tracker removal beside it."""
    def setUp(self):
        self.base = open(DIRTY_WORK, 'rb').read()

    def test_the_removal_is_available_and_leaves_the_car_alone(self):
        car, _ = garage.apply(self.base, {'add': [{'model': '%08x' % BUFFALO6, 'record': 'donor', 'police': True}]})
        r = garage.read(car)
        self.assertEqual(r['tracker']['state'], 'available')
        self.assertEqual(gt.read(car), gt.read(self.base))        # the add touches none of the removal's values
        self.assertEqual([v['model'] for v in r['vehicles'] if v['policeLook']], ['%08x' % BUFFALO6])
        both, log = garage.apply(self.base, {'add': [{'model': '%08x' % BUFFALO6, 'record': 'donor', 'police': True}],
                                             'tracker': True})
        then, _ = garage.apply(car, {'tracker': True})
        self.assertEqual(both, then)                               # one edit or two, the same save
        self.assertEqual(gt.read(both)['state'], 'unlocked')
        self.assertEqual(changed_sections(car, both), {gt.SEC_UNLOCK, gt.SEC_AO, gt.SEC_SCP})
        self.assertTrue(any(e.get('step') == 'tracker' for e in log))


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PagePointsToTheRemoval(unittest.TestCase):
    def test_note_and_button(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        head = '  const GA_POLICE_TRACKER = '
        code = app[app.index(head):app.index('\n  }\n', app.index('  function gaPoliceTracker(')) + 4]
        script = r"""
const S = {garage: {F: {tracker: {state: 'available'}}}}, g = {};
const gaDraft = () => g;
""" + code + r"""
const out = {};
out.car = gaPoliceTracker('F', 'car'); out.add = gaPoliceTracker('F', 'add');
g.tracker = true; out.carOn = gaPoliceTracker('F', 'car'); out.addOn = gaPoliceTracker('F', 'add');
delete g.tracker;
for (const st of ['done', 'unlocked', 'too_early', 'layout']) { S.garage.F.tracker.state = st; out[st] = gaPoliceTracker('F', 'car') + gaPoliceTracker('F', 'add'); }
console.log(JSON.stringify(out));
"""
        r = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        for k in ('car', 'add'):
            self.assertIn('data-act="ga-tracker-on"', out[k])
            self.assertIn('advanced tracker', out[k])
            self.assertIn('not yet with a police car', out[k])     # what isn't PS5-tested is said
        self.assertIn('this car', out['car'])
        self.assertEqual(out['carOn'], '')
        self.assertIn('Tracker removal will be unlocked too.', out['addOn'])
        for st in ('done', 'unlocked', 'too_early', 'layout'):
            self.assertEqual(out[st], '', st)
        # the button picks the removal; the parked car, a police replacement and a police pick show the note
        self.assertIn("if (a === 'ga-tracker-on') {", app)
        self.assertIn("if (G.tracker?.state === 'available') g.tracker = true;", app)
        self.assertIn("(c?.v?.policeLook && !rm && !rep) || rep?.police || c?.pick?.police ? gaPoliceTracker(s.file, 'car')", app)
        self.assertIn("picks.some(([, a]) => a.police) ? gaPoliceTracker(s.file, 'add')", app)

    def test_every_language_has_the_new_sentences(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        en = ['Before Randy’s Mamba mission a mod shop refuses them for an advanced tracker until tracker removal is unlocked.',
              'Before Randy’s Mamba mission the game puts an advanced tracker on this car, so a mod shop won’t customise it.',
              'Before Randy’s Mamba mission the game puts an advanced tracker on a police car Save Garage adds, so a mod shop won’t customise it.',
              'Unlock tracker removal for this save to fix that.', 'Tested on a PS5 with a Toros, not yet with a police car.',
              'Tracker removal will be unlocked too.', 'Unlock tracker removal']
        for s in en:
            self.assertIn(s.split(' for this save')[0] if s.startswith('Unlock tracker removal for') else s, app)
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s, (f.name, s))
                self.assertNotIn('—', d[s])


if __name__ == '__main__':
    unittest.main()
