"""Qt window smoke tests (run offscreen): open a synthetic slot, preview, save, restore."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest

pytest.importorskip('pytestqt')

from vicecustom import api  # noqa: E402
from vicecustom.core import platforms  # noqa: E402
from vicecustom.gui import MainWindow  # noqa: E402


def _open_first_slot(qtbot, window, data):
    window.refresh_origins(str(data))
    qtbot.waitUntil(lambda: window.slot_list.count() > 0)
    window.slot_list.setCurrentRow(0)
    window._load_selected()   # setCurrentRow does not always fire currentItemChanged
    assert window.handle is not None


def test_window_open_preview_save_restore(qtbot, origin):
    root, data = origin
    win = MainWindow()
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    assert (0, 'cash') in win.money_spins, win.money_spins
    spin, old = win.money_spins[(0, 'cash')]
    assert old == 100
    spin.setValue(5000)
    assert not win.save_btn.isEnabled()          # changing a widget clears the preview
    win.preview_btn.click()
    assert '5000' in win.preview_text.toPlainText()
    assert win.save_btn.isEnabled()
    win.save_btn.click()
    assert 'Written' in win.status.text()
    cdir = root / 'saves' / platforms.USER / platforms.SCID / platforms.container_folder('SARC0001')
    assert (cdir / 'v2').is_dir()
    assert win.backup_combo.count() == 1
    bid = win.backup_combo.currentData()
    assert bid
    out = api.restore(bid)                       # what the Restore button calls after its confirm dialog
    assert out['removedVersion'] == 2
    assert not (cdir / 'v2').exists()


def test_window_no_keys_label(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    assert 'No decryption keys' in win.keys_label.text()


def test_window_consumables_tab(qtbot, consum_origin):
    _root, data = consum_origin
    win = MainWindow()
    qtbot.addWidget(win)
    _open_first_slot(qtbot, win, data)
    assert any(k[0] == 'lucia' and k[1] == 'zombix' for k in win.consumable_spins)
    assert any(k[1] == 'pistol' for k in win.ammo_spins)
    win._max_consumables()
    win.preview_btn.click()
    assert 'Zombix' in win.preview_text.toPlainText()
    assert win.save_btn.isEnabled()
