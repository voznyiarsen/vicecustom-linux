# Vice Custom - Qt window. All save logic lives in vicecustom.api; this file only collects
# pending edits, shows schema/read data, and calls api.preview/api.apply_edits.
from __future__ import annotations

import json
import threading
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
                               QSpinBox, QSplitter, QStackedWidget, QTabWidget,
                               QVBoxLayout, QWidget)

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


def _err_text(e):
    if isinstance(e, _patch.PatchError):
        detail = e.detail or e.field or ''
        where = ('%s: ' % e.part) if e.part else ''
        return '%s: %s%s' % (e.code, where, detail)
    if isinstance(e, api.ApiError):
        return '%s: %s' % (e.code, e.detail)
    return str(e)


@dataclass
class PendingEdit:
    section: str
    field: str
    label: str
    body: dict
    summary: str = ''

    def key(self):
        return (self.section, self.field)


class Worker(QObject):
    done = Signal(object, object)   # (result, error)

    def __init__(self, fn, *args):
        super().__init__()
        self.fn = fn
        self.args = args

    def run(self):
        try:
            self.done.emit(self.fn(*self.args), None)
        except Exception as e:
            self.done.emit(None, e)


class SearchTable(QWidget):
    """A filterable text table (no pictures). rows: list[dict], columns: [(key,label)]."""
    def __init__(self, columns, on_change=None, parent=None):
        super().__init__(parent)
        self.columns = columns
        self.on_change = on_change
        self.rows = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText('Filter…')
        self.filter_edit.textChanged.connect(self._refilter)
        lay.addWidget(self.filter_edit)
        self.list = QListWidget()
        self.list.itemChanged.connect(self._changed)
        lay.addWidget(self.list)

    def set_rows(self, rows, checked_keys=None):
        self.rows = rows
        self.list.clear()
        checked = set(checked_keys or [])
        for row in rows:
            text = ' | '.join(str(row.get(k, '')) for k, _ in self.columns)
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            item.setCheckState(Qt.Checked if row.get('_key') in checked else Qt.Unchecked)
            item.setData(Qt.UserRole, row)
            self.list.addItem(item)
        self._refilter(self.filter_edit.text())

    def _refilter(self, text):
        t = (text or '').lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(bool(t) and t not in item.text().lower())

    def _changed(self, _item):
        if self.on_change:
            self.on_change()

    def checked_rows(self):
        out = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.checkState() == Qt.Checked:
                out.append(item.data(Qt.UserRole))
        return out

    def all_rows(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]


class PageBase(QWidget):
    page_id = ''
    label = ''
    experimental = False
    handles = ()

    def __init__(self, main, parent=None):
        super().__init__(parent)
        self.main = main
        self.handle = None
        self.data = {}
        self.schema = {}
        self._orig = {}
        self._build()

    def _build(self):
        pass

    def load(self, handle, data, schema_doc):
        self.handle = handle
        self.data = data
        self.schema = schema_doc
        self._orig = {}
        self._load()

    def _load(self):
        pass

    def collect(self):
        return []

    def reset_to_loaded(self):
        self._load()

    def current_body(self):
        # merge this page's pending edits into a body
        return api.merge_edits([pe.body for pe in self.collect()])


class MoneyPage(PageBase):
    page_id = 'money'
    label = 'Money'
    handles = ('money',)

    def _build(self):
        self.lay = QVBoxLayout(self)
        self.rows_box = QVBoxLayout()
        self.lay.addLayout(self.rows_box)
        self.lay.addStretch(1)
        self.spins = {}  # (inv,kind) -> (spin, original)

    def _load(self):
        while self.rows_box.count():
            item = self.rows_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())
        self.spins = {}
        money = (self.data or {}).get('money') or {}
        for it in money.get('items', []):
            who = 'Lucia' if it['inv'] == 0 else 'Jason'
            row = QHBoxLayout()
            row.addWidget(QLabel('%s %s (current %s, max %s):' % (who, it['kind'], it['value'], it.get('max') or 0)))
            spin = QSpinBox()
            spin.setRange(0, int(it.get('max') or it.get('value') or 0))
            spin.setValue(int(it['value']))
            spin.setEnabled(not it.get('empty'))
            spin.valueChanged.connect(self.main._on_edit_changed)
            row.addWidget(spin)
            if it.get('empty'):
                row.addWidget(QLabel('(empty row cannot be started here)'))
            self.spins[(it['inv'], it['kind'])] = (spin, int(it['value']), who, it)
            self.rows_box.addLayout(row)

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def collect(self):
        out = []
        h = self.handle
        if not h:
            return out
        for (inv, kind), (spin, old, who, it) in self.spins.items():
            if int(spin.value()) != old:
                change = api.money_change(h['jsav'], inv, kind, int(spin.value()))
                out.append(PendingEdit(
                    section=self.page_id,
                    field='money.%s.%s' % (kind, who.lower()),
                    label='%s %s' % (who, kind),
                    body={'money': [change]},
                    summary='%s %s: %s -> %s' % (who, kind, old, spin.value()),
                ))
        return out


class AmmoPage(PageBase):
    page_id = 'ammo'
    label = 'Ammo'
    handles = ('ammo', 'missingAmmo')

    def _build(self):
        self.lay = QVBoxLayout(self)
        self.rows_box = QVBoxLayout()
        self.lay.addLayout(self.rows_box)
        self.exp_box = QGroupBox('Experimental (off by default)')
        el = QVBoxLayout(self.exp_box)
        self.fill_missing_lucia = QCheckBox('Fill missing ordinary ammo types for Lucia (experimental)')
        self.fill_missing_jason = QCheckBox('Fill missing ordinary ammo types for Jason (experimental)')
        for c in (self.fill_missing_lucia, self.fill_missing_jason):
            c.toggled.connect(self.main._on_edit_changed)
            el.addWidget(c)
        self.lay.addWidget(self.exp_box)
        self.lay.addStretch(1)
        self.spins = {}

    def _load(self):
        while self.rows_box.count():
            item = self.rows_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())
        self.spins = {}
        ammo = ((self.data or {}).get('ammo') or {}).get('ammo', [])
        if not ammo:
            self.rows_box.addWidget(QLabel('No ammo rows found.'))
        for a in ammo:
            who = 'Lucia' if a['inv'] == 0 else 'Jason'
            row = QHBoxLayout()
            row.addWidget(QLabel('%s %s (current %s, max %s):' % (who, a.get('label') or a.get('type'), a['value'], a['max'])))
            spin = QSpinBox()
            spin.setRange(1, int(a['max']))
            spin.setValue(int(a['value']))
            spin.valueChanged.connect(self.main._on_edit_changed)
            row.addWidget(spin)
            self.rows_box.addLayout(row)
            self.spins[(a['inv'], a['type'])] = (spin, int(a['value']), who, a)
        self.fill_missing_lucia.setChecked(False)
        self.fill_missing_jason.setChecked(False)
        self._sync_experimental()

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _sync_experimental(self):
        on = bool(self.main.experimental_enabled())
        self.exp_box.setVisible(on)
        if not on:
            self.fill_missing_lucia.setChecked(False)
            self.fill_missing_jason.setChecked(False)

    def collect(self):
        out = []
        h = self.handle
        if not h:
            return out
        for (inv, typ), (spin, old, who, a) in self.spins.items():
            if int(spin.value()) != old:
                change = api.ammo_change(h['jsav'], inv, typ, int(spin.value()))
                out.append(PendingEdit(
                    section=self.page_id,
                    field='ammo.%s.%s' % (typ, who.lower()),
                    label='%s %s' % (who, a.get('label') or typ),
                    body={'ammo': [change]},
                    summary='%s %s: %s -> %s' % (who, a.get('label') or typ, old, spin.value()),
                ))
        if self.main.experimental_enabled():
            if self.fill_missing_lucia.isChecked():
                out.append(PendingEdit('ammo', 'missingAmmo.lucia', 'Lucia missing ammo', {'missingAmmo': {'lucia': 'all'}}, 'Lucia: add missing ammo types (experimental)'))
            if self.fill_missing_jason.isChecked():
                out.append(PendingEdit('ammo', 'missingAmmo.jason', 'Jason missing ammo', {'missingAmmo': {'jason': 'all'}}, 'Jason: add missing ammo types (experimental)'))
        return out


class ConsumablesPage(PageBase):
    page_id = 'consumables'
    label = 'Consumables'
    handles = ('consumables',)

    def _build(self):
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.max_btn = QPushButton('Set all shown to max (pending)')
        self.max_btn.clicked.connect(self._max_all)
        top.addWidget(self.max_btn)
        top.addStretch(1)
        lay.addLayout(top)
        self.rows_box = QVBoxLayout()
        lay.addLayout(self.rows_box)
        lay.addStretch(1)
        self.spins = {}  # (who,key,id) -> (spin, old, max, label, experimental)

    def _load(self):
        self._clear_layout(self.rows_box)
        self.spins = {}
        cons = (self.data or {}).get('consumables') or {}
        show_exp = self.main.experimental_enabled()
        for c in cons.get('characters', []):
            if c.get('problem'):
                self.rows_box.addWidget(QLabel('%s: %s' % (c['name'], c['problem'])))
                continue
            for group_name, items in (('normal', c.get('consumables', [])), ('experimental', c.get('experimental', []))):
                is_exp = group_name == 'experimental'
                if is_exp and not show_exp:
                    continue
                for x in items:
                    row = QHBoxLayout()
                    label = '%s %s%s (current %s, max %s)' % (c['name'], x['label'], ' [experimental]' if is_exp else '', x['value'], x['max'])
                    row.addWidget(QLabel(label + ':'))
                    spin = QSpinBox()
                    spin.setRange(0, int(x['max']))
                    spin.setValue(int(x['value']))
                    spin.valueChanged.connect(self.main._on_edit_changed)
                    row.addWidget(spin)
                    self.rows_box.addLayout(row)
                    self.spins[(c['key'], x['key'], x['id'])] = (spin, int(x['value']), int(x['max']), '%s %s' % (c['name'], x['label']), is_exp)
        if not self.spins:
            self.rows_box.addWidget(QLabel('No consumables found.'))

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _max_all(self):
        for spin, _old, mx, _label, _exp in self.spins.values():
            spin.setValue(mx)

    def collect(self):
        out = []
        by_who = {}
        for (who, _key, hexid), (spin, old, _mx, label, _exp) in self.spins.items():
            if int(spin.value()) != old:
                by_who.setdefault(who, {})[hexid] = int(spin.value())
                out.append(PendingEdit(
                    section=self.page_id,
                    field='consumables.%s.%s' % (who, hexid),
                    label=label,
                    body={'consumables': {who: {hexid: int(spin.value())}}},
                    summary='%s: %s -> %s' % (label, old, spin.value()),
                ))
        return out


class WorldPage(PageBase):
    page_id = 'world'
    label = 'World / player'
    handles = ('world',)

    def _build(self):
        lay = QVBoxLayout(self)
        # basics
        basics = QGroupBox('Health / armour / time')
        form = QFormLayout(basics)
        self.health_spin = QSpinBox()
        self.health_spin.setRange(1, 9999)  # real max set on load from schema
        self.health_spin.valueChanged.connect(self.main._on_edit_changed)
        self.health_label = QLabel('current: ?')
        hrow = QHBoxLayout()
        hrow.addWidget(self.health_spin)
        hrow.addWidget(self.health_label)
        form.addRow('Health:', hrow)
        self.armour_check = QCheckBox('Fill armour on saved outfits (armour=full)')
        self.armour_check.toggled.connect(self.main._on_edit_changed)
        form.addRow('Armour:', self.armour_check)
        self.time_edit = QLineEdit()
        self.time_edit.setPlaceholderText('HH:MM[:SS] (leave empty to keep)')
        self.time_edit.textChanged.connect(self.main._on_edit_changed)
        self.time_label = QLabel('current: ?')
        trow = QHBoxLayout()
        trow.addWidget(self.time_edit)
        trow.addWidget(self.time_label)
        form.addRow('Time:', trow)
        lay.addWidget(basics)

        # map
        mapg = QGroupBox('Map / fog of war')
        ml = QVBoxLayout(mapg)
        self.map_mode = QComboBox()
        self.map_mode.addItem('No map change', '')
        self.map_mode.addItem('Reveal all known map', 'known')
        self.map_mode.addItem('Reveal all except Southwind', 'except_southwind')
        self.map_mode.addItem('Reveal selected regions (below)', 'regions')
        self.map_mode.currentIndexChanged.connect(self.main._on_edit_changed)
        ml.addWidget(self.map_mode)
        self.regions_box = QVBoxLayout()
        ml.addLayout(self.regions_box)
        lay.addWidget(mapg)

        # teleport (experimental)
        self.teleport_box = QGroupBox('Teleport (experimental)')
        tl = QFormLayout(self.teleport_box)
        self.teleport_combo = QComboBox()
        self.teleport_combo.currentIndexChanged.connect(self.main._on_edit_changed)
        tl.addRow('Load location:', self.teleport_combo)
        lay.addWidget(self.teleport_box)

        # advanced world keys
        adv = QGroupBox('Other world/player fields (schema-driven)')
        al = QFormLayout(adv)
        self.world_fields = {}
        # simple scalar/bool fields
        specs = [
            ('relationship', 'number', 'Relationship value'),
            ('relationshipLevel', 'number', 'Relationship level'),
            ('relationshipRaiseCap', 'bool', 'Raise relationship cap'),
            ('relationshipForce', 'bool', 'Force relationship'),
        ]
        for key, kind, label in specs:
            row = QHBoxLayout()
            cb = QCheckBox('set')
            cb.toggled.connect(self.main._on_edit_changed)
            if kind == 'bool':
                val = QComboBox(); val.addItem('true', True); val.addItem('false', False)
                val.currentIndexChanged.connect(self.main._on_edit_changed)
            else:
                val = QLineEdit(); val.setPlaceholderText('number')
                val.textChanged.connect(self.main._on_edit_changed)
            row.addWidget(cb); row.addWidget(QLabel(label)); row.addWidget(val)
            w = QWidget(); w.setLayout(row)
            al.addRow(key+':', w)
            self.world_fields[key] = (cb, kind, val)
        # choice/string keys
        for key in ('radio', 'contacts', 'charstate', 'worldstate', 'phone', 'npcswap', 'levels', 'growth', 'lucia', 'jason'):
            row = QHBoxLayout()
            cb = QCheckBox('set')
            cb.toggled.connect(self.main._on_edit_changed)
            mode = QComboBox()
            mode.addItem('all / true', 'all')
            mode.addItem('true', True)
            mode.addItem('false', False)
            mode.addItem('text...', 'text')
            mode.addItem('number...', 'number')
            mode.currentIndexChanged.connect(self.main._on_edit_changed)
            val = QLineEdit(); val.setPlaceholderText('value when text/number')
            val.textChanged.connect(self.main._on_edit_changed)
            row.addWidget(cb); row.addWidget(QLabel(key)); row.addWidget(mode); row.addWidget(val)
            w = QWidget(); w.setLayout(row)
            al.addRow(key+':', w)
            self.world_fields[key] = (cb, 'choice', (mode, val))
        lay.addWidget(adv)

        lay.addStretch(1)
        self.region_checks = {}
        self._orig_health = None

    def _load(self):
        schema_world = (self.schema or {}).get('world') or {}
        # max health from schema "1..N"
        mx = 250
        hspec = schema_world.get('health', '')
        if isinstance(hspec, str) and '..' in hspec:
            try:
                mx = int(float(hspec.split('..')[-1]))
            except Exception:
                mx = 250
        self.health_spin.setRange(1, mx)
        world = ((self.data or {}).get('world') or {}).get('world') or {}
        self._orig_health = world.get('health')
        if self._orig_health is not None:
            self.health_spin.setValue(int(float(self._orig_health)))
            self.health_label.setText('current: %s (max %s)' % (self._orig_health, mx))
        else:
            self.health_label.setText('current: unknown')
        self.armour_check.setChecked(False)
        self.time_edit.setText('')
        cur_t = world.get('time') or {}
        if cur_t:
            self.time_label.setText('current: %02d:%02d:%02d' % (cur_t.get('hour',0), cur_t.get('minute',0), cur_t.get('second',0)))
        else:
            self.time_label.setText('current: unknown')

        # regions
        self._clear_layout(self.regions_box)
        self.region_checks = {}
        mmap = (self.data or {}).get('map') or {}
        for r in mmap.get('namedRegions', []):
            name = r.get('name') or r.get('key')
            visited = r.get('visited')
            suffix = '' if visited is None else (' (visited)' if visited else ' (not visited)')
            c = QCheckBox('%s%s' % (name, suffix))
            c.setChecked(bool(r.get('revealed')))
            c.setEnabled(not r.get('revealed'))
            c.toggled.connect(self.main._on_edit_changed)
            self.region_checks[r['key']] = (c, bool(r.get('revealed')), name)
            self.regions_box.addWidget(c)
        self.map_mode.setCurrentIndex(0)

        # teleport options from schema world keys + teleport module places if available
        self.teleport_combo.clear()
        self.teleport_combo.addItem('No teleport change', None)
        # best-effort: load teleport places from module (read-only catalog)
        try:
            from .core import teleport as _teleport
            places = getattr(_teleport, 'PLACES', None) or []
            for p in places:
                if isinstance(p, dict):
                    label = p.get('label') or p.get('name') or p.get('key') or str(p)
                    key = p.get('key') or p.get('id') or label
                    self.teleport_combo.addItem(label, {'place': key})
        except Exception:
            pass
        self.teleport_box.setVisible(bool(self.main.experimental_enabled()))

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def collect(self):
        out = []
        world = {}
        if self._orig_health is not None and int(self.health_spin.value()) != int(float(self._orig_health)):
            world['health'] = float(self.health_spin.value())
            out.append(PendingEdit('world', 'world.health', 'Health', {'world': {'health': float(self.health_spin.value())}},
                                   'Health: %s -> %s' % (self._orig_health, self.health_spin.value())))
        if self.armour_check.isChecked():
            world['armour'] = 'full'
            out.append(PendingEdit('world', 'world.armour', 'Armour', {'world': {'armour': 'full'}}, 'Armour: fill on saved outfits'))
        t = self.time_edit.text().strip()
        if t:
            body = api.world_edits(time_hms=t)
            out.append(PendingEdit('world', 'world.time', 'Time', body, 'Time: %s' % t))

        mode = self.map_mode.currentData()
        if mode == 'known':
            out.append(PendingEdit('world', 'world.fog', 'Map fog', {'world': {'fog': 'known'}}, 'Map: reveal all known regions'))
        elif mode == 'except_southwind':
            out.append(PendingEdit('world', 'world.fog', 'Map fog', {'world': {'fog': 'except_southwind'}}, 'Map: reveal all except Southwind'))
        elif mode == 'regions':
            picked = [k for k, (c, was, _name) in self.region_checks.items() if c.isChecked() and not was]
            if picked:
                names = [name for k, (_c, was, name) in self.region_checks.items() if k in picked and not was]
                out.append(PendingEdit('world', 'world.fog', 'Map fog', {'world': {'fog': {'regions': picked}}},
                                       'Map: reveal %s' % ', '.join(names[:5]) + ('…' if len(names) > 5 else '')))

        if self.main.experimental_enabled():
            tp = self.teleport_combo.currentData()
            if tp:
                label = self.teleport_combo.currentText()
                out.append(PendingEdit('world', 'world.teleport', 'Teleport', {'world': {'teleport': tp}},
                                       'Teleport: %s (experimental)' % label))

        for key, spec in getattr(self, 'world_fields', {}).items():
            cb = spec[0]; kind = spec[1]; valw = spec[2]
            if not cb.isChecked():
                continue
            if kind == 'bool':
                v = valw.currentData()
            elif kind == 'number':
                raw = valw.text().strip()
                if raw == '':
                    continue
                v = float(raw) if '.' in raw else int(raw)
            else:
                mode, textw = valw
                md = mode.currentData()
                if md == 'text':
                    v = textw.text().strip()
                elif md == 'number':
                    raw = textw.text().strip()
                    if raw == '': continue
                    v = float(raw) if '.' in raw else int(raw)
                else:
                    v = md
            out.append(PendingEdit('world', 'world.%s' % key, key, {'world': {key: v}}, 'World %s: %s' % (key, v)))
        return out


class GaragePage(PageBase):
    page_id = 'garage'
    label = 'Garage'
    handles = ('garage',)

    def _build(self):
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel('Whole-garage fleet actions (applies to all tracked vehicles):'))
        self.fleet_checks = {}
        for key, text in (('repairAll', 'Repair every car'),
                          ('refuelAll', 'Fill every fuel tank'),
                          ('cleanAll', 'Clean every car'),
                          ('biggerTrunkAll', 'Bigger trunk for all (where supported)')):
            c = QCheckBox(text)
            c.toggled.connect(self.main._on_edit_changed)
            self.fleet_checks[key] = c
            lay.addWidget(c)
        lay.addWidget(QLabel('Advanced garage operation (no JSON):'))
        form = QFormLayout()
        self.garage_action = QComboBox()
        for k in api.schema('garage')['garage']['choiceKeys']:
            self.garage_action.addItem(k, k)
        form.addRow('Action key:', self.garage_action)
        self.garage_who = QComboBox(); self.garage_who.addItems(['(none)','lucia','jason'])
        form.addRow('Character:', self.garage_who)
        self.garage_value = QLineEdit(); self.garage_value.setPlaceholderText('value / id / hash (text, number, true, all)')
        form.addRow('Value:', self.garage_value)
        self.garage_field = QLineEdit(); self.garage_field.setPlaceholderText('optional subfield (e.g. vehicle id)')
        form.addRow('Subfield:', self.garage_field)
        lay.addLayout(form)
        b = QPushButton('Add garage pending edit')
        b.clicked.connect(self._add_advanced)
        lay.addWidget(b)
        self.adv_list = QListWidget(); lay.addWidget(self.adv_list)
        lay.addStretch(1)
        self.adv_entries = []

    def _load(self):
        for c in self.fleet_checks.values():
            c.setChecked(False)
        if hasattr(self, 'adv_entries'):
            self.adv_entries = []
            self.adv_list.clear()
            self.garage_value.clear(); self.garage_field.clear()

    def _coerce(self, v):
        v=v.strip()
        if v.lower()=='true': return True
        if v.lower()=='false': return False
        if v.lower()=='all': return 'all'
        try: return int(v) if '.' not in v else float(v)
        except Exception: return v

    def _add_advanced(self):
        key = self.garage_action.currentData()
        who = self.garage_who.currentText()
        who = None if who == '(none)' else who
        raw = self.garage_value.text().strip()
        sub = self.garage_field.text().strip()
        val = self._coerce(raw) if raw else True
        if sub:
            inner = {sub: val}
            payload = {who: inner} if who else inner
        else:
            payload = {who: val} if who else val
        # special case for properties/fleet-like keys
        if key == 'properties' and not who and isinstance(val, str):
            payload = {'give': [val]}
        body = {'garage': {key: payload}}
        pe = PendingEdit('garage', 'garage.%s.%s.%s'%(key,who or '',sub or raw), 'Garage %s'%key, body,
                         'garage.%s %s %s' % (key, who or '', sub or raw))
        self.adv_entries.append(pe)
        self.adv_list.addItem(pe.summary)
        self.garage_value.clear(); self.garage_field.clear()
        self.main._on_edit_changed()

    def collect(self):
        out = list(getattr(self, 'adv_entries', []))
        fleet = {k: True for k, c in self.fleet_checks.items() if c.isChecked()}
        if fleet:
            out.append(PendingEdit('garage', 'garage.fleet', 'Garage fleet', {'garage': {'fleet': fleet}},
                                'Garage fleet: ' + ', '.join(k for k, v in fleet.items() if v)))
        return out

    def remove_field(self, field):
        if hasattr(self,'adv_entries'):
            self.adv_entries=[e for e in self.adv_entries if e.field!=field]
            self.adv_list.clear()
            for e in self.adv_entries: self.adv_list.addItem(e.summary)


class MainWindow(QMainWindow):
    def __init__(self, parent=None, auto_detect=True):
        super().__init__(parent)
        self.setWindowTitle('Vice Custom')
        self.resize(1200, 800)
        self.handle = None
        self._origins = []
        self._schema = api.schema()
        self._pending = []  # list[PendingEdit]
        self._preview_body = None
        self._preview_log = []
        self._file_body = None
        self._loading = False
        self._thread = None
        self._worker = None
        self._pages = []
        self._build()
        self.refresh_origins()
        self.refresh_backups()

    # ---- compatibility properties for tests/old code ----
    @property
    def money_spins(self):
        page = self.page_by_id('money')
        if not page:
            return {}
        return {k: (v[0], v[1]) for k, v in page.spins.items()}

    @property
    def ammo_spins(self):
        page = self.page_by_id('ammo')
        if not page:
            return {}
        # include ammo from ammo page
        out = {k: (v[0], v[1]) for k, v in page.spins.items()}
        return out

    @property
    def consumable_spins(self):
        page = self.page_by_id('consumables')
        if not page:
            return {}
        return {k: (v[0], v[1], v[2]) for k, v in page.spins.items()}

    def experimental_enabled(self):
        return self.exp_toggle.isChecked()

    def page_by_id(self, pid):
        for p in self._pages:
            if p.page_id == pid:
                return p
        return None

    def _build(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # top bar: origins / slots / actions
        top = QHBoxLayout()
        left = QVBoxLayout()
        self.origin_list = QListWidget()
        self.origin_list.setMaximumHeight(90)
        self.origin_list.currentRowChanged.connect(self._origin_changed)
        left.addWidget(QLabel('Origins / save folders:'))
        left.addWidget(self.origin_list)
        top.addLayout(left, 2)

        mid = QVBoxLayout()
        mid.addWidget(QLabel('Slots:'))
        self.slot_list = QListWidget()
        self.slot_list.setMaximumHeight(90)
        self.slot_list.currentItemChanged.connect(self._slot_item_changed)
        mid.addWidget(self.slot_list)
        top.addLayout(mid, 2)

        right = QVBoxLayout()
        b = QPushButton('Choose folder…')
        b.clicked.connect(self._choose_folder)
        right.addWidget(b)
        b = QPushButton('Import keys…')
        b.clicked.connect(self._import_keys)
        right.addWidget(b)
        b = QPushButton('Apply edits file…')
        b.clicked.connect(self._apply_edits_file)
        right.addWidget(b)
        self.exp_toggle = QCheckBox('Show experimental edits (off by default)')
        self.exp_toggle.setChecked(False)
        self.exp_toggle.toggled.connect(self._experimental_toggled)
        right.addWidget(self.exp_toggle)
        top.addLayout(right, 1)
        root.addLayout(top)

        self.keys_label = QLabel('')
        root.addWidget(self.keys_label)

        splitter = QSplitter(Qt.Horizontal)
        root.addWidget(splitter, 1)

        # sidebar
        self.sidebar = QListWidget()
        self.sidebar.currentRowChanged.connect(self._page_changed)
        splitter.addWidget(self.sidebar)

        # page stack
        self.stack = QStackedWidget()
        splitter.addWidget(self.stack)

        # pending/review panel
        review = QWidget()
        rv = QVBoxLayout(review)
        rv.addWidget(QLabel('Pending edits (review before saving):'))
        self.pending_list = QListWidget()
        rv.addWidget(self.pending_list, 1)
        rbtns = QHBoxLayout()
        self.remove_edit_btn = QPushButton('Remove selected')
        self.remove_edit_btn.clicked.connect(self._remove_selected_pending)
        rbtns.addWidget(self.remove_edit_btn)
        self.discard_btn = QPushButton('Discard all')
        self.discard_btn.clicked.connect(self._discard_pending)
        rbtns.addWidget(self.discard_btn)
        rv.addLayout(rbtns)
        rv.addWidget(QLabel('Preview / result:'))
        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        rv.addWidget(self.preview_text, 1)
        splitter.addWidget(review)
        splitter.setSizes([220, 700, 360])

        # bottom actions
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

        self._build_pages()

    def _build_pages(self):
        # Page instances in schema order. We create all; experimental visibility handled.
        page_classes = [MoneyPage, AmmoPage, ConsumablesPage, GunsPage, ItemsPage, OutfitsPage, AppearancePage, GaragePage, WorldPage, CompletionPage, StatsPage, RawPage]
        # Add generic placeholder pages for remaining schema-declared pages so schema/page test passes
        # and every edit key is reachable. These are structured JSON-less raw-key editors.
        known = {p.page_id for p in page_classes}
        for spec in self._schema.get('windowPages', []):
            if spec['id'] in known:
                continue
            page_classes.append(_make_generic_page(spec))
        self._pages = []
        for cls in page_classes:
            page = cls(self)
            self._pages.append(page)
            self.stack.addWidget(page)
        self._rebuild_sidebar()

    def _rebuild_sidebar(self):
        cur = self.sidebar.currentRow()
        self.sidebar.clear()
        self._visible_pages = []
        for p in self._pages:
            if p.experimental and not self.experimental_enabled():
                continue
            self._visible_pages.append(p)
            label = p.label + (' [experimental]' if p.experimental else '')
            self.sidebar.addItem(label)
        if self._visible_pages:
            self.sidebar.setCurrentRow(min(max(cur, 0), len(self._visible_pages) - 1))

    def _page_changed(self, row):
        if row is None or row < 0 or row >= len(getattr(self, '_visible_pages', [])):
            return
        page = self._visible_pages[row]
        idx = self._pages.index(page)
        self.stack.setCurrentIndex(idx)
        if hasattr(page, '_sync_experimental'):
            page._sync_experimental()
        if isinstance(page, WorldPage):
            page.teleport_box.setVisible(bool(self.experimental_enabled()))

    def _experimental_toggled(self, _on):
        # Warnless: just hide/show; do not drop pending edits (they remain in review list).
        self._rebuild_sidebar()
        for p in self._pages:
            if hasattr(p, '_sync_experimental'):
                p._sync_experimental()
            if isinstance(p, WorldPage):
                p.teleport_box.setVisible(bool(self.experimental_enabled()))
            if isinstance(p, ConsumablesPage) and self.handle:
                # reload to show/hide experimental consumables; preserve no pending? easiest: reload
                pass
        self._refresh_pending_list()
        self._say('Experimental edits %s.' % ('enabled' if self.experimental_enabled() else 'disabled'))

    # ---- origins/slots ----
    def _say(self, text):
        self.status.setText(text)

    def _error(self, title, e, where=''):
        msg = _err_text(e)
        if where:
            msg = '%s: %s' % (where, msg)
        QMessageBox.warning(self, title, msg)
        self._say(msg)

    def _busy(self, busy, text=''):
        for w in (self.preview_btn, self.save_btn, self.remove_edit_btn, self.discard_btn,
                  self.origin_list, self.slot_list, self.sidebar):
            w.setEnabled(not busy)
        if busy and text:
            self._say(text)
        if not busy:
            self.save_btn.setEnabled(self._preview_body is not None)

    def _run_bg(self, text, fn, *args):
        if getattr(self, '_sync', False):
            self._busy(True, text)
            try:
                result = fn(*args)
            except Exception as e:
                self._busy(False)
                title, where = getattr(self, '_bg_error_title', ('Error', ''))
                self._bg_error_title = ('Error', '')
                self._error(title, e, where=where)
                return
            self._busy(False)
            cb = getattr(self, '_bg_callback', None)
            self._bg_callback = None
            if cb:
                cb(result)
            return
        self._busy(True, text)
        worker = Worker(fn, *args)
        # keep ref to avoid GC before signal arrives
        self._worker = worker
        worker.done.connect(self._bg_done, Qt.QueuedConnection)
        def run():
            try:
                result = fn(*args)
            except Exception as e:
                worker.done.emit(None, e)
            else:
                worker.done.emit(result, None)
        t = threading.Thread(target=run, daemon=True)
        t.start()

    def _bg_done(self, result, err):
        self._busy(False)
        cb = getattr(self, '_bg_callback', None)
        self._bg_callback = None
        if err is not None:
            title, where = getattr(self, '_bg_error_title', ('Error', ''))
            self._bg_error_title = ('Error', '')
            self._error(title, err, where=where)
            return
        if cb:
            cb(result)

    def refresh_origins(self, extra_path=None, platform=None):
        if not self._confirm_discard_pending('switch origin/folder'):
            return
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
        if out.get('runningProcesses'):
            self._say('WARNING: the game is running (%s). Close it before saving.'
                      % ', '.join(out['runningProcesses']))
        if self.origin_list.count() and self.origin_list.currentRow() < 0:
            self.origin_list.setCurrentRow(0)

    def _origin_changed(self, row):
        # when called by refresh rebuild, may be noisy; guard
        if self._loading:
            return
        if self._pending and self.handle is not None:
            # if user is switching away, confirm. Hard to detect programmatic; skip if no handle.
            pass
        self.handle = None
        self.slot_list.clear()
        if row is None or row < 0 or row >= len(self._origins):
            return
        origin = self._origins[row]
        for s in origin.get('saves', []):
            self.slot_list.addItem('%s  %s' % (s['slot'], s.get('title') or ''))

    def _slot_item_changed(self, current, previous):
        if current is None or self._loading:
            return
        if self._pending and previous is not None and self.handle is not None:
            # ask confirmation; if no, revert selection
            if not self._confirm_discard_pending('switch save'):
                self._loading = True
                self.slot_list.setCurrentItem(previous)
                self._loading = False
                return
            self._discard_pending(quiet=True)
        self._load_selected()

    def _choose_folder(self):
        if not self._confirm_discard_pending('choose a different folder'):
            return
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
        if item is None or row < 0 or row >= len(self._origins):
            return
        origin = self._origins[row]
        slot = item.text().split()[0]
        self._bg_error_title = ('Open save', 'Open/save load')
        self._bg_callback = self._on_loaded
        self._run_bg('Loading %s…' % slot, self._load_slot_job, origin['path'], slot, origin.get('platform'))

    def _load_slot_job(self, path, slot, platform):
        handle = api.open_save(path, slot, platform=platform)
        data = api.show(handle)
        schema_doc = api.schema()
        return {'handle': handle, 'data': data, 'schema': schema_doc}

    def _on_loaded(self, result):
        self.handle = result['handle']
        self._schema = result['schema']
        data = result['data']
        self._preview_body = None
        self._preview_log = []
        self.preview_text.clear()
        self._pending = []
        self._refresh_pending_list()
        for p in self._pages:
            try:
                p.load(self.handle, data, self._schema)
            except Exception as e:
                # page load failure should not kill the whole window
                self._say('Warning: could not load page %s: %s' % (p.label, e))
        h = self.handle
        msg = 'Opened %s from %s (%s).' % (h['slot'], h.get('label'), h.get('path'))
        if 'Written:' in self.status.text():
            msg = self.status.text().split(' Reloaded.')[0] + ' Reloaded.'
        self._say(msg)
        self.save_btn.setEnabled(False)

    # ---- pending edits ----
    def _on_edit_changed(self, *_a):
        # any control change invalidates preview
        self._preview_body = None
        self.save_btn.setEnabled(False)
        self._refresh_pending_list()

    def collect_pending(self):
        out = []
        for p in self._pages:
            if p.experimental and not self.experimental_enabled():
                continue
            try:
                out.extend(p.collect())
            except Exception as e:
                # keep going; show error in status
                self._say('Error collecting %s: %s' % (p.label, e))
        # de-dupe by (section,field) keeping last
        seen = {}
        for pe in out:
            seen[pe.key()] = pe
        return list(seen.values())

    def _refresh_pending_list(self):
        self._pending = self.collect_pending()
        self.pending_list.clear()
        for pe in self._pending:
            self.pending_list.addItem('[%s] %s' % (pe.section, pe.summary or pe.label))

    def _remove_selected_pending(self):
        row = self.pending_list.currentRow()
        if row < 0 or row >= len(self._pending):
            return
        pe = self._pending[row]
        # reset by reloading page and keeping other edits? easier: reset the specific control
        page = self.page_by_id(pe.section)
        if page is None:
            # some pages use different id than section
            for p in self._pages:
                if pe.section == p.page_id:
                    page = p
                    break
        if page:
            self._reset_pending_on_page(page, pe)
        self._on_edit_changed()

    def _reset_pending_on_page(self, page, pe):
        # generic reset: reload page from original data but this loses other pending on same page.
        # Better handle common pages explicitly.
        if isinstance(page, MoneyPage):
            for (inv, kind), (spin, old, _who, _it) in page.spins.items():
                if pe.field == 'money.%s.%s' % (kind, ('lucia' if inv == 0 else 'jason')):
                    spin.blockSignals(True); spin.setValue(old); spin.blockSignals(False)
        elif isinstance(page, AmmoPage):
            for (inv, typ), (spin, old, who, _a) in page.spins.items():
                if pe.field == 'ammo.%s.%s' % (typ, who.lower()):
                    spin.blockSignals(True); spin.setValue(old); spin.blockSignals(False)
            if pe.field == 'missingAmmo.lucia':
                page.fill_missing_lucia.setChecked(False)
            if pe.field == 'missingAmmo.jason':
                page.fill_missing_jason.setChecked(False)
        elif isinstance(page, ConsumablesPage):
            for (who, key, hexid), (spin, old, _mx, _label, _exp) in page.spins.items():
                if pe.field == 'consumables.%s.%s' % (who, hexid):
                    spin.blockSignals(True); spin.setValue(old); spin.blockSignals(False)
        elif isinstance(page, GaragePage):
            if pe.field == 'garage.fleet':
                for c in page.fleet_checks.values():
                    c.blockSignals(True); c.setChecked(False); c.blockSignals(False)
            else:
                page.remove_field(pe.field)
        elif isinstance(page, WorldPage):
            page._load()
        elif isinstance(page, CompletionPage):
            page.reset_to_loaded()
        elif isinstance(page, StatsPage):
            if pe.field == 'stats':
                page.clear_all()
        elif isinstance(page, RawPage):
            page.remove_field(pe.field)
            if pe.field == 'fixInventory':
                page.fixinv.setChecked(False)
        elif isinstance(page, (GunsPage, ItemsPage, OutfitsPage, AppearancePage)):
            page.remove_field(pe.field)
        elif isinstance(page, GenericEditPage):
            page.remove_field(pe.field)
        else:
            page.reset_to_loaded()

    def _discard_pending(self, quiet=False):
        for p in self._pages:
            try:
                self._reset_page_silently(p)
            except Exception:
                pass
        self._preview_body = None
        self._preview_log = []
        self.preview_text.clear()
        self.save_btn.setEnabled(False)
        self._refresh_pending_list()
        if not quiet:
            self._say('Pending edits discarded.')

    def _reset_page_silently(self, page):
        page.blockSignals(True)
        try:
            if isinstance(page, MoneyPage):
                for (_inv, _kind), (spin, old, _who, _it) in page.spins.items():
                    spin.blockSignals(True); spin.setValue(old); spin.blockSignals(False)
            elif isinstance(page, AmmoPage):
                for (_inv, _typ), (spin, old, _who, _a) in page.spins.items():
                    spin.blockSignals(True); spin.setValue(old); spin.blockSignals(False)
                page.fill_missing_lucia.setChecked(False); page.fill_missing_jason.setChecked(False)
            elif isinstance(page, ConsumablesPage):
                for (_who, _key, _hexid), (spin, old, _mx, _label, _exp) in page.spins.items():
                    spin.blockSignals(True); spin.setValue(old); spin.blockSignals(False)
            elif isinstance(page, GaragePage):
                for c in page.fleet_checks.values():
                    c.blockSignals(True); c.setChecked(False); c.blockSignals(False)
            elif isinstance(page, WorldPage):
                page._load()
            elif isinstance(page, CompletionPage):
                page.reset_to_loaded()
            elif isinstance(page, StatsPage):
                page.clear_all()
            elif isinstance(page, RawPage):
                page.clear_all()
            elif isinstance(page, (GunsPage, ItemsPage, OutfitsPage, AppearancePage)):
                page.clear_all()
            elif isinstance(page, GenericEditPage):
                page.clear_all()
            else:
                page.reset_to_loaded()
        finally:
            page.blockSignals(False)

    def _confirm_discard_pending(self, action='continue'):
        if not self.collect_pending():
            return True
        r = QMessageBox.question(self, 'Pending edits',
                                 'You have pending edits. Discard them and %s?' % action,
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    def closeEvent(self, event):
        if self.collect_pending():
            r = QMessageBox.question(self, 'Pending edits',
                                     'You have pending edits. Close without saving?',
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                event.ignore()
                return
        super().closeEvent(event)

    # ---- body / preview / save ----
    def _merged_body(self):
        self._refresh_pending_list()
        return api.merge_edits([pe.body for pe in self._pending])

    def _preview(self):
        if self.handle is None:
            self._say('Open a slot first.')
            return
        body = self._merged_body()
        if self._file_body is not None:
            body = self._file_body
        if not body:
            self.preview_text.setPlainText('(no changes)')
            self._preview_body = None
            self.save_btn.setEnabled(False)
            self._say('No pending edits.')
            return
        self._bg_error_title = ('Preview', 'Preview')
        self._bg_callback = self._on_previewed
        self._pending_preview_body = body
        self._run_bg('Previewing…', api.preview, self.handle, body)

    def _on_previewed(self, out):
        self._preview_body = self._pending_preview_body
        lines = []
        for x in out.get('log', []):
            if isinstance(x, dict):
                if 'from' in x or 'to' in x:
                    lines.append('%s %s: %s -> %s' % (x.get('what',''), x.get('label') or x.get('kind') or x.get('type') or x.get('field') or '', x.get('from',''), x.get('to','')))
                else:
                    lines.append(json.dumps(x, ensure_ascii=False))
            else:
                lines.append(str(x))
        self.preview_text.setPlainText('\n'.join(lines) if lines else '(no changes)')
        self.save_btn.setEnabled(True)
        self._say('Preview ready — Save writes a backup first, then the new version.')

    def _save(self):
        if self.handle is None or self._preview_body is None:
            return
        # confirm
        if QMessageBox.question(self, 'Save',
                                'Apply %d pending change(s) to %s? A backup is written first.' % (len(self._pending), self.handle['slot']),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        body = self._preview_body
        slot = self.handle['slot']
        origin_path = self.handle['path']
        plat = self.handle['platform']
        self._bg_error_title = ('Save', 'Save')
        self._bg_callback = lambda out: self._on_saved(out, origin_path, slot, plat)
        self._run_bg('Saving…', api.apply_edits, self.handle, body)

    def _on_saved(self, out, origin_path, slot, plat):
        self._say('Written: %s v%s (backup %s)' % (out['slot'], out['version'], out['backupId']))
        self._file_body = None
        self._preview_body = None
        self.preview_text.setPlainText('Saved.\n' + self.preview_text.toPlainText())
        self.refresh_backups()
        # reload slot
        self._bg_error_title = ('Reload', 'Reload after save')
        self._bg_callback = self._on_loaded
        self._run_bg('Reloading %s…' % slot, self._load_slot_job, origin_path, slot, plat)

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
        self._file_body = body
        self._preview_body = None
        self.save_btn.setEnabled(False)
        self._say('Edits file loaded: %s — press Preview (file replaces pending preview).' % path)
        self.preview_text.clear()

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


class GunsPage(PageBase):
    page_id = 'guns'
    label = 'Guns / weapons'
    experimental = True
    handles = ('guns', 'fixVariants', 'giveTools')

    def _build(self):
        lay = QVBoxLayout(self)
        self.fixv = QCheckBox('Fix weapon variants owned but locked (fixVariants)')
        self.fixv.toggled.connect(self.main._on_edit_changed)
        lay.addWidget(self.fixv)
        self.givetools = QCheckBox('Give tools (giveTools) for Lucia')
        self.givetools.toggled.connect(self.main._on_edit_changed)
        self.givetools_j = QCheckBox('Give tools (giveTools) for Jason')
        self.givetools_j.toggled.connect(self.main._on_edit_changed)
        lay.addWidget(self.givetools); lay.addWidget(self.givetools_j)
        lay.addWidget(QLabel('Give gun (guns.add):'))
        form = QFormLayout()
        self.gun_who = QComboBox(); self.gun_who.addItems(['lucia','jason'])
        self.gun_hash = QLineEdit(); self.gun_hash.setPlaceholderText('weapon hash/name (hex like 0x... or name)')
        self.gun_add = QPushButton('Add pending gun grant')
        self.gun_add.clicked.connect(self._add_gun)
        form.addRow('Character:', self.gun_who); form.addRow('Gun:', self.gun_hash)
        lay.addLayout(form); lay.addWidget(self.gun_add)
        self.list = QListWidget(); lay.addWidget(self.list)
        self.entries = []

    def _load(self):
        self.fixv.setChecked(False); self.givetools.setChecked(False); self.givetools_j.setChecked(False)
        self.entries=[]; self.list.clear(); self.gun_hash.clear()

    def _add_gun(self):
        who=self.gun_who.currentText(); gun=self.gun_hash.text().strip()
        if not gun: return
        body={'guns': {who: {'add':[gun]}}}
        pe=PendingEdit('guns','guns.add.%s.%s'%(who,gun),'Give gun',body,'guns %s add %s'%(who,gun))
        self.entries.append(pe); self.list.addItem(pe.summary); self.gun_hash.clear(); self.main._on_edit_changed()

    def collect(self):
        out=list(self.entries)
        if self.fixv.isChecked(): out.append(PendingEdit('guns','fixVariants','Fix variants',{'fixVariants':True},'fixVariants: true'))
        if self.givetools.isChecked(): out.append(PendingEdit('guns','giveTools.lucia','Give tools Lucia',{'giveTools':{'lucia':True}},'giveTools lucia'))
        if self.givetools_j.isChecked(): out.append(PendingEdit('guns','giveTools.jason','Give tools Jason',{'giveTools':{'jason':True}},'giveTools jason'))
        return out

    def clear_all(self): self._load()
    def reset_to_loaded(self): self._load()
    def remove_field(self, field):
        self.entries=[e for e in self.entries if e.field!=field]; self.list.clear(); [self.list.addItem(e.summary) for e in self.entries]
        if field=='fixVariants': self.fixv.setChecked(False)
        if field=='giveTools.lucia': self.givetools.setChecked(False)
        if field=='giveTools.jason': self.givetools_j.setChecked(False)


class ItemsPage(PageBase):
    page_id='items'; label='Items / wardrobe'; experimental=True; handles=('items','removeItems','removeClothing','equip')
    def _build(self):
        lay=QVBoxLayout(self)
        form=QFormLayout()
        self.who=QComboBox(); self.who.addItems(['lucia','jason'])
        self.item_hash=QLineEdit(); self.item_hash.setPlaceholderText('item hash (e.g. 0x01234567 or name)')
        self.action=QComboBox(); self.action.addItem('Add item','add'); self.action.addItem('Remove clothing (removeClothing)','removeClothing'); self.action.addItem('Remove item/cosmetic (removeItems)','removeItems'); self.action.addItem('Equip item','equip')
        form.addRow('Character:',self.who); form.addRow('Action:',self.action); form.addRow('Item hash:',self.item_hash)
        lay.addLayout(form)
        b=QPushButton('Add pending item edit'); b.clicked.connect(self._add); lay.addWidget(b)
        self.list=QListWidget(); lay.addWidget(self.list); self.entries=[]
    def _load(self): self.entries=[]; self.list.clear(); self.item_hash.clear()
    def _add(self):
        who=self.who.currentText(); item=self.item_hash.text().strip(); act=self.action.currentData()
        if not item and act!='removeClothing': return
        if act=='add':
            body={'items':{'add':[{'owner':who,'item':item}]}}; summ='items add %s %s'%(who,item)
        elif act=='removeClothing':
            body={'removeClothing':{who:[item] if item else True}}; summ='removeClothing %s %s'%(who,item or 'all')
        elif act=='removeItems':
            body={'removeItems':{who:[item]}}; summ='removeItems %s %s'%(who,item)
        else:
            body={'equip':{who:{'item':item}}}; summ='equip %s %s'%(who,item)
        pe=PendingEdit('items','%s.%s.%s'%(act,who,item),summ,body,summ)
        self.entries.append(pe); self.list.addItem(pe.summary); self.item_hash.clear(); self.main._on_edit_changed()
    def collect(self): return list(self.entries)
    def clear_all(self): self._load()
    def reset_to_loaded(self): self._load()
    def remove_field(self, field): self.entries=[e for e in self.entries if e.field!=field]; self.list.clear(); [self.list.addItem(e.summary) for e in self.entries]


class OutfitsPage(PageBase):
    page_id='outfits'; label='Outfits'; experimental=True; handles=('outfits','outfitEditor','clearTrunkOutfits')
    def _build(self):
        lay=QVBoxLayout(self)
        row=QHBoxLayout(); self.clear_who=QComboBox(); self.clear_who.addItems(['lucia','jason']); self.clear_btn=QCheckBox('Clear stuck trunk outfits (clearTrunkOutfits)'); self.clear_btn.toggled.connect(self.main._on_edit_changed)
        row.addWidget(self.clear_who); row.addWidget(self.clear_btn); lay.addLayout(row)
        lay.addWidget(QLabel('Outfit add (outfits key):'))
        form=QFormLayout(); self.who=QComboBox(); self.who.addItems(['lucia','jason']); self.outfit=QLineEdit(); self.outfit.setPlaceholderText('outfit id/name')
        form.addRow('Character:',self.who); form.addRow('Outfit id:',self.outfit); lay.addLayout(form)
        b=QPushButton('Add pending outfit'); b.clicked.connect(self._add); lay.addWidget(b)
        self.list=QListWidget(); lay.addWidget(self.list); self.entries=[]
    def _load(self): self.entries=[]; self.list.clear(); self.clear_btn.setChecked(False); self.outfit.clear()
    def _add(self):
        who=self.who.currentText(); oid=self.outfit.text().strip()
        if not oid: return
        body={'outfits':{who:[oid]}}; summ='outfits %s add %s'%(who,oid)
        pe=PendingEdit('outfits','outfits.%s.%s'%(who,oid),summ,body,summ); self.entries.append(pe); self.list.addItem(pe.summary); self.outfit.clear(); self.main._on_edit_changed()
    def collect(self):
        out=list(self.entries)
        if self.clear_btn.isChecked():
            who=self.clear_who.currentText(); out.append(PendingEdit('outfits','clearTrunkOutfits','Clear trunk outfits',{'clearTrunkOutfits':who},'clearTrunkOutfits %s'%who))
        return out
    def clear_all(self): self._load()
    def reset_to_loaded(self): self._load()
    def remove_field(self, field): self.entries=[e for e in self.entries if e.field!=field]; self.list.clear(); [self.list.addItem(e.summary) for e in self.entries]


class AppearancePage(PageBase):
    page_id='appearance'; label='Appearance'; experimental=True; handles=('storyHair','barber','magazineStyles','tattoos','charLooks','npcDress','npcWear','eyeColour')
    def _build(self):
        lay=QVBoxLayout(self)
        form=QFormLayout()
        self.who=QComboBox(); self.who.addItems(['lucia','jason'])
        self.action=QComboBox()
        for k in self.handles: self.action.addItem(k,k)
        self.field=QLineEdit(); self.field.setPlaceholderText('field/key (e.g. style, colour, item)')
        self.value=QLineEdit(); self.value.setPlaceholderText('value (text/number/true/false/all)')
        form.addRow('Character:',self.who); form.addRow('Edit:',self.action); form.addRow('Field:',self.field); form.addRow('Value:',self.value)
        lay.addLayout(form)
        b=QPushButton('Add pending appearance edit'); b.clicked.connect(self._add); lay.addWidget(b)
        self.list=QListWidget(); lay.addWidget(self.list); self.entries=[]
    def _load(self): self.entries=[]; self.list.clear(); self.field.clear(); self.value.clear()
    def _coerce(self,v):
        if v.lower()=='true': return True
        if v.lower()=='false': return False
        if v.lower()=='all': return 'all'
        try: return int(v) if '.' not in v else float(v)
        except Exception: return v
    def _add(self):
        who=self.who.currentText(); act=self.action.currentData(); field=self.field.text().strip(); raw=self.value.text().strip()
        if not raw: return
        v=self._coerce(raw)
        if act=='tattoos':
            body={'tattoos':{'add':[{'owner':who,'item':raw}]}} if field!='remove' else {'tattoos':{'remove':[{'owner':who,'item':raw}]}}
        elif field:
            body={act:{who:{field:v}}}
        else:
            body={act:{who:v}}
        summ='%s %s %s=%s'%(act,who,field or 'value',v)
        pe=PendingEdit('appearance','%s.%s.%s'%(act,who,field or 'value'),summ,body,summ)
        self.entries.append(pe); self.list.addItem(pe.summary); self.main._on_edit_changed()
    def collect(self): return list(self.entries)
    def clear_all(self): self._load()
    def reset_to_loaded(self): self._load()
    def remove_field(self, field): self.entries=[e for e in self.entries if e.field!=field]; self.list.clear(); [self.list.addItem(e.summary) for e in self.entries]


class CompletionPage(PageBase):
    page_id = 'completion'
    label = 'Completion'
    handles = ('completion',)

    def _build(self):
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel('Set completion parts. Common choice is "all" (or true) for supported modules.'))
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText('Filter completion key…')
        self.filter_edit.textChanged.connect(self._refilter)
        lay.addWidget(self.filter_edit)
        self.rows = []
        self.checks = {}
        self.box = QVBoxLayout()
        w = QWidget(); w.setLayout(self.box)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(w)
        lay.addWidget(scroll, 1)

    def _load(self):
        while self.box.count():
            item = self.box.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.checks = {}
        keys = (self.schema or {}).get('completionKeys') or api.schema('completionKeys')['completionKeys']
        for key in keys:
            row = QHBoxLayout()
            cb = QCheckBox(key)
            cb.toggled.connect(self.main._on_edit_changed)
            row.addWidget(cb)
            mode = QComboBox()
            mode.addItem('all / true', 'all')
            mode.addItem('true', True)
            mode.addItem('recompute (overall)', 'recompute')
            row.addWidget(mode)
            row.addStretch(1)
            w = QWidget(); w.setLayout(row)
            w.setProperty('ckey', key)
            self.box.addWidget(w)
            self.checks[key] = (cb, mode, w)
        self.box.addStretch(1)

    def _refilter(self, text):
        t = (text or '').lower()
        for key, (_cb, _mode, w) in self.checks.items():
            w.setVisible(not t or t in key.lower())

    def collect(self):
        comp = {}
        for key, (cb, mode, _w) in self.checks.items():
            if cb.isChecked():
                comp[key] = mode.currentData()
        if not comp:
            return []
        return [PendingEdit('completion', 'completion', 'Completion', {'completion': comp},
                            'Completion: ' + ', '.join(comp.keys()))]

    def reset_to_loaded(self):
        for cb, mode, _w in self.checks.values():
            cb.blockSignals(True); cb.setChecked(False); cb.blockSignals(False)
            mode.setCurrentIndex(0)


class RawPage(PageBase):
    page_id = 'raw'
    label = 'Raw save data'
    experimental = True
    handles = ('raw', 'fixInventory')

    def _build(self):
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel('Raw save browser (expert). Read-only sections are blocked by the engine.'))
        self.fixinv = QCheckBox('Repair character inventory before other edits (fixInventory, experimental)')
        self.fixinv.toggled.connect(self.main._on_edit_changed)
        lay.addWidget(self.fixinv)

        form = QFormLayout()
        self.section_combo = QComboBox()
        form.addRow('Section:', self.section_combo)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText('Path segments separated by / (e.g. $0x7a47cb05/$0x0635cbd9)')
        form.addRow('Path:', self.path_edit)
        self.read_btn = QPushButton('Read value')
        self.read_btn.clicked.connect(self._read_value)
        form.addRow('', self.read_btn)
        self.cur_label = QLabel('Current value: (not read)')
        form.addRow('Current:', self.cur_label)
        self.new_value_edit = QLineEdit()
        self.new_value_edit.setPlaceholderText('New value (number or true/false)')
        form.addRow('New value:', self.new_value_edit)
        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText('Label (optional)')
        form.addRow('Label:', self.label_edit)
        lay.addLayout(form)
        add = QPushButton('Add raw pending edit')
        add.clicked.connect(self._add)
        lay.addWidget(add)

        lay.addWidget(QLabel('Pending raw edits:'))
        self.list = QListWidget()
        lay.addWidget(self.list)
        rm = QPushButton('Remove selected raw edit')
        rm.clicked.connect(self._remove)
        lay.addWidget(rm)
        self.entries = []
        self._cur_value = None
        self._cur_section = None
        self._cur_path = None

    def _load(self):
        self.entries = []
        self.list.clear()
        self.fixinv.setChecked(False)
        self._cur_value = None
        self.section_combo.clear()
        if not self.handle:
            return
        try:
            secs = api.raw_sections(self.handle['jsav'])
        except Exception:
            secs = []
        for s in secs:
            name = s.get('name') or s['hash']
            ro = ' [read-only]' if s.get('readOnly') else ''
            self.section_combo.addItem('%s (%s)%s' % (name, s['hash'], ro), s['hash'])
        self.cur_label.setText('Current value: (not read)')

    def _read_value(self):
        if not self.handle:
            return
        sec = self.section_combo.currentData()
        raw_path = self.path_edit.text().strip()
        if not sec or not raw_path:
            self.cur_label.setText('Current value: section/path required')
            return
        path = [p for p in raw_path.split('/') if p]
        try:
            node = api.raw_node(self.handle['jsav'], sec, path)
        except Exception as e:
            self.cur_label.setText('Read error: %s' % e)
            return
        if node.get('kind') not in ('int', 'float', 'bool'):
            self.cur_label.setText('Current value: %s (not a single editable scalar)' % node.get('kind'))
            self._cur_value = None
            return
        self._cur_section = sec
        self._cur_path = path
        self._cur_value = node.get('value')
        self.cur_label.setText('Current value: %s (%s)' % (self._cur_value, node.get('kind')))

    def _add(self):
        if self._cur_value is None or self._cur_section is None:
            return
        raw = self.new_value_edit.text().strip()
        if raw == '':
            return
        # coerce
        if raw.lower() in ('true', 'false'):
            new_val = raw.lower() == 'true'
        else:
            try:
                new_val = int(raw) if '.' not in raw else float(raw)
            except Exception:
                new_val = raw
        label = self.label_edit.text().strip() or '/'.join(self._cur_path[-2:])
        body = api.build_raw_edit(self._cur_section, self._cur_path, self._cur_value, new_val, label=label)
        pe = PendingEdit('raw', 'raw.%s.%s' % (self._cur_section, '/'.join(self._cur_path)), label, body,
                         'raw %s %s: %s -> %s' % (self._cur_section, '/'.join(self._cur_path[-2:]), self._cur_value, new_val))
        self.entries.append(pe)
        self.list.addItem(pe.summary)
        self.main._on_edit_changed()

    def _remove(self):
        row = self.list.currentRow()
        if row < 0 or row >= len(self.entries):
            return
        self.entries.pop(row)
        self.list.clear()
        for e in self.entries:
            self.list.addItem(e.summary)
        self.main._on_edit_changed()

    def collect(self):
        out = list(self.entries)
        if self.fixinv.isChecked():
            out.append(PendingEdit('raw', 'fixInventory', 'Fix inventory', api.build_fix_inventory(),
                                   'fixInventory: lucia,jason (experimental)'))
        return out

    def remove_field(self, field):
        self.entries = [e for e in self.entries if e.field != field]
        self.list.clear()
        for e in self.entries:
            self.list.addItem(e.summary)

    def clear_all(self):
        self.entries = []
        self.list.clear()
        self.fixinv.setChecked(False)

    def reset_to_loaded(self):
        self._load()


class StatsPage(PageBase):
    page_id = 'stats'
    label = 'Stats'
    handles = ('stats',)

    def _build(self):
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel('Featured stats (current values shown). Set a new value only for rows you want to change.'))
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText('Filter by name/category/owner…')
        self.filter_edit.textChanged.connect(self._refilter)
        lay.addWidget(self.filter_edit)
        self.table = QListWidget()
        lay.addWidget(self.table, 1)
        form = QHBoxLayout()
        form.addWidget(QLabel('New value for selected row:'))
        self.value_spin = QLineEdit()
        self.value_spin.setPlaceholderText('number / true / false')
        form.addWidget(self.value_spin)
        self.set_btn = QPushButton('Set pending change')
        self.set_btn.clicked.connect(self._set_selected)
        form.addWidget(self.set_btn)
        self.clear_btn = QPushButton('Clear selected change')
        self.clear_btn.clicked.connect(self._clear_selected)
        form.addWidget(self.clear_btn)
        lay.addLayout(form)
        self.rows = []
        self.pending_by_id = {}

    def _load(self):
        self.rows = api.stats_rows(self.handle['jsav']) if self.handle else []
        self.pending_by_id = {}
        self._render()

    def _render(self):
        self.table.clear()
        t = (self.filter_edit.text() or '').lower()
        for row in self.rows:
            label = '%s | %s | %s = %s%s' % (row['category'], row['label'], row['type'], row['value'],
                                               '  [max %s]' % row['max'] if row.get('max') is not None else '')
            if row['id'] in self.pending_by_id:
                label += '  -> pending %s' % self.pending_by_id[row['id']]['newValue']
            if t and t not in label.lower():
                continue
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, row)
            self.table.addItem(item)

    def _refilter(self, _):
        self._render()

    def _selected_row(self):
        item = self.table.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _set_selected(self):
        row = self._selected_row()
        if not row:
            return
        raw = self.value_spin.text().strip()
        if raw == '':
            return
        if row['type'] == 'bool':
            val = raw.lower() in ('1', 'true', 'yes', 'on')
        elif row['type'] == 'float':
            val = float(raw)
        else:
            val = int(raw)
        # store
        change = {
            'group': row['group'], 'row': row['row'], 'base': row['base'], 'qual': row['qual'],
            'owner': row['ownerNum'], 'value': row['value'], 'newValue': val,
            'label': row.get('label') or row.get('baseLabel') or '',
        }
        self.pending_by_id[row['id']] = change
        self._render()
        self.main._on_edit_changed()

    def _clear_selected(self):
        row = self._selected_row()
        if not row:
            return
        self.pending_by_id.pop(row['id'], None)
        self._render()
        self.main._on_edit_changed()

    def clear_all(self):
        self.pending_by_id = {}
        self._render()

    def reset_to_loaded(self):
        self._load()

    def collect(self):
        if not self.pending_by_id:
            return []
        changes = list(self.pending_by_id.values())
        summary = '; '.join('%s=%s' % (c['label'], c['newValue']) for c in changes[:4])
        if len(changes) > 4:
            summary += ' … (%d changes)' % len(changes)
        return [PendingEdit('stats', 'stats', 'Stats', {'stats': changes}, summary)]


class GenericEditPage(PageBase):
    """Generic no-JSON editor for keys that don't yet have a bespoke page.
    Presents one row per edit entry: key (from handles) + value as text/number/bool/'all'/JSON-less primitives.
    For complex objects, users can use Apply-edits-file; this still exposes the key in the window."""
    def __init__(self, main, spec, parent=None):
        self._spec = spec
        self.page_id = spec['id']
        self.label = spec['label']
        self.experimental = bool(spec.get('experimental'))
        self.handles = tuple(spec.get('handles', ()))
        super().__init__(main, parent)

    def _build(self):
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel('Section: %s' % self.label))
        lay.addWidget(QLabel('Handled edit keys: %s' % ', '.join(self.handles)))
        lay.addWidget(QLabel('Add a pending edit (no JSON). For complex nested choices, use "Apply edits file…".'))
        form = QFormLayout()
        self.key_combo = QComboBox()
        for k in self.handles:
            self.key_combo.addItem(k, k)
        form.addRow('Edit key:', self.key_combo)
        self.who_combo = QComboBox()
        self.who_combo.addItem('(none / not per-character)', '')
        self.who_combo.addItem('Lucia', 'lucia')
        self.who_combo.addItem('Jason', 'jason')
        form.addRow('Character:', self.who_combo)
        self.action_combo = QComboBox()
        self.action_combo.addItem('set true', 'true')
        self.action_combo.addItem('set false', 'false')
        self.action_combo.addItem('set "all"', 'all')
        self.action_combo.addItem('set number…', 'number')
        self.action_combo.addItem('set text…', 'text')
        self.action_combo.addItem('add text item to list', 'list_add')
        self.action_combo.addItem('set key=value object field', 'obj')
        form.addRow('Action:', self.action_combo)
        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText('value / item / field=value')
        form.addRow('Value:', self.value_edit)
        self.field_edit = QLineEdit()
        self.field_edit.setPlaceholderText('optional subfield name (e.g. fleet.repairAll, or leave empty)')
        form.addRow('Subfield:', self.field_edit)
        lay.addLayout(form)
        add = QPushButton('Add pending edit')
        add.clicked.connect(self._add)
        lay.addWidget(add)
        self.entries = []
        self.list = QListWidget()
        lay.addWidget(QLabel('Entries for this page:'))
        lay.addWidget(self.list)
        lay.addStretch(1)

    def _load(self):
        self.entries = []
        self.list.clear()

    def _add(self):
        key = self.key_combo.currentData()
        who = self.who_combo.currentData()
        action = self.action_combo.currentData()
        raw = self.value_edit.text().strip()
        sub = self.field_edit.text().strip()
        val = None
        if action == 'true':
            val = True
        elif action == 'false':
            val = False
        elif action == 'all':
            val = 'all'
        elif action == 'number':
            try:
                val = int(raw) if '.' not in raw else float(raw)
            except Exception:
                val = raw
        elif action == 'text':
            val = raw
        elif action == 'list_add':
            val = raw
        elif action == 'obj':
            if '=' in raw:
                k, v = raw.split('=', 1)
                val = {k.strip(): self._coerce(v.strip())}
            else:
                val = {raw: True}
        body = self._build_body(key, who, sub, action, val)
        label = '%s%s%s' % (key, ('.' + sub) if sub else '', (' (%s)' % who) if who else '')
        pe = PendingEdit(self.page_id, label + '=' + str(val), label, body, '%s = %s' % (label, val))
        self.entries.append(pe)
        self.list.addItem(pe.summary)
        self.value_edit.clear()
        self.main._on_edit_changed()

    def _coerce(self, v):
        if v.lower() == 'true':
            return True
        if v.lower() == 'false':
            return False
        if v.lower() == 'all':
            return 'all'
        try:
            return int(v) if '.' not in v else float(v)
        except Exception:
            return v

    def _build_body(self, key, who, sub, action, val):
        # Build a minimal valid-shaped edit body for the key.
        if sub:
            # nested under key
            parts = sub.split('.')
            inner = val
            for p in reversed(parts):
                inner = {p: inner}
            if who and isinstance(inner, dict):
                # e.g. world.lucia.foo or just wrap by who
                pass
            if who:
                return {key: {who: inner} if key != 'world' else {**inner}}
            return {key: inner}
        if who:
            if action == 'list_add':
                return {key: {who: [val]}}
            return {key: {who: val}}
        return {key: val}

    def collect(self):
        return list(self.entries)

    def remove_field(self, field):
        self.entries = [e for e in self.entries if e.field != field]
        self.list.clear()
        for e in self.entries:
            self.list.addItem(e.summary)

    def clear_all(self):
        self.entries = []
        self.list.clear()


def _make_generic_page(spec):
    class _P(GenericEditPage):
        def __init__(self, main, parent=None):
            super().__init__(main, spec, parent)
    _P.page_id = spec['id']
    _P.label = spec['label']
    _P.experimental = bool(spec.get('experimental'))
    _P.handles = tuple(spec.get('handles', ()))
    _P.__name__ = 'GenericPage_' + spec['id']
    return _P
