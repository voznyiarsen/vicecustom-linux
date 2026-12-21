"""vicecustom.api: detect/list/open/show/preview/apply/backups/restore/schema on synthetic origins."""
import hashlib
import json
import pathlib

import pytest

from vicecustom import api
from vicecustom.core import patch as core_patch


def test_detect_list_open_show(origin):
    root, data = origin
    out = api.detect(str(data))
    mine = [o for o in out['origins'] if o['path'] == str(root)]
    assert mine and mine[0]['saves'][0]['slot'] == 'SARC0001'
    info = api.list_origin(data)
    assert info['saves'][0]['title'] == 'Test Save'
    h = api.open_save(root, 'SARC0001')
    money = api.show(h, 'money')
    cash = next(x for x in money['items'] if x['kind'] == 'cash' and x['inv'] == 0)
    assert cash['value'] == 100
    assert cash['max'] == 20000


def test_preview_writes_nothing(origin):
    root, _data = origin
    h = api.open_save(root, 'SARC0001')
    blob = next((root / 'saves' / '0009000000000001' / '00000000-0000-0000-0000-00007952987a').glob('*'))
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (blob / 'v1').iterdir()}
    out = api.preview(h, {'money': [api.money_change(h['jsav'], 0, 'cash', 5000)]})
    assert out['log'][0]['to'] == 5000
    assert not (blob / 'v2').exists()
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (blob / 'v1').iterdir()} == before


def test_apply_then_restore(origin):
    root, _data = origin
    h = api.open_save(root, 'SARC0001')
    out = api.apply_edits(h, {'money': [api.money_change(h['jsav'], 0, 'cash', 5000)]})
    assert out['version'] == 2 and out['backupId']
    h2 = api.open_save(root, 'SARC0001')
    cash = next(x for x in api.show(h2, 'money')['items'] if x['kind'] == 'cash' and x['inv'] == 0)
    assert cash['value'] == 5000
    rows = api.backups()
    assert [r['id'] for r in rows] == [out['backupId']]
    res = api.restore(out['backupId'])
    assert res['removedVersion'] == 2
    h3 = api.open_save(root, 'SARC0001')
    cash = next(x for x in api.show(h3, 'money')['items'] if x['kind'] == 'cash' and x['inv'] == 0)
    assert cash['value'] == 100


def test_no_change_and_bad_edits(origin):
    root, _data = origin
    h = api.open_save(root, 'SARC0001')
    with pytest.raises(core_patch.PatchError) as e:
        api.preview(h, {})
    assert e.value.code == 'no_change'
    with pytest.raises(api.ApiError) as e:
        api.preview(h, {'money': 'notalist'})
    assert e.value.code == 'bad_edits'
    with pytest.raises(api.ApiError):
        api.preview(h, {'money': [{'inv': 0, 'idx': 0, 'value': 1, 'newValue': 2, 'stacks': 'yes'}]})


def test_missing_keys_message(origin, monkeypatch):
    from vicecustom import api as api2
    monkeypatch.setattr(api2, 'xbox_keys', lambda: None)
    with pytest.raises(api.ApiError) as e:
        api2.open_save(origin[0], 'SARC0001')
    assert e.value.code == 'xbox_keys_missing'
    assert 'keys import' in e.value.detail


def test_import_keys_rejects_made_up_file(tmp_path, fake_keys):
    import originfx
    _keys, doc = originfx.made_up_keys()
    f = tmp_path / 'gta6_save_tool.py'
    f.write_text(doc)
    with pytest.raises(api.ApiError) as e:
        api.import_keys(f)
    assert e.value.code == 'xbox_keys_unknown'
    with pytest.raises(api.ApiError):
        api.import_keys(tmp_path / 'missing.py')


def test_build_set_edits_money_and_errors(origin):
    root, _data = origin
    h = api.open_save(root, 'SARC0001')
    body = api.build_set_edits(h['jsav'], [('money.cash.lucia', '777'), ('money.bank.lucia', '9000')])
    assert [c['newValue'] for c in body['money']] == [777, 9000]
    # Jason has no bank row in this save -> error
    with pytest.raises(api.ApiError):
        api.build_set_edits(h['jsav'], [('money.bank.jason', '9000')])
    with pytest.raises(api.ApiError):
        api.build_set_edits(h['jsav'], [('bogus.field', '1')])
    with pytest.raises(api.ApiError):
        api.build_set_edits(h['jsav'], [('health', 'notanumber')])


def test_set_ammo_and_consumables(consum_origin):
    root, _data = consum_origin
    h = api.open_save(root, 'SARC0001')
    body = api.build_set_edits(h['jsav'], [('ammo.pistol.lucia', '100'),
                                           ('consumables.zombix.lucia', 'max')])
    assert body['ammo'][0]['newValue'] == 100
    out = api.preview(h, body)
    assert any(x.get('what') == 'ammo' for x in out['log'])
    assert any(x.get('what') == 'consumables' for x in out['log'])


def test_schema_sections():
    s = api.schema()
    assert 'cash' in s['money']['kinds'] and s['money']['cashMax'] == 20000
    assert 'zombix' in s['consumables']['items']
    assert api.schema('ammo')['ammo']['full']['pistol'] == 100
    with pytest.raises(api.ApiError):
        api.schema('bogus')
