# Vice Custom - a simple Qt window: pick an origin and a slot, edit in tabs, preview, then save.
# All save logic is in vicecustom.api; this file only moves widgets <-> edit dicts and shows results.
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QHBoxLayout, QLabel, QListWidget, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QRadioButton,
                               QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from . import __version__, api
from .core import patch as _patch

ABOUT = """<h3>Vice Custom %s</h3>
<p>A small Linux save editor for VIctory, VODKA and Whiplash story saves.</p>
<p>This is a modified, unofficial version. It is not made, checked or supported by NotHGM,
and is not affiliated with Rockstar Games, Take-Two Interactive, Sony or Microsoft.</p>
<p>Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)</p>
<p><b>Credits</b> (full list in CREDITS.md): Save Garage by NotHGM (GPL-3.0 + NOTICE);
gta6-save-editor by CoreyLyu76 (GPL-3.0); GTA-VI-61-CheatCodes-Unlocker by Eizovoid (GPL-3.0);
gta6-ps5-to-victory by Noamb15 (MIT) for the Xbox-format container; SaveRift native vehicle
catalog (Apache-2.0); Neon Tide base wear-row findings (GPL-3.0-or-later); GTAVIMap (data);
gta6-hash-database by NotHGM (MIT); and the Save Garage community contributors and testers
listed in CREDITS.md.</p>
<p>Licence: GNU GPL v3 (see LICENSE), with the additional terms in NOTICE.</p>""" % __version__


class MainWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Vice Custom')
        self.handle = None
        self.file_body = None
        self.preview_body = None
        self.save_btn = None        # created in _build, after the first widgets wire up _dirty
        self.money_spins = {}          # (inv, kind) -> (spin, original value)
        self.ammo_spins = {}           # (inv, type) -> (spin, original value)
        self.consumable_spins = {}     # (who, key, hexid) -> (spin, original value, max)
        self.region_checks = {}        # region key -> (checkbox, already revealed)
        self._build()
        self.refresh_origins()
        self.refresh_backups()

    # ---------------------------------------------------------------- ui build
    def _build(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        pick = QHBoxLayout()
        self.origin_list = QListWidget()
        self.origin_list.setMaximumHeight(90)
        self.origin_list.currentRowChanged.connect(self._origin_changed)
        pick.addWidget(self.origin_list, 1)
        col = QVBoxLayout()
        b = QPushButton('Choose folder…')
        b.clicked.connect(self._choose_folder)
        col.addWidget(b)
        b = QPushButton('Import keys…')
        b.clicked.connect(self._import_keys)
        col.addWidget(b)
        b = QPushButton('Apply edits file…')
        b.clicked.connect(self._apply_edits_file)
        col.addWidget(b)
        pick.addLayout(col)
        root.addLayout(pick)

        self.keys_label = QLabel('')
        root.addWidget(self.keys_label)

        slots = QHBoxLayout()
        slots.addWidget(QLabel('Slots:'))
        self.slot_list = QListWidget()
        self.slot_list.setMaximumHeight(90)
        self.slot_list.currentItemChanged.connect(lambda *a: self._load_selected())
        slots.addWidget(self.slot_list, 1)
        root.addLayout(slots)

        self.tabs = QTabWidget()
        self.money_tab = QWidget()
        self.items_tab = QWidget()
        self.health_tab = QWidget()
        self.map_tab = QWidget()
        self.garage_tab = QWidget()
        for title, w in (('Money', self.money_tab), ('Items and ammo', self.items_tab),
                         ('Health and armour', self.health_tab), ('Map', self.map_tab),
                         ('Garage', self.garage_tab)):
            self.tabs.addTab(w, title)
        root.addWidget(self.tabs)

        self._build_money()
        self._build_items()
        self._build_health()
        self._build_map()
        self._build_garage()

        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setMaximumHeight(130)
        self.preview_text.setPlaceholderText('Change preview will appear here.')
        root.addWidget(self.preview_text)

        row = QHBoxLayout()
        self.preview_btn = QPushButton('Preview')
        self.preview_btn.clicked.connect(self._preview)
        row.addWidget(self.preview_btn)
        self.save_btn = QPushButton('Save')
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._save)
        row.addWidget(self.save_btn)
        row.addWidget(QLabel('Backups:'))
        self.backup_combo = QComboBox()
        self.backup_combo.setMinimumWidth(220)
        row.addWidget(self.backup_combo)
        b = QPushButton('Restore backup')
        b.clicked.connect(self._restore)
        row.addWidget(b)
        b = QPushButton('About')
        b.clicked.connect(self._about)
        row.addWidget(b)
        root.addLayout(row)

        self.status = QLabel('Pick a save folder to begin.')
        root.addWidget(self.status)

    def _spin(self, value, lo, hi, parent):
        s = QSpinBox(parent)
        s.setRange(int(lo), int(hi))
        s.setValue(int(value))
        s.valueChanged.connect(self._dirty)
        return s

    def _clear(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _build_money(self):
        self.money_box = QVBoxLayout(self.money_tab)

    def _build_items(self):
        lay = QVBoxLayout(self.items_tab)
        self.items_box = QVBoxLayout()
        lay.addLayout(self.items_box)
        b = QPushButton('Max all consumables')
        b.clicked.connect(self._max_consumables)
        lay.addWidget(b)
        lay.addStretch(1)

    def _build_health(self):
        lay = QVBoxLayout(self.health_tab)
        row = QHBoxLayout()
        row.addWidget(QLabel('Health (1–250):'))
        self.health_spin = self._spin(100, 1, 250, self.health_tab)
        row.addWidget(self.health_spin)
        lay.addLayout(row)
        self.armour_check = QCheckBox('Fill armour on saved outfits')
        self.armour_check.toggled.connect(self._dirty)
        lay.addWidget(self.armour_check)
        row = QHBoxLayout()
        row.addWidget(QLabel('Time HH:MM:'))
        self.time_edit = QPlainTextEdit(self.health_tab)
        self.time_edit.setMaximumHeight(28)
        self.time_edit.setPlaceholderText('leave empty to keep the save clock')
        self.time_edit.textChanged.connect(self._dirty)
        row.addWidget(self.time_edit)
        lay.addLayout(row)
        lay.addStretch(1)

    def _build_map(self):
        lay = QVBoxLayout(self.map_tab)
        row = QHBoxLayout()
        self.map_none = QRadioButton('No map change')
        self.map_all = QRadioButton('Reveal all known map')
        self.map_except = QRadioButton('Reveal all except Southwind')
        self.map_custom = QRadioButton('Reveal selected regions:')
        for r in (self.map_none, self.map_all, self.map_except, self.map_custom):
            r.toggled.connect(self._dirty)
            row.addWidget(r)
        self.map_none.setChecked(True)
        lay.addLayout(row)
        self.regions_box = QVBoxLayout()
        lay.addLayout(self.regions_box)
        lay.addStretch(1)

    def _build_garage(self):
        lay = QVBoxLayout(self.garage_tab)
        lay.addWidget(QLabel('Whole-garage quick actions:'))
        self.fleet_checks = {}
        for key, text in (('repairAll', 'Repair every car'), ('refuelAll', 'Fill every fuel tank'),
                          ('cleanAll', 'Clean every car')):
            c = QCheckBox(text)
            c.toggled.connect(self._dirty)
            self.fleet_checks[key] = c
            lay.addWidget(c)
        lay.addStretch(1)

    # ---------------------------------------------------------------- state helpers
    def _dirty(self, *a):
        self.preview_body = None
        self.file_body = None
        if self.save_btn is not None:
            self.save_btn.setEnabled(False)

    def _say(self, text):
        self.status.setText(text)

    def _error(self, title, e):
        if isinstance(e, _patch.PatchError):
            detail = e.detail or e.field or ''
            msg = '%s: %s%s' % (e.code, ('%s: ' % e.part) if e.part else '', detail)
        elif isinstance(e, api.ApiError):
            msg = '%s: %s' % (e.code, e.detail)
        else:
            msg = str(e)
        QMessageBox.warning(self, title, msg)
        self._say(msg)

    # ---------------------------------------------------------------- origins / slots
    def refresh_origins(self, extra_path=None, platform=None):
        try:
            out = api.detect(extra_path, platform)
        except api.ApiError as e:
            self._error('Detect', e)
            return
        self.origin_list.clear()
        self._origins = out['origins']
        for o in out['origins']:
            self.origin_list.addItem('%s — %d save(s)%s' % (o['label'], len(o['saves']),
                                                            '' if o['exists'] else ' (not found)'))
        ks = api.key_status()
        self.keys_label.setText(
            'Decryption keys: installed (%s)' % ks['path'] if ks['installed']
            else 'No decryption keys yet — use “Import keys…” (stored at %s).' % ks['path'])
        if out['runningProcesses']:
            self._say('WARNING: the game is running (%s). Close it before saving.'
                      % ', '.join(out['runningProcesses']))
        if self.origin_list.count() and self.origin_list.currentRow() < 0:
            self.origin_list.setCurrentRow(0)

    def _origin_changed(self, row):
        self.handle = None
        self.slot_list.clear()
        if row is None or row < 0 or not hasattr(self, '_origins'):
            return
        origin = self._origins[row]
        for s in origin['saves']:
            self.slot_list.addItem('%s  %s' % (s['slot'], s.get('title') or ''))

    def _choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Save folder (the 7952987A folder, its data folder, or a parent)')
        if path:
            self.refresh_origins(path)

    def _import_keys(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Key file (gta6_save_tool.py as published, or a vicecustom keys.json)')
        if not path:
            return
        try:
            out = api.import_keys(path)
        except api.ApiError as e:
            self._error('Import keys', e)
            return
        self._say('Keys imported: %s' % out['path'])
        self.refresh_origins()

    def _load_selected(self):
        item = self.slot_list.currentItem()
        row = self.origin_list.currentRow()
        if item is None or row < 0:
            return
        origin = self._origins[row]
        slot = item.text().split()[0]
        try:
            self.handle = api.open_save(origin['path'], slot, platform=origin['platform'])
        except api.ApiError as e:
            self._error('Open save', e)
            return
        self._fill_tabs()
        self._say('Opened %s from %s (%s).' % (slot, origin['label'], origin['path']))

    # ---------------------------------------------------------------- tabs fill
    def _fill_tabs(self):
        h = self.handle
        data = api.show(h)
        self._dirty()
        self.preview_text.clear()
        # money
        self._clear(self.money_box)
        self.money_spins = {}
        money = data.get('money') or {}
        for it in money.get('items', []):
            who = 'Lucia' if it['inv'] == 0 else 'Jason'
            row = QHBoxLayout()
            row.addWidget(QLabel('%s %s:' % (who, it['kind'])))
            hi = it.get('max') or it.get('value') or 0
            spin = self._spin(it['value'], 0, hi, self.money_tab)
            spin.setEnabled(not it.get('empty'))
            row.addWidget(spin)
            row.addWidget(QLabel('max %s' % hi))
            self.money_spins[(it['inv'], it['kind'])] = (spin, it['value'])
            self.money_box.addLayout(row)
        self.money_box.addStretch(1)
        # items & ammo
        self._clear(self.items_box)
        self.ammo_spins = {}
        self.consumable_spins = {}
        ammo = (data.get('ammo') or {}).get('ammo', [])
        for a in ammo:
            who = 'Lucia' if a['inv'] == 0 else 'Jason'
            row = QHBoxLayout()
            row.addWidget(QLabel('%s %s:' % (who, a['label'])))
            spin = self._spin(a['value'], 1, a['max'], self.items_tab)
            row.addWidget(spin)
            row.addWidget(QLabel('full/max %s' % a['max']))
            self.ammo_spins[(a['inv'], a['type'])] = (spin, a['value'])
            self.items_box.addLayout(row)
        cons = data.get('consumables') or {}
        for c in cons.get('characters', []):
            if c.get('problem'):
                self.items_box.addWidget(QLabel('%s: %s' % (c['name'], c['problem'])))
                continue
            for x in c['consumables']:
                row = QHBoxLayout()
                row.addWidget(QLabel('%s %s:' % (c['name'], x['label'])))
                spin = self._spin(x['value'], 0, x['max'], self.items_tab)
                row.addWidget(spin)
                row.addWidget(QLabel('max %s (%s)' % (x['max'], x['state'])))
                self.consumable_spins[(c['key'], x['key'], x['id'])] = (spin, x['value'], x['max'])
                self.items_box.addLayout(row)
        # health & armour
        world = (data.get('world') or {}).get('world') or {}
        self.orig_health = world.get('health')
        if 'health' in world:
            self.health_spin.setValue(int(world['health']))
        self.armour_check.setChecked(False)
        self.time_edit.clear()
        # map
        self._clear(self.regions_box)
        self.region_checks = {}
        mmap = data.get('map') or {}
        for r in mmap.get('namedRegions', []):
            c = QCheckBox('%s%s' % (r['name'], '' if r.get('visited') is None else ' (visited)' if r.get('visited') else ''))
            c.setChecked(bool(r.get('revealed')))
            c.setEnabled(not r.get('revealed'))
            c.toggled.connect(self._dirty)
            self.region_checks[r['key']] = (c, bool(r.get('revealed')))
            self.regions_box.addWidget(c)
        self.map_none.setChecked(True)
        # garage
        for c in self.fleet_checks.values():
            c.setChecked(False)
        self._dirty()

    def _max_consumables(self):
        for spin, _old, mx in self.consumable_spins.values():
            spin.setValue(mx)
        self._dirty()

    # ---------------------------------------------------------------- edits assembly
    def _widget_body(self):
        h = self.handle
        body = {}
        money_changes = []
        for (inv, kind), (spin, old) in self.money_spins.items():
            if spin.value() != old:
                money_changes.append(api.money_change(h['jsav'], inv, kind, spin.value()))
        if money_changes:
            body['money'] = money_changes
        ammo_changes = []
        for (inv, typ), (spin, old) in self.ammo_spins.items():
            if spin.value() != old:
                ammo_changes.append(api.ammo_change(h['jsav'], inv, typ, spin.value()))
        if ammo_changes:
            body['ammo'] = ammo_changes
        cons = {}
        for (who, _key, hexid), (spin, old, _mx) in self.consumable_spins.items():
            if spin.value() != old:
                cons.setdefault(who, {})[hexid] = spin.value()
        if cons:
            body['consumables'] = cons
        world = {}
        if self.orig_health is not None and int(self.health_spin.value()) != int(self.orig_health):
            world['health'] = float(self.health_spin.value())
        if self.armour_check.isChecked():
            world['armour'] = 'full'
        t = self.time_edit.toPlainText().strip()
        if t:
            world.update(api.world_edits(time_hms=t)['world'])
        if self.map_all.isChecked():
            world['fog'] = 'known'
        elif self.map_except.isChecked():
            world['fog'] = 'except_southwind'
        elif self.map_custom.isChecked():
            picked = [k for k, (c, was) in self.region_checks.items() if c.isChecked() and not was]
            if picked:
                world['fog'] = {'regions': picked}
        if world:
            body['world'] = world
        fleet = {k: True for k, c in self.fleet_checks.items() if c.isChecked()}
        if fleet:
            body['garage'] = {'fleet': fleet}
        return body

    def _apply_edits_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Edits file (JSON)')
        if not path:
            return
        try:
            body = json.loads(Path(path).read_text('utf-8'))
            if not isinstance(body, dict):
                raise ValueError('edits file must be a JSON object')
        except (OSError, ValueError) as e:
            self._error('Apply edits file', api.ApiError('bad_edits', str(e)[:200]))
            return
        self.file_body = body
        self._say('Edits file loaded: %s — press Preview.' % path)
        self.preview_text.clear()
        self.save_btn.setEnabled(False)

    # ---------------------------------------------------------------- preview / save / restore
    def _preview(self):
        if self.handle is None:
            self._say('Open a slot first.')
            return
        body = self.file_body if self.file_body is not None else self._widget_body()
        try:
            out = api.preview(self.handle, body)
        except (api.ApiError, _patch.PatchError) as e:
            self._error('Preview', e)
            return
        self.preview_body = body
        lines = ['%s %s: %s -> %s' % (x.get('what'), x.get('label') or x.get('kind') or x.get('type') or '',
                                      x.get('from'), x.get('to')) if 'from' in x else str(x)
                 for x in out['log']]
        self.preview_text.setPlainText('\n'.join(lines) if lines else '(no changes)')
        self.save_btn.setEnabled(True)
        self._say('Preview ready — Save writes a backup first, then the new version.')

    def _save(self):
        if self.handle is None or self.preview_body is None:
            return
        try:
            out = api.apply_edits(self.handle, self.preview_body)
        except (api.ApiError, _patch.PatchError) as e:
            self._error('Save', e)
            return
        self._say('Written: %s v%s (backup %s)' % (out['slot'], out['version'], out['backupId']))
        self.refresh_backups()
        origin_path, slot, plat = self.handle['path'], self.handle['slot'], self.handle['platform']
        try:
            self.handle = api.open_save(origin_path, slot, platform=plat)
            self._fill_tabs()
        except api.ApiError:
            self.handle = None

    def refresh_backups(self):
        self.backup_combo.clear()
        for b in api.backups():
            self.backup_combo.addItem('%s (%s %s)' % (b['id'], b['platform'], b['slot']), b['id'])

    def _restore(self):
        bid = self.backup_combo.currentData()
        if not bid:
            self._say('No backup selected.')
            return
        if QMessageBox.question(self, 'Restore backup',
                                'Remove the version written for backup %s?\n'
                                'Note: if the game saved again afterwards, its newer version still wins on load.' % bid) != QMessageBox.Yes:
            return
        try:
            out = api.restore(bid)
        except api.ApiError as e:
            self._error('Restore', e)
            return
        self._say('Restored: removed editor version v%s of %s.' % (out.get('removedVersion'), out.get('slot')))
        self.refresh_backups()
        self.refresh_origins()

    def _about(self):
        QMessageBox.about(self, 'About Vice Custom', ABOUT)


def main():
    import sys
    app = QApplication.instance() or QApplication(sys.argv[:1])
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
