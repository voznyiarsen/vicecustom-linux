# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.51.0: "Save edits to all saves" encrypts two saves at a time (app.ENCRYPT_AT_ONCE), so a batch waits for
GarlicSaves' queue about half as long, and still imports the saves, and decides how the job ends, in order: a save whose
encrypt fails stops the job at that save, the saves before it stay saved, the ones after it aren't imported and no new
encrypt starts. The page's per-save progress (state.job.crypto) and its words are checked here too. Nothing is sent."""
import json
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import garlic  # noqa: E402

SLOTS = ['sdimg_SAVEDATASARC000%d' % i for i in range(4)]
LOG = [{'what': 'items', 'label': 'Items added'}]


class Overlap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        sess = Path(self.tmp.name) / 'sess'
        self.slots = []
        for name in SLOTS:
            inner = app.inner_name(name)
            folder = sess / 'dec' / name
            folder.mkdir(parents=True)
            (folder / inner).write_bytes(b'JSAV')
            self.slots.append({'file': name, 'inner': inner, 'dir': str(folder), 'modified': False, 'changes': [],
                               'applied': None, 'account': 'a' * 16})
        self.state = {'session': str(sess), 'slots': self.slots, 'localEdit': False, 'readyToUpload': False}
        self.lock = threading.Lock()
        self.active = self.most = 0
        self.started, self.imported = [], []
        self.fail = None

    def tearDown(self):
        self.tmp.cleanup()

    def encrypt_slot(self, sess, slot, mod, announce=True):
        with self.lock:
            self.active += 1
            self.most = max(self.most, self.active)
            self.started.append(slot['file'])
        try:
            time.sleep(0.15)
            if slot['file'] == self.fail:
                raise garlic.Unavailable(503)
            return {'path': Path(mod), 'reused': False}
        finally:
            with self.lock:
                self.active -= 1

    def run_job(self, items, apply=None):
        how = {'side_effect': apply} if apply else {'return_value': (b'JSAV edited', LOG)}
        with patch.dict(app.STATE, self.state), patch.dict(app.JOB), patch.object(app, 'kill_proc'), \
                patch.object(app.savedit, 'apply', **how), \
                patch.object(app, 'encrypt_slot', side_effect=self.encrypt_slot), \
                patch.object(app, 'import_slot', side_effect=lambda sess, slot, enc: self.imported.append(slot['file'])):
            app.start_job('patch', lambda: app.job_patch_many(items))
            deadline = time.time() + 10
            while app.JOB['status'] == 'running' and time.time() < deadline:
                time.sleep(0.01)
            return dict(app.JOB)

    def test_two_at_a_time_imported_in_order(self):
        t = time.monotonic()
        job = self.run_job([(s, {'items': {}}) for s in SLOTS])
        self.assertEqual(job['status'], 'done', job.get('error'))
        self.assertEqual(self.most, app.ENCRYPT_AT_ONCE)
        self.assertLess(time.monotonic() - t, 0.15 * len(SLOTS) - 0.1)      # less than one after the other
        self.assertEqual(self.imported, SLOTS)
        self.assertTrue(all(s['modified'] for s in self.slots))

    def test_a_failed_encrypt_stops_the_job_at_that_save(self):
        self.fail = SLOTS[1]
        job = self.run_job([(s, {'items': {}}) for s in SLOTS])
        self.assertEqual((job['status'], job['error']['code']), ('error', 'garlic_unavailable'))
        self.assertEqual(self.imported, [SLOTS[0]])                          # the save before it stays saved
        self.assertEqual([s['modified'] for s in self.slots], [True, False, False, False])
        self.assertNotIn(SLOTS[3], self.started)                             # no new encrypt after the failure

    def test_encrypts_start_while_the_next_saves_edits_are_applied(self):
        # 1.53.0: a save's encrypt starts as soon as a second save is ready, not after every save's edits
        events = []

        def apply(data, edits):
            events.append('apply')
            time.sleep(0.05)
            return b'JSAV edited', LOG
        real = self.encrypt_slot

        def enc(sess, slot, mod, announce=True):
            events.append('encrypt')
            self.assertFalse(announce)                   # the stage stays on the edits being applied meanwhile
            return real(sess, slot, mod)
        self.encrypt_slot = enc
        job = self.run_job([(s, {'items': {}}) for s in SLOTS], apply=apply)
        self.assertEqual(job['status'], 'done', job.get('error'))
        self.assertLess(events.index('encrypt'), len(events) - 1 - events[::-1].index('apply'))   # before the last apply
        self.assertEqual(self.imported, SLOTS)

    def test_progress_for_the_page(self):
        w = garlic.FailoverGarlic(garlic.Garlic('https://garlic.invalid', 'k' * 32, ''), object())
        with patch.object(app, 'W', w), patch.dict(app.JOB, {'status': 'running', 'crypto': {}, 'log': []}):
            kw = app.crypto_kw(SLOTS[0], 'encrypt', check=len)
            self.assertIs(kw['check'], len)
            kw['on_progress']({'service': 'both', 'status': 'queued', 'position': 4, 'eta': None})
            c = app.public_state()['job']['crypto'][SLOTS[0]]
            self.assertEqual((c['service'], c['status'], c['position'], c['op']), ('both', 'queued', 4, 'encrypt'))
            self.assertIsInstance(c['elapsed'], int)
            self.assertNotIn('since', c)
            app.crypto_end(SLOTS[0])
            self.assertEqual(app.JOB['crypto'], {})

    def test_the_page_words_are_translated(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        block = js[js.index('function cryptoLines(job)'):js.index('// a step Save Garage\'s backup service did')]
        words = set(re.findall(r"'([A-Z][^'$]*)'", block)) | set(re.findall(r'>([A-Z][^<>$]+)<', block))
        words |= {'Number {0} in the queue', 'About {0} min {1} s to go', 'About {0} s to go', '{0} min {1} s', '{0} s'}
        self.assertIn('Trying the backup service', words)
        for lang in ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN'):
            table = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text('utf-8'))
            for w in words:
                self.assertIn(w, table, (lang, w))
                self.assertNotIn(chr(0x2014), table[w])       # no em dash


if __name__ == '__main__':
    unittest.main()
