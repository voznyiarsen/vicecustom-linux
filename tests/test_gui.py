"""Qt window smoke tests (run offscreen): open a synthetic slot, preview, save, restore."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest

pytest.importorskip('pytestqt')

from PySide6.QtWidgets import QMessageBox

from vicecustom import api  # noqa: E402
from vicecustom.core import platforms  # noqa: E402
from vicecustom.gui import MainWindow  # noqa: E402


def _open_first_slot(qtbot, window, data):
    window._sync = True
    window.refresh_origins(str(data))
    qtbot.waitUntil(lambda: window.slot_list.count() > 0)
    window.slot_list.setCurrentRow(0)
    window._load_selected()   # setCurrentRow does not always fire currentItemChanged
    qtbot.waitUntil(lambda: window.handle is not None, timeout=5000)


def test_window_open_preview_save_restore(qtbot, origin, monkeypatch):
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: QMessageBox.Yes))
    root, data = origin
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    assert (0, 'cash') in win.money_spins, win.money_spins
    spin, old = win.money_spins[(0, 'cash')]
    assert old == 100
    spin.setValue(5000)
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0, timeout=2000)
    win.preview_btn.click()
    qtbot.waitUntil(lambda: win.save_btn.isEnabled(), timeout=5000)
    assert '5000' in win.preview_text.toPlainText()
    win.save_btn.click()
    qtbot.waitUntil(lambda: (root / 'saves' / platforms.USER / platforms.SCID / platforms.container_folder('SARC0001') / 'v2').is_dir(), timeout=5000)
    cdir = root / 'saves' / platforms.USER / platforms.SCID / platforms.container_folder('SARC0001')
    assert (cdir / 'v2').is_dir()
    assert win.backup_combo.count() == 1
    bid = win.backup_combo.currentData()
    assert bid
    out = api.restore(bid)                       # what the Restore button calls after its confirm dialog
    assert out['removedVersion'] == 2
    assert not (cdir / 'v2').exists()


def test_window_no_keys_label(qtbot):
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    win.refresh_origins()
    assert 'No decryption keys' in win.keys_label.text()


def test_window_consumables_tab(qtbot, consum_origin, monkeypatch):
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: QMessageBox.Yes))
    _root, data = consum_origin
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    assert any(k[0] == 'lucia' and k[1] == 'zombix' for k in win.consumable_spins)
    assert any(k[1] == 'pistol' for k in win.ammo_spins)
    page = win.page_by_id('consumables')
    page._max_all()
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0, timeout=2000)
    win.preview_btn.click()
    qtbot.waitUntil(lambda: win.save_btn.isEnabled(), timeout=5000)
    assert 'Zombix' in win.preview_text.toPlainText()


def test_pending_edits_discard(qtbot, origin, monkeypatch):
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: QMessageBox.Yes))
    _root, data = origin
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    spin, old = win.money_spins[(0, 'cash')]
    spin.setValue(old + 1)
    qtbot.waitUntil(lambda: len(win.collect_pending()) == 1)
    win._discard_pending(quiet=True)
    qtbot.waitUntil(lambda: len(win.collect_pending()) == 0)
    assert win.money_spins[(0, 'cash')][0].value() == old


def test_schema_keys_have_window_handlers():
    schema = api.schema()
    edit_keys = set(schema['editKeys'])
    handled = set(api.handled_edit_keys())
    assert edit_keys == handled
    # every window page declares handles that are real edit keys
    for page in schema['windowPages']:
        assert page['handles']
        for k in page['handles']:
            assert k in edit_keys, (page['id'], k)


def test_visit_all_pages_no_changes_same_bytes(qtbot, origin, monkeypatch):
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: QMessageBox.Yes))
    _root, data = origin
    win = MainWindow(auto_detect=False)
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    original = win.handle['jsav']
    # visit every page (visible)
    for i in range(win.sidebar.count()):
        win.sidebar.setCurrentRow(i)
    # also enable experimental and visit those pages
    win.exp_toggle.setChecked(True)
    for i in range(win.sidebar.count()):
        win.sidebar.setCurrentRow(i)
    win.exp_toggle.setChecked(False)
    # no pending edits from merely visiting pages
    assert win.collect_pending() == []
    body = win._merged_body()
    assert body == {}
    assert not win.save_btn.isEnabled()
    # invariant: no edits collected => decrypted bytes unchanged.
    # (patch.prepare refuses an empty no-op by design; the GUI enforces this by disabling Save.)
    from vicecustom.core import savedit
    data2, log = savedit.apply(original, {})
    assert data2 == original
    assert log == []


def test_window_edits_match_cli(qtbot, consum_origin):
    _root, data = consum_origin
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)

    # money
    if win.money_spins:
        (inv, kind), (spin, _old) = next(iter(win.money_spins.items()))
        new_val = min(5000, spin.maximum()) if spin.maximum() >= 5000 else spin.maximum()
        spin.setValue(new_val)
        who = 'lucia' if inv == 0 else 'jason'
        qtbot.waitUntil(lambda: any(pe.field.startswith('money.') for pe in win.collect_pending()))
        gui_body = win._merged_body()
        cli_body = api.build_set_edits(win.handle['jsav'], [('money.%s.%s' % (kind, who), str(new_val))])
        assert gui_body == cli_body
        win._discard_pending(quiet=True)

    # ammo
    (inv, typ), (spin, old) = next(iter(win.ammo_spins.items()))
    spin.setValue(min(old + 1, spin.maximum()))
    qtbot.waitUntil(lambda: any(pe.field.startswith('ammo.') for pe in win.collect_pending()))
    gui_body = win._merged_body()
    who = 'lucia' if inv == 0 else 'jason'
    cli_body = api.build_set_edits(win.handle['jsav'], [('ammo.%s.%s' % (typ, who), str(min(old + 1, spin.maximum())))])
    assert gui_body == cli_body
    win._discard_pending(quiet=True)

    # consumables
    key = next(k for k in win.consumable_spins if k[0] == 'lucia' and k[1] == 'zombix')
    spin, old, mx = win.consumable_spins[key]
    spin.setValue(1)
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0)
    gui_body = win._merged_body()
    cli_body = api.build_set_edits(win.handle['jsav'], [('consumables.zombix.lucia', '1')])
    assert gui_body == cli_body


def test_window_stats_dict_matches_api(qtbot, origin, monkeypatch):
    _root, data = origin
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    page = win.page_by_id('stats')
    assert page is not None
    # If synthetic save has no featured stats, inject a fake row to test the page logic.
    if not page.rows:
        page.rows = [{
            'id': 'test:grp:0', 'specId': 'test', 'category': 'cat', 'label': 'Test stat — lucia',
            'baseLabel': 'Test stat', 'owner': 'lucia', 'ownerNum': 1,
            'group': '$0x085ee24c', 'row': 0, 'base': 1, 'qual': 0,
            'type': 'int32', 'value': 10, 'risk': 'caution', 'max': 99, 'maxWhy': '',
        }]
        page._render()
    row = page.rows[0]
    page.table.setCurrentRow(0)
    new_val = (row['value'] or 0) + 1
    page.value_spin.setText(str(new_val))
    page._set_selected()
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0)
    gui_body = win._merged_body()
    expected = api.build_stats_edit(row, new_val)
    assert gui_body == expected


def test_window_raw_fix_inventory_dict(qtbot, origin):
    _root, data = origin
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    win.exp_toggle.setChecked(True)
    page = win.page_by_id('raw')
    assert page is not None
    page.fixinv.setChecked(True)
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0)
    gui_body = win._merged_body()
    assert gui_body == api.build_fix_inventory()


def test_window_completion_dict(qtbot, origin):
    _root, data = origin
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    page = win.page_by_id('completion')
    assert page is not None
    # pick first key
    key = next(iter(page.checks.keys()))
    cb, mode, _w = page.checks[key]
    cb.setChecked(True)
    mode.setCurrentIndex(0)  # all
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0)
    gui_body = win._merged_body()
    assert gui_body == {'completion': {key: 'all'}}


def test_window_world_relationship_dict(qtbot, origin):
    _root, data = origin
    win = MainWindow(auto_detect=False)
    win._sync = True
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    page = win.page_by_id('world')
    cb, kind, val = page.world_fields['relationship']
    cb.setChecked(True)
    val.setText('5')
    qtbot.waitUntil(lambda: any(pe.field == 'world.relationship' for pe in win.collect_pending()))
    gui_body = win._merged_body()
    assert gui_body['world']['relationship'] == 5


def test_window_guns_fixvariants_dict(qtbot, origin):
    _root, data = origin
    win = MainWindow(auto_detect=False); win._sync=True; qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    win.exp_toggle.setChecked(True)
    page = win.page_by_id('guns')
    page.fixv.setChecked(True)
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0)
    assert win._merged_body() == {'fixVariants': True}


def test_window_items_add_dict(qtbot, origin):
    _root, data = origin
    win = MainWindow(auto_detect=False); win._sync=True; qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    win.exp_toggle.setChecked(True)
    page = win.page_by_id('items')
    page.who.setCurrentText('lucia')
    page.action.setCurrentIndex(0)
    page.item_hash.setText('0x1234abcd')
    page._add()
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0)
    assert win._merged_body() == {'items': {'add': [{'owner': 'lucia', 'item': '0x1234abcd'}]}}


def test_window_outfits_clear_trunk_dict(qtbot, origin):
    _root, data = origin
    win = MainWindow(auto_detect=False); win._sync=True; qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    win.exp_toggle.setChecked(True)
    page = win.page_by_id('outfits')
    page.clear_who.setCurrentText('lucia')
    page.clear_btn.setChecked(True)
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0)
    assert win._merged_body() == {'clearTrunkOutfits': 'lucia'}


def test_window_appearance_storyhair_dict(qtbot, origin):
    _root, data = origin
    win = MainWindow(auto_detect=False); win._sync=True; qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    win.exp_toggle.setChecked(True)
    page = win.page_by_id('appearance')
    page.who.setCurrentText('lucia')
    page.action.setCurrentText('storyHair')
    page.field.setText('style')
    page.value.setText('0x12345678')
    page._add()
    qtbot.waitUntil(lambda: len(win.collect_pending()) > 0)
    assert win._merged_body() == {'storyHair': {'lucia': {'style': '0x12345678'}}}
