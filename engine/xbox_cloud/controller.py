# Copyright (C) 2026 LotteWS. GNU GPL v3; see LICENSE.
"""Retail Xbox cloud branch. Uses the existing local editor and ASAV codec unchanged."""
import atexit
import base64
import copy
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
import subprocess
import uuid

from . import backup, discovery, errors, uploads, workspaces
from .common import GTA6_TITLE_ID, ToolError, read_json, require_gta6, safe_file, sha


def gta_vi(name):
    return re.sub(r'[^a-z0-9]', '', name.casefold()) in {'grandtheftautovi', 'grandtheftauto6', 'gtavi', 'gta6'}


def stamp():
    return datetime.now().astimezone().strftime('%Y-%m-%d_%H-%M-%S_%f')


class Controller:
    def __init__(self, app):
        self.app = app
        self.root = app.DATA / 'xbox-cloud'
        self.broker = self.storage = None
        self.identity = None
        self.games = []
        self.target = None
        self.batch = None
        self.saves = []
        self.editor = None
        self.exported = None
        self.transfer = None
        self.restore_point = None
        atexit.register(self.close)

    def close(self):
        if self.storage:
            self.storage.http.close()
        elif self.broker:
            self.broker.close()
        self.storage = self.broker = None

    def public(self):
        with self.app.LOCK:
            return {'supported': os.name == 'nt', 'experimental': True, 'tested': False, 'identity': self.identity,
                    'games': [{'id': g['id'], 'name': g['name']} for g in self.games],
                    'connected': self.storage is not None, 'batch': self.batch.name if self.batch else None,
                    'folder': str(self.batch) if self.batch else None, 'backupFolder': str(self.exported) if self.exported else None,
                    'saves': [{k: v for k, v in s.items() if k in ('container', 'slot', 'title', 'percent', 'savedAt')} for s in self.saves],
                    'editorActive': bool(self.batch and self.app.STATE.get('xboxCloudSession') == self.batch.name),
                    'keys': self.app.xbox_keys() is not None,
                    'transfer': copy.deepcopy(self.transfer), 'canRestore': self.restore_point is not None}

    def broker_for(self, target=None):
        from .native_bridge import NativeBroker
        return NativeBroker(target, data_dir=self.root, scripts_dir=Path(__file__).parent / 'windows')

    def sign_in(self):
        # Sign-in never silently selects or confirms the account used for writing.
        self.leave_editor()
        self.close()
        self.identity = self.target = None
        self.games = []
        self.batch = self.editor = self.exported = self.restore_point = self.transfer = None
        self.saves = []
        self.app.stage('xbox_signing_in')
        broker = self.broker_for()
        try:
            games = [g for g in discovery.discover(broker) if g['ready'] and g['id'] == GTA6_TITLE_ID]
            self.identity = {'gamertag': broker.state.get('gamertag', ''), 'xuid': broker.state['xuid']}
            self.games = games
        finally:
            broker.close()
        self.app.stage('xbox_account_ready')

    def confirm(self, title_id):
        from .native_bridge import NativeIdentity
        from .storage import Storage
        from .transport import Transport
        game = next((g for g in self.games if g['id'] == title_id), None)
        if not game or not self.identity:
            raise ToolError('xbox_game_missing')
        require_gta6(game['target'])
        self.close()
        self.app.stage('xbox_connecting')
        broker = self.broker_for(game['target'])
        try:
            identity = NativeIdentity(broker)
            storage = Storage(Transport(broker), identity, game['target'])
            storage.list_containers()           # require actual cloud read permission, not a cached token
        except Exception:
            broker.close()
            raise
        self.broker, self.storage, self.target = broker, storage, game['target']
        self.app.stage('xbox_connected')

    def require_connection(self):
        if not self.storage:
            raise ToolError('xbox_not_connected')
        self.storage.identity.validate()

    def download(self):
        self.require_connection()
        self.leave_editor()
        self.app.stage('xbox_downloading')
        folder = self.root / 'downloads' / stamp()
        b = backup.backup(self.storage, folder)
        w = workspaces.create(folder)
        saves = []
        X = self.app.xboxsave
        for c in b['containers']:
            atoms = {a['name']: a for a in c['atoms']}
            if X.BLOB_DATA not in atoms or X.BLOB_HEADER not in atoms:
                continue
            raw = safe_file(folder, atoms[X.BLOB_DATA]['path']).read_bytes()
            try:
                h = X.parse_header(raw)
                X.check_story_header(h, len(raw))
                if h.version != X.XBOX or not h.checksum_ok:
                    continue
                if safe_file(folder, atoms[X.BLOB_HEADER]['path']).read_bytes() != X.save_game_header(raw):
                    continue
            except X.XboxSaveError:
                continue                    # settings/profile/unknown containers remain in the raw backup
            files = next(x['files'] for x in w['containers'] if x['name'] == c['container']['fileName'])
            saves.append({'container': c['container']['fileName'], 'slot': h.slot, 'title': h.title,
                          'percent': round(h.percent, 2) if math.isfinite(h.percent) else None,
                          'savedAt': datetime.fromtimestamp(h.time, timezone.utc).isoformat(),
                          'original': atoms[X.BLOB_DATA]['path'],
                          'dataPath': next(x['path'] for x in files if x['name'] == X.BLOB_DATA),
                          'headerPath': next(x['path'] for x in files if x['name'] == X.BLOB_HEADER)})
        self.batch, self.saves, self.editor = folder, saves, None
        self.exported = self.transfer = self.restore_point = None
        self.app.stage('xbox_downloaded')

    def leave_editor(self):
        if self.app.STATE.get('xboxCloudSession'):
            self.editor = {k: self.app.STATE.get(k) for k in self.app.SESSION_FIELDS}
            self.app.STATE.update(self.app.LOCAL_PREVIOUS, localEdit=False)
            self.app.STATE.pop('xboxCloudSession', None)
            self.app.LOCAL_PREVIOUS.clear()
            self.app.CACHE.clear()

    def open_editor(self, fetch_keys=False):
        if not self.batch or not self.saves:
            raise ToolError('xbox_no_story_saves')
        if self.app.STATE.get('xboxCloudSession') == self.batch.name:
            return
        if self.app.STATE.get('localEdit'):
            raise ToolError('busy')
        if self.editor:
            self.app.LOCAL_PREVIOUS.update({k: self.app.STATE.get(k) for k in self.app.SESSION_FIELDS})
            self.app.STATE.update(self.editor, localEdit=True, xboxCloudSession=self.batch.name)
            self.app.CACHE.clear()
            return
        keys = self.app.xbox_keys()
        if keys is None and fetch_keys:
            self.app.xbox_fetch_keys()
            keys = self.app.xbox_keys()
        if keys is None:
            raise ToolError('xbox_keys_missing')
        decoded = []
        for save in self.saves:
            raw = safe_file(self.batch, save['dataPath']).read_bytes()
            jsav, _ = self.app.xboxsave.decode(raw, keys)
            self.app.validate_recovery(jsav)
            decoded.append((save, jsav))
        if len({s['slot'] for s, _ in decoded}) != len(decoded):
            raise ToolError('xbox_slot_mismatch')
        first, jsav = decoded[0]
        self.app.open_decrypted(first['slot'], jsav, first['title'], saved_at=first['savedAt'], in_job=True)
        session = Path(self.app.STATE['session'])
        slots = []
        for save, jsav in decoded:
            name = 'sdimg_SAVEDATA' + save['slot']
            folder = session / 'dec' / name
            folder.mkdir(parents=True, exist_ok=True)
            (folder / save['slot']).write_bytes(jsav)
            slot = self.app.read_slot(name, folder, standalone=True)
            slot.update(subtitle=save['title'], savedAt=save['savedAt'], percent=save['percent'],
                        xboxContainer=save['container'])
            slots.append(slot)
        self.app.STATE.update(slots=slots, fileCount=len(slots), xboxCloudSession=self.batch.name)
        self.editor = {k: self.app.STATE.get(k) for k in self.app.SESSION_FIELDS}
        self.app.stage('xbox_editor_ready')

    def prepare_edits(self):
        if not self.batch:
            raise ToolError('xbox_no_download')
        X = self.app.xboxsave
        context = self.app.STATE if self.app.STATE.get('xboxCloudSession') else self.editor
        keys = self.app.xbox_keys()
        if context:
            for slot in context['slots']:
                save = next(s for s in self.saves if s['container'] == slot['xboxContainer'])
                if not slot['modified']:
                    continue
                raw = X.encode((Path(context['session']) / 'edited' / slot['inner']).read_bytes(),
                               safe_file(self.batch, save['original']).read_bytes(), keys, version=X.XBOX)
                safe_file(self.batch, save['dataPath']).write_bytes(raw)
                safe_file(self.batch, save['headerPath']).write_bytes(X.save_game_header(raw))
        # The operations page also allows prepared ASAVs in the editable directory. Validate every changed
        # story pair, and refuse edits to unrecognised containers instead of sending arbitrary game data.
        changed = [c for c in workspaces.describe(self.batch) if c['changed']]
        allowed = {s['container']: s for s in self.saves}
        for c in changed:
            if c['name'] not in allowed or any(f['changed'] and f['name'] not in (X.BLOB_DATA, X.BLOB_HEADER) for f in c['files']):
                raise ToolError('xbox_only_story_saves')
            s = allowed[c['name']]
            raw = safe_file(self.batch, s['dataPath']).read_bytes()
            h = X.parse_header(raw)
            if h.slot != s['slot'] or h.version != X.XBOX:
                raise ToolError('xbox_slot_mismatch')
            if keys is None:
                raise ToolError('xbox_keys_missing')
            decoded, _ = X.decode(raw, keys)     # authenticates the complete ASAV before any network write
            self.app.validate_recovery(decoded)
            safe_file(self.batch, s['headerPath']).write_bytes(X.save_game_header(raw))
        return [c['name'] for c in changed]

    def import_prepared(self, container, raw):
        if not self.batch:
            raise ToolError('xbox_no_download')
        save = next((s for s in self.saves if s['container'] == container), None)
        X = self.app.xboxsave
        h = X.parse_header(raw)
        if not save or h.slot != save['slot'] or h.version != X.XBOX:
            raise ToolError('xbox_slot_mismatch')
        jsav, _ = X.decode(raw, self.app.xbox_keys())
        self.app.validate_recovery(jsav)
        self.prepare_edits()                    # keep edits already saved in the other slots
        self.leave_editor()
        self.editor = None
        safe_file(self.batch, save['dataPath']).write_bytes(raw)
        safe_file(self.batch, save['headerPath']).write_bytes(X.save_game_header(raw))
        save.update(title=h.title, percent=round(h.percent, 2) if math.isfinite(h.percent) else None,
                    savedAt=datetime.fromtimestamp(h.time, timezone.utc).isoformat())
        self.app.stage('xbox_prepared')

    def upload(self, restore=False):
        self.require_connection()
        operation = uuid.uuid4().hex
        self.transfer = {'id': operation, 'status': 'running', 'restore': restore}
        try:
            if restore:
                if not self.restore_point:
                    raise ToolError('xbox_no_restore')
                root, selected = self.restore_point
                if not (root / 'workspace.json').exists():
                    workspaces.create(root)
            else:
                selected = self.prepare_edits()
                if not selected:
                    raise ToolError('xbox_no_changes')
                root = self.batch
            directory = self.root / 'transfers' / operation
            uploads.prepare(root, selected, 'restore' if restore else 'edited', directory)
            journal = uploads.execute(self.storage, directory, directory / 'after-upload',
                                      progress=lambda s: self.app.stage('xbox_uploading'))
            if not journal['cloud_verified']:
                raise ToolError('xbox_readback_failed')
            if not restore:
                self.restore_point = (Path(journal['before']), selected)
            # Never permit a stale local snapshot to overwrite a newer cloud revision on the next send.
            self.transfer.update(status='verified')
            self.app.stage('xbox_restored' if restore else 'xbox_uploaded')
        except Exception:
            self.transfer.update(status='error')
            if not restore and 'directory' in locals() and (directory / 'journal.json').exists():
                journal = read_json(directory / 'journal.json')
                if journal.get('containers'):
                    before = Path(journal['before'])
                    backup.verify(before)
                    self.restore_point = (before, selected)
            raise

    def choose_backup(self):
        if not self.batch:
            raise ToolError('xbox_no_download')
        self.prepare_edits()
        script = ("[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
                  "Add-Type -AssemblyName System.Windows.Forms; $d=New-Object System.Windows.Forms.FolderBrowserDialog; "
                  "$d.Description='Choose a backup directory'; if($d.ShowDialog() -eq 'OK'){[Console]::Write($d.SelectedPath)}")
        from .native_bridge import powershell
        result = subprocess.run([powershell(), '-NoProfile', '-STA', '-Command', script],
                                capture_output=True, text=True, encoding='utf-8', timeout=300, creationflags=self.app.NOWIN)
        if result.returncode:
            raise ToolError('xbox_folder_failed')
        if not result.stdout.strip():
            self.app.stage('xbox_backup_cancelled')
            return
        self.exported = workspaces.copy_workspace(self.batch, Path(result.stdout.strip()) / stamp())
        self.app.stage('xbox_backup_saved')

    def open_folder(self, which):
        p = self.exported if which == 'backup' else self.batch
        if not p or not p.is_dir():
            raise ToolError('xbox_no_download')
        os.startfile(str(p))

    def dispatch(self, action, body):
        if os.name != 'nt':
            raise self.app.Fail('xbox_windows_required')
        if action == 'app':
            os.startfile(r'shell:AppsFolder\Microsoft.GamingApp_8wekyb3d8bbwe!Microsoft.Xbox.App')
            return {'opened': True}
        if action == 'folder':
            if body.get('which') not in ('download', 'backup'):
                raise self.app.Fail('bad_request')
            self.open_folder(body.get('which'))
            return {'opened': True}
        operations = {'signin': self.sign_in, 'confirm': lambda: self.confirm(str(body.get('titleId', ''))),
                      'download': self.download, 'editor': lambda: self.open_editor(body.get('fetchKeys') is True),
                      'upload': self.upload, 'restore': lambda: self.upload(True), 'backup': self.choose_backup,
                      'prepared': lambda: self.import_prepared(str(body.get('container') or ''), bytes(body.get('data') or b'')),
                      'leave': self.leave_editor}
        if action not in operations:
            raise self.app.Fail('bad_request')
        # Writing to the cloud save needs the page's own confirmation in the request, never just a POST.
        if action in ('upload', 'restore') and body.get('confirmed') is not True:
            raise self.app.Fail('xbox_confirm_needed')
        def run():
            try:
                if os.name != 'nt':
                    raise ToolError('xbox_windows_required')
                operations[action]()
            except ToolError as e:
                # The broker's and the service's common failures get their own codes and messages (errors.py);
                # anything else is still xbox_cloud_failed, with the reason in the job log's details.
                raise self.app.Fail(*errors.classify(e)) from None
            except self.app.xboxsave.XboxSaveError as e:
                raise self.app.Fail(e.code, e.detail) from None
        return {'job': self.app.start_job('xbox-' + action, run)}
