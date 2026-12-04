"""Police cars and the mod shop (engine/garage.py POLICE LOOK, MOD SHOP; 1.50.0).

Discord, mr.moony_ (1.48.0/1.49.0): his Police '19 Buffalo showed a tracker and no mod shop would take it, on a save
where he did Randy's "¡Dale Mamba!" long before, so tracker removal was unlocked: not that tracker. Nothing Save Garage
writes marks the car as police or unmoddable: the police add writes the plain car's row, child rows and sections and
names the civilian model and class, and only the record's parts differ; the game kept those parts when it re-saved the
tested cars. Most likely the game's own rule for police and emergency vehicles. The page says what he found on a police
look (read()'s policeLook) and, as likely but untested, on an Emergency-class vehicle, with no unlock button; the
tracker removal itself stays as it was in 1.49.0."""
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
class TrackerRemovalBeside(unittest.TestCase):
    """The tracker removal and a police look don't touch each other, on a save before "¡Dale Mamba!"."""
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
class PageSaysTheModShop(unittest.TestCase):
    def test_notes(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        head = '  const GA_MOD_POLICE = '
        code = app[app.index(head):app.index('\n', app.index('  const gaModKind = ')) + 1]
        script = code + r"""
const out = {police: gaModNote(gaModKind(true, {class: 'Sedans'})), emergency: gaModNote(gaModKind(false, {class: 'Emergency'})),
  plain: gaModNote(gaModKind(false, {class: 'Sedans'})), none: gaModNote(gaModKind(false, undefined)),
  policeEmergency: gaModKind(true, {class: 'Emergency'})};
console.log(JSON.stringify(out));
"""
        r = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertIn('even with tracker removal unlocked', out['police'])
        self.assertIn('emergency vehicle', out['emergency'])
        self.assertIn('Not tested on a PS5 yet.', out['emergency'])      # what isn't PS5-tested is said
        self.assertEqual((out['plain'], out['none'], out['policeEmergency']), ('', '', 'police'))
        for k in ('police', 'emergency'):
            self.assertNotIn('<button', out[k])                         # no unlock is offered
        # the parked car, a replacement, a pick, the picks list and the special vehicles show it; nothing turns on
        # the tracker removal for a police car any more, and the 1.49.0 switch is as it was
        self.assertIn("gaModNote(gaModKind(c.v.policeLook, m))", app)
        self.assertIn("rep ? gaModNote(gaModKind(rep.police, repM))", app)
        self.assertIn("c?.pick ? gaModNote(gaModKind(c.pick.police, m))", app)
        self.assertIn("picks.some(([, a]) => a.police) ? gaModNote('police')", app)
        self.assertIn("${gaModNote(gaModKind(false, m))}</div>", app)
        self.assertNotIn('ga-tracker-on', app)
        self.assertNotIn('gaPoliceTracker', app)
        self.assertIn('Lets a mod shop customise cars with an advanced tracker before Randy’s Mamba mission. Experimental: Randy may not offer that mission afterwards.', app)

    def test_every_language_has_the_sentences(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        en = ['Tested on a PS5: both cars arrive with the police look and can be fuelled.',
              'A player found on a PS5 that a mod shop won’t customise a police car, even with tracker removal unlocked.',
              'A mod shop likely won’t customise an emergency vehicle either.', 'Not tested on a PS5 yet.']
        gone = ['Tracker removal will be unlocked too.', 'Unlock tracker removal for this save to fix that.']
        for s in en:
            self.assertIn(s, app)
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s, (f.name, s))
                self.assertNotIn('—', d[s])
            for s in gone:
                self.assertNotIn(s, d, f.name)


if __name__ == '__main__':
    unittest.main()
