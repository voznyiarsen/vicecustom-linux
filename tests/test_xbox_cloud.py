"""Synthetic cloud protocol and editor round trips; never contacts Xbox or uses player data."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vendor'))
import app
import xboxsave as X
from xbox_cloud import backup, uploads, workspaces
from xbox_cloud.common import ToolError
from xbox_cloud.controller import Controller, gta_vi
from test_xboxsave import KEYS, sample_jsav, template, jsav_like, section, SCRIPT
from test_money_cash import save as cash_save


def story_jsav(cash=12):
    ents, secs, _, _, _ = app.money._load(cash_save((cash, 34)))
    return jsav_like([(e[0], text) for e, text in zip(ents, secs)],
                     [(app.money.SEC_LEDGER, section(SCRIPT, app.money.SEC_LEDGER, {'$0x45a134ec': {}}))])


class MemoryStorage:
    def __init__(self):
        self.target = {'xuid': '1000', 'title_id': '2000', 'scid': str(uuid.UUID(int=1)),
                       'pfn': 'Example.Game_0000000000000', 'name': 'Grand Theft Auto VI'}
        self.identity = SimpleNamespace(xuid='1000', validate=lambda: None)
        self.http = SimpleNamespace(audit=SimpleNamespace(environment='mock'), mock=True, close=lambda: None)
        self.objects, self.entries, self.versions, self.writes = {}, {}, {}, []
        self.locked = False
        for slot, percent in [('SARC0003', 53.46), ('SARC0015', 99.0)]:
            raw = X.encode(story_jsav(), template(X.XBOX, slot=slot, percent=percent), KEYS)
            self.add(slot + ',savedGame', {X.BLOB_DATA: raw, X.BLOB_HEADER: X.save_game_header(raw), 'unknown': b'untouched'})

    def add(self, name, files):
        atoms = []
        for k, data in files.items():
            ident = str(uuid.uuid4()).upper() + ',binary'
            self.objects[ident] = data
            atoms.append({'name': k, 'atom': ident, 'size': len(data)})
        self.entries[name] = {'atoms': atoms, 'untouchedField': {'future': [1, 2]}}
        self.versions[name] = 1

    def list_containers(self):
        return ([{'fileName': n, 'displayName': n, 'etag': str(self.versions[n])} for n in self.entries], [])

    def manifest(self, name):
        m = copy.deepcopy(self.entries[name])
        return m, SimpleNamespace(content=json.dumps(m).encode(), headers={'etag': str(self.versions[name])})

    def download(self, atom):
        return self.objects[atom]

    def acquire_lock(self):
        self.locked = True

    def release_lock(self, uploaded=False):
        self.locked = False

    def upload_atom(self, ident, raw, progress):
        self.objects[ident + ',binary'] = raw

    def update(self, container, manifest, etag):
        name = container['fileName']
        if str(self.versions[name]) != etag:
            raise ToolError('stale version')
        self.entries[name] = copy.deepcopy(manifest)
        self.versions[name] += 1
        self.writes.append(name)


class CloudRoundTrips(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.old_state, self.old_job, self.old_previous = copy.deepcopy(app.STATE), copy.deepcopy(app.JOB), dict(app.LOCAL_PREVIOUS)
        self.patches = [patch.object(app, 'DATA', self.data), patch.object(app, 'xbox_keys', lambda: KEYS)]
        for p in self.patches:
            p.start()
        app.STATE.update(localEdit=False, session=None, slots=[], user=None, xboxCloudSession=None)
        app.JOB.update(status='idle')
        app.LOCAL_PREVIOUS.clear()
        self.c = Controller(app)
        self.c.storage = MemoryStorage()

    def tearDown(self):
        self.c.close()
        app.STATE.clear(); app.STATE.update(self.old_state)
        app.JOB.clear(); app.JOB.update(self.old_job)
        app.LOCAL_PREVIOUS.clear(); app.LOCAL_PREVIOUS.update(self.old_previous)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_download_progress_pairing_and_editor_context(self):
        app.STATE['session'] = 'previous-playstation-session'
        self.c.download()
        self.assertEqual([s['percent'] for s in self.c.saves], [53.46, 99])
        self.c.open_editor()
        self.assertEqual(len(app.STATE['slots']), 2)
        self.assertTrue(app.STATE['localEdit'])
        self.assertEqual(app.STATE['slots'][1]['percent'], 99)
        self.c.leave_editor()
        self.assertEqual(app.STATE['session'], 'previous-playstation-session')
        self.c.open_editor()
        self.assertTrue(self.c.public()['editorActive'])

    def change_moderate_save(self):
        self.c.download()
        save = self.c.saves[0]
        raw = X.encode(story_jsav(20), template(X.XBOX, percent=53.46), KEYS)
        (self.c.batch / save['dataPath']).write_bytes(raw)
        return save, raw

    def test_upload_readback_restore_and_unselected_container(self):
        s, raw = self.change_moderate_save()
        untouched = copy.deepcopy(self.c.storage.entries['SARC0015,savedGame'])
        self.c.upload()
        self.assertEqual(self.c.transfer['status'], 'verified')
        self.assertTrue(self.c.public()['canRestore'])
        self.assertEqual(self.c.storage.writes, [s['container']])
        self.assertEqual(self.c.storage.entries['SARC0015,savedGame'], untouched)
        self.assertEqual(self.c.storage.entries[s['container']]['untouchedField'], {'future': [1, 2]})
        self.c.upload(restore=True)
        self.assertEqual(self.c.storage.writes, [s['container'], s['container']])
        manifest, _ = self.c.storage.manifest(s['container'])
        original = (self.c.batch / s['original']).read_bytes()
        data = next(a for a in manifest['atoms'] if a['name'] == X.BLOB_DATA)
        self.assertEqual(self.c.storage.download(data['atom']), original)
        self.assertFalse(self.c.storage.locked)

    def test_changed_cloud_refused_before_any_write(self):
        self.change_moderate_save()
        self.c.storage.versions[self.c.saves[0]['container']] += 1
        with self.assertRaises(ToolError):
            self.c.upload()
        self.assertEqual(self.c.storage.writes, [])
        self.assertEqual(self.c.transfer['status'], 'error')
        self.assertFalse(self.c.storage.locked)

    def test_mismatched_account_refused(self):
        self.change_moderate_save()
        self.c.storage.identity.xuid = '1001'
        with self.assertRaises(ToolError):
            self.c.upload()
        self.assertEqual(self.c.storage.writes, [])

    def test_wrong_slot_and_tampered_backup_refused(self):
        s, _ = self.change_moderate_save()
        wrong = X.encode(sample_jsav(), template(X.XBOX, slot='SARC0010'), KEYS)
        (self.c.batch / s['dataPath']).write_bytes(wrong)
        with self.assertRaisesRegex(ToolError, 'xbox_slot_mismatch'):
            self.c.upload()
        self.assertEqual(self.c.storage.writes, [])
        (self.c.batch / s['original']).write_bytes(b'tampered')
        with self.assertRaises(ToolError):
            backup.verify(self.c.batch)

    def test_latest_download_only_and_unique_timestamp(self):
        self.c.download(); first = self.c.batch
        self.c.download(); second = self.c.batch
        self.assertNotEqual(first, second)
        self.assertTrue((first / 'backup.json').is_file())
        self.assertEqual(len(self.c.public()['saves']), 2)

    def test_prepared_import_preserves_other_saved_edits(self):
        self.c.download()
        self.c.open_editor()
        slot = app.STATE['slots'][0]
        item = slot['items'][0]
        app.job_patch(slot['file'], {'money': [{'inv':item['inv'], 'idx':item['idx'], 'value':item['value'], 'newValue':20}]})
        prepared = X.encode(story_jsav(50), template(X.XBOX, slot='SARC0015'), KEYS)
        self.c.import_prepared(self.c.saves[1]['container'], prepared)
        self.assertIsNone(self.c.editor)
        first, _ = X.decode((self.c.batch / self.c.saves[0]['dataPath']).read_bytes(), KEYS)
        self.assertEqual(app.money.scan(first)['items'][0]['value'], 20)
        self.assertEqual(len(self.c.prepare_edits()), 2)

    def test_repeated_local_backup_uses_distinct_timestamp_folders(self):
        self.c.download()
        result = SimpleNamespace(returncode=0, stdout=str(self.data/'exports'))
        with patch('xbox_cloud.controller.subprocess.run', return_value=result):
            self.c.choose_backup(); first = self.c.exported
            self.c.choose_backup(); second = self.c.exported
        self.assertNotEqual(first, second)
        self.assertTrue((first/'backup.json').exists())
        self.assertTrue((second/'backup.json').exists())

    def test_partial_upload_has_prewrite_restore(self):
        self.change_moderate_save()
        original = self.c.storage.update
        def uncertain(*args):
            original(*args)
            raise ToolError('connection lost after index write')
        with patch.object(self.c.storage, 'update', uncertain):
            with self.assertRaises(ToolError):
                self.c.upload()
        self.assertTrue(self.c.public()['canRestore'])
        self.assertEqual(self.c.transfer['status'], 'error')
        self.c.upload(restore=True)
        self.assertEqual(self.c.transfer['status'], 'verified')

    def test_local_backup_preserves_original_and_edited_files(self):
        self.change_moderate_save()
        self.c.prepare_edits()
        dest = workspaces.copy_workspace(self.c.batch, self.data / 'copy')
        self.assertEqual(backup.verify(dest), backup.verify(self.c.batch))
        self.assertEqual(workspaces.describe(dest), workspaces.describe(self.c.batch))

    def test_exact_game_selection(self):
        for name in ('Grand Theft Auto VI', 'GTA 6', 'Grand Theft Auto 6'):
            self.assertTrue(gta_vi(name))
        for name in ('Grand Theft Auto V', 'GTA Online', 'GTA VI fan trailer'):
            self.assertFalse(gta_vi(name))


if __name__ == '__main__':
    unittest.main()
