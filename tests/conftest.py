"""Shared test setup.

Kept save-behaviour tests from the web-app tree import engine modules by their old
bare names (``import savedit`` after putting ``engine/`` on sys.path). The engine now
lives in ``vicecustom/core`` as a package; importing every core module here and
registering it under its bare name too keeps one module object per engine module
(no split class identity between the package and the bare name).
"""
import importlib
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
CORE = ROOT / 'vicecustom' / 'core'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(CORE))

for _p in sorted(CORE.glob('*.py')):
    if _p.stem == '__init__':
        continue
    try:
        _mod = importlib.import_module('vicecustom.core.' + _p.stem)
    except Exception:
        continue
    sys.modules.setdefault(_p.stem, _mod)


@pytest.fixture
def fake_keys(monkeypatch):
    """Made-up AES keys installed in the isolated config folder; api.xbox_keys is patched to
    return them (the real file check verifies the game's fingerprint, which made-up keys fail)."""
    import originfx
    from vicecustom import api
    keys, _doc = originfx.made_up_keys()
    originfx.install_keys(keys)
    monkeypatch.setattr(api, 'xbox_keys', lambda: keys)
    return keys


@pytest.fixture
def origin(tmp_path, fake_keys):
    """A synthetic money-save origin; returns (title_root, data_dir)."""
    import originfx
    root = originfx.write_origin(tmp_path / 'game', originfx.money_save(), fake_keys)
    return root, root.parent


@pytest.fixture
def consum_origin(tmp_path, fake_keys):
    """A synthetic consumables/ammo-save origin; returns (title_root, data_dir)."""
    import originfx
    root = originfx.write_origin(tmp_path / 'game', originfx.consumables_save(), fake_keys)
    return root, root.parent


@pytest.fixture(autouse=True)
def _isolated_xdg(tmp_path_factory, monkeypatch):
    """Isolated XDG config/data and HOME per test; no real Wine prefixes or env overrides leak in."""
    base = tmp_path_factory.mktemp('vicehome')
    (base / 'home').mkdir()
    monkeypatch.setenv('HOME', str(base / 'home'))
    monkeypatch.setenv('XDG_CONFIG_HOME', str(base / 'config'))
    monkeypatch.setenv('XDG_DATA_HOME', str(base / 'data'))
    for var in ('APPDATA', 'LOCALAPPDATA', 'WINEPREFIX', 'STEAM_COMPAT_DATA_PATH',
                'VODKA_DATA_DIR', 'VICTORY_DATA_DIR', 'VICTORY_HOME', 'WHIPLASH_DATA_DIR'):
        monkeypatch.delenv(var, raising=False)
    return base
