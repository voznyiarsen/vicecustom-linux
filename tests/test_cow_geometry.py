"""The encrypt worker's CoW rebuild (JobFailed 'Cannot finalize the populated CoW image'): GarlicTransfer's local worker
(poc/local_worker/src/ps5/pfs_rebuild.c, chives_ppr_create and chives_ppr_convert_cow) rebuilds an image whose system
region (fs_ext) isn't zero only for a geometry it accepts. encsave.check_cow refuses the rest before anything is sent
(enc_cow_layout); the 1.50.0 allocation repair keeps the geometry the worker uses; the worker's own failure is named
(enc_cow_failed) and tried once on the fallback. Synthetic geometries, offline: no GarlicSaves, no relay, no PS5."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import time
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app
import encsave as E
import garlic
import localworker
import relayworker
from test_cloud_alloc import BLOCK, ExportApi, GeometryBackend, counts_sfo, folder, layout, snapshot
from test_platforms import money_jsav

COW_TEXT = 'Cannot finalize the populated CoW image'


def worker_accepts(geo):
    """chives_ppr_create's and chives_ppr_convert_cow's checks of the expected geometry, as pfs_rebuild.c writes them
    (with chives_geometry_valid's version and size): the model cow_problem is held to."""
    if not geo['fsExt']:
        return True
    if geo['version'] != 2 or geo['blockSize'] != 65536 or geo['blocks'] > 0xFFFFFFFF or geo['fsExt'] >= geo['blocks']:
        return False
    data = (geo['blocks'] - geo['fsExt']) & 0xFFFFFFFF
    return data >= 2 and geo['backups'] == 1 and geo['bytes'] == geo['blocks'] * geo['blockSize']


def geo(**kw):
    out = {'source': 'chives.json', 'version': 2, 'blockSize': BLOCK, 'blocks': 128, 'fsExt': 64, 'backups': 1}
    out.update(kw)
    out.setdefault('bytes', out['blocks'] * out['blockSize'] if isinstance(out['blocks'], int) else None)
    return out


class Preconditions(unittest.TestCase):
    def test_the_game_written_geometries_pass(self):
        for blocks, system in ((128, 64), (320, 160), (96, 48)):          # manual, Autosave, Player / settings
            self.assertIsNone(E.cow_problem(geo(blocks=blocks, fsExt=system)))

    def test_each_precondition(self):
        cases = {'version': (geo(version=1), 'PFS version 1'),
                 'block size': (geo(blockSize=0x8000, bytes=128 * BLOCK), 'blocks of 32768'),
                 '32-bit count': (geo(blocks=0x100000000, fsExt=64), 'block count'),
                 'system region all': (geo(blocks=64, fsExt=64), 'system region 64 of 64'),
                 'system region more': (geo(blocks=64, fsExt=96), 'system region 96 of 64'),
                 'one data block': (geo(blocks=65, fsExt=64), '1 data blocks'),
                 'no backup header': (geo(backups=0), 'backup_header_count 0'),
                 'two backup headers': (geo(backups=2), 'backup_header_count 2'),
                 'size': (geo(bytes=129 * BLOCK), 'bytes for 128 blocks')}
        for why, (g, text) in cases.items():
            with self.subTest(why):
                problem = E.cow_problem(g)
                self.assertIsNotNone(problem)
                self.assertIn(text, problem)
                self.assertFalse(worker_accepts(g))

    def test_what_the_worker_accepts(self):
        for g in (geo(blocks=66, fsExt=64),                               # 2 data blocks, the least it takes
                  geo(blocks=150, fsExt=64),                              # 86 data blocks: filled at 80, grown to 150
                  geo(blocks=160, fsExt=64),                              # someasshole's image (96 + 64)
                  geo(blocks=163, fsExt=64),                              # pull request #87's size
                  geo(fsExt=0, backups=0, version=1)):                    # no system region: not a CoW rebuild
            with self.subTest(g=g):
                self.assertIsNone(E.cow_problem(g))
                self.assertTrue(worker_accepts(g))
        self.assertIsNone(E.cow_problem(None))


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def edit_pfs(self, top, **pfs):
        lay = json.loads((top / 'chives.json').read_text())
        for k, v in pfs.items():
            if v is None:
                lay['pfs'].pop(k)
            else:
                lay['pfs'][k] = v
        (top / 'chives.json').write_text(json.dumps(lay, indent=2))

    def test_chives_json_is_what_the_worker_uses(self):
        top = folder(self.root, 64, 64, 128)
        g = E.cow_geometry(str(top))
        self.assertEqual((g['source'], g['blocks'], g['fsExt'], g['backups'], g['bytes']),
                         ('chives.json', 128, 64, 1, 128 * BLOCK))
        (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(1, 64))  # param.sfo isn't read with a chives.json
        self.assertIsNone(E.cow_problem(E.cow_geometry(str(top))))

    def test_without_chives_json_param_sfo_is(self):
        top = folder(self.root, 64, 64, 128)
        (top / 'chives.json').unlink()
        g = E.cow_geometry(str(top))
        self.assertEqual((g['source'], g['blocks'], g['fsExt'], g['backups']), ('param.sfo', 128, 64, 1))
        self.assertIsNone(E.cow_problem(g))
        (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(1, 64))
        self.assertIn('param.sfo: 1 data blocks', E.cow_problem(E.cow_geometry(str(top))))
        (top / 'sce_sys' / 'param.sfo').write_bytes(counts_sfo(64, 0))
        self.assertIsNone(E.cow_problem(E.cow_geometry(str(top))))       # no system region: a plain image

    def test_a_missing_backup_count_is_zero_to_the_worker(self):
        top = folder(self.root, 64, 64, 128)
        self.edit_pfs(top, backup_header_count=None)
        self.assertIn('backup_header_count 0', E.cow_problem(E.cow_geometry(str(top))))

    def test_no_pfs_is_not_checked(self):
        top = folder(self.root, 64, 64, 128)
        (top / 'chives.json').write_text(json.dumps({'encrypted_name': top.name, 'original_image_size_bytes': 128 * BLOCK}))
        self.assertIsNone(E.cow_geometry(str(top)))
        E.check_cow(str(top))

    def test_refused_before_sending_with_nothing_changed(self):
        for why, pfs in (('backup headers', dict(backup_header_count=2)),
                         ('one data block', dict(block_count=65)),
                         ('version', dict(version=3))):
            with self.subTest(why):
                top = folder(self.root / why, 64, 64, 128)
                self.edit_pfs(top, **pfs)
                lay = json.loads((top / 'chives.json').read_text())
                lay['original_image_size_bytes'] = lay['pfs']['block_count'] * BLOCK
                (top / 'chives.json').write_text(json.dumps(lay, indent=2))
                before = snapshot(top)
                with self.assertRaises(E.EncSaveError) as c:
                    E.normalize_allocation(str(top))
                self.assertEqual(c.exception.code, 'enc_cow_layout')
                self.assertEqual(snapshot(top), before)

    def test_the_150_repair_keeps_the_workers_geometry(self):
        """1.50.0's CE-100028-1 repair (32 + 64 declared, 160 blocks) changes SAVEDATA_BLOCKS only: the geometry the
        worker rebuilds with (chives.json's pfs) is the same before and after, and one it accepts."""
        top = folder(self.root, 32, 64, 160)
        before = E.cow_geometry(str(top))
        r = E.normalize_allocation(str(top))
        self.assertEqual((r['status'], r['newSavedata']), ('repaired', 96))
        after = E.cow_geometry(str(top))
        self.assertEqual(after, before)
        self.assertEqual((after['blocks'] - after['fsExt'], after['fsExt']), (96, 64))
        self.assertTrue(worker_accepts(after))
        (top / 'chives.json').unlink()                                  # and from param.sfo alone: 96 + 64 = 160
        g = E.cow_geometry(str(top))
        self.assertEqual((g['blocks'], g['fsExt']), (160, 64))
        self.assertIsNone(E.cow_problem(g))

    def test_the_repair_only_when_the_worker_can_rebuild_it(self):
        top = folder(self.root, 32, 64, 160)
        self.edit_pfs(top, backup_header_count=2)
        r = E.check_allocation(str(top))
        self.assertEqual(r['status'], 'mismatch')
        self.assertIn('not repaired', r['why'])
        before = snapshot(top)
        with self.assertRaises(E.EncSaveError) as c:
            E.normalize_allocation(str(top))
        self.assertEqual(c.exception.code, 'enc_cow_layout')
        self.assertEqual(snapshot(top), before)


def run_job(fn):
    app.start_job('patch', fn)
    end = time.time() + 10
    while app.JOB['status'] == 'running' and time.time() < end:
        time.sleep(0.01)
    return app.JOB


class Named(unittest.TestCase):
    def test_the_workers_message_gets_its_code(self):
        for error in (garlic.JobFailed(COW_TEXT),
                      localworker.LocalJobFailed('local worker: ' + COW_TEXT)):
            with self.subTest(type(error).__name__), patch.dict(app.JOB), patch.object(app, 'kill_proc'):
                job = run_job(lambda: (_ for _ in ()).throw(error))
                self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_cow_failed'))
                self.assertIn(COW_TEXT, job['error']['detail'])

    def test_any_other_job_failure_stays_internal(self):
        for error in (garlic.JobFailed('Failed to create PFS image'),
                      relayworker.BackupJobFailed('backup service: the job failed (HTTP 422)')):
            with self.subTest(str(error)), patch.dict(app.JOB), patch.object(app, 'kill_proc'):
                job = run_job(lambda: (_ for _ in ()).throw(error))
                self.assertEqual((job['status'], job['error']['code']), ('error', 'internal'))
                self.assertTrue(job['log'][-1]['m'].startswith('Traceback'))

    def test_every_language_has_the_messages(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        texts = []
        for code in ('enc_cow_layout', 'enc_cow_failed'):
            at = js.index('    %s: \'' % code) + len('    %s: \'' % code)
            texts.append(js[at:js.index("',\n", at)])
        for text in texts:
            self.assertNotIn('—', text)
        for path in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(path.read_text('utf-8'))
            for text in texts:
                self.assertIn(text, d, path.name)
                self.assertNotIn('—', d[text], path.name)


class Stub:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def encrypt(self, *a, **k):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, BaseException):
            raise out
        return out


class Fallback(unittest.TestCase):
    def test_tried_once_on_the_fallback(self):
        primary, fallback = Stub(garlic.JobFailed(COW_TEXT)), Stub('out.img')
        heard = []
        W = garlic.FailoverGarlic(primary, fallback, notify=lambda op, phase, e: heard.append((op, phase)))
        self.assertEqual(W.encrypt('z', '0' * 16, 'out.img'), 'out.img')
        self.assertEqual((primary.calls, fallback.calls, W.failovers['encrypt']), (1, 1, 1))
        self.assertEqual(heard, [('encrypt', 'start'), ('encrypt', 'done')])

    def test_the_workers_error_stands_when_the_fallback_fails_too(self):
        first = garlic.JobFailed(COW_TEXT)
        W = garlic.FailoverGarlic(Stub(first), Stub(relayworker.BackupJobFailed('backup service: the job failed (x)')))
        with self.assertRaises(garlic.JobFailed) as c:
            W.encrypt('z', '0' * 16, 'out.img')
        self.assertIs(c.exception, first)

    def test_not_tried_when_not_allowed_or_another_failure(self):
        fallback = Stub('out.img')
        W = garlic.FailoverGarlic(Stub(garlic.JobFailed(COW_TEXT)), fallback, allowed=lambda: False)
        with self.assertRaises(garlic.JobFailed):
            W.encrypt('z', '0' * 16, 'out.img')
        W = garlic.FailoverGarlic(Stub(garlic.JobFailed('Failed to copy files into PFS')), fallback)
        with self.assertRaises(garlic.JobFailed):
            W.encrypt('z', '0' * 16, 'out.img')
        self.assertEqual(fallback.calls, 0)


class CowBackend(GeometryBackend):
    """GeometryBackend whose decrypt can write a pfs the worker refuses, and whose encrypt can fail as the worker does."""

    def __init__(self, *a, pfs=None, fail=False):
        super().__init__(*a)
        self.pfs, self.fail = pfs or {}, fail

    def decrypt(self, image_path, out_dir, on_status=None):
        top = pathlib.Path(super().decrypt(image_path, out_dir, on_status))
        lay = json.loads((top / 'chives.json').read_text())
        lay['pfs'].update(self.pfs)
        (top / 'chives.json').write_text(json.dumps(lay))
        return str(top)

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None):
        if self.fail:
            raise garlic.JobFailed(COW_TEXT)
        return super().encrypt(workspace_zip, account_id_hex, out_path, on_status)


class Export(unittest.TestCase):
    """/api/local-enc/export: a folder the worker would refuse is never sent; the worker's failure is named."""
    NAME, setUp, call, wait, opened, export = ExportApi.NAME, ExportApi.setUp, ExportApi.call, ExportApi.wait, \
        ExportApi.opened, ExportApi.export

    def use(self, **kw):
        from test_cloud_alloc import pfs_image
        self.backend = CowBackend(money_jsav(), 64, 64, 128, **kw)
        return pfs_image(128)

    def test_refused_before_sending(self):
        job = self.opened(data=self.use(pfs={'backup_header_count': 2}))
        self.assertEqual(job['status'], 'done', job.get('error'))
        _, job = self.export()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_cow_layout'))
        self.assertIn('backup_header_count 2', job['error']['detail'])
        self.assertEqual(self.backend.encrypts, [])

    def test_the_workers_failure_is_named(self):
        self.opened(data=self.use(fail=True))
        _, job = self.export()
        self.assertEqual((job['status'], job['error']['code']), ('error', 'enc_cow_failed'))
        code, out = self.call('GET', '/api/local-enc/download?selectionId=' + app.STATE['selectionId'])
        self.assertEqual((code, out['error']), (409, 'enc_no_export'))


if __name__ == '__main__':
    unittest.main()
