"""vicecustom CLI: every subcommand on a synthetic origin, --json shapes, exit codes."""
import json

import pytest

from vicecustom import cli


def test_detect_list_show_json(origin, capsys):
    root, data = origin
    assert cli.main(['list', '--origin', str(data), '--json']) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed['saves'][0]['slot'] == 'SARC0001'
    assert cli.main(['detect', '--json']) == 0
    detected = json.loads(capsys.readouterr().out)
    assert 'origins' in detected and 'keysPath' in detected
    assert cli.main(['show', 'SARC0001', '--origin', str(data), '--section', 'money', '--json']) == 0
    money = json.loads(capsys.readouterr().out)
    cash = next(x for x in money['items'] if x['kind'] == 'cash' and x['inv'] == 0)
    assert cash['value'] == 100


def test_set_writes_and_dry_run_does_not(origin, capsys):
    root, data = origin
    assert cli.main(['set', 'SARC0001', 'money.cash.lucia=777', '--origin', str(data), '--dry-run']) == 0
    out = capsys.readouterr().out
    assert 'dry run' in out and '777' in out
    assert cli.main(['show', 'SARC0001', '--origin', str(data), '--section', 'money', '--json']) == 0
    cash = next(x for x in json.loads(capsys.readouterr().out)['items'] if x['kind'] == 'cash' and x['inv'] == 0)
    assert cash['value'] == 100                       # dry run wrote nothing
    assert cli.main(['set', 'SARC0001', 'money.cash.lucia=777', '--origin', str(data)]) == 0
    capsys.readouterr()
    assert cli.main(['show', 'SARC0001', '--origin', str(data), '--section', 'money', '--json']) == 0
    cash = next(x for x in json.loads(capsys.readouterr().out)['items'] if x['kind'] == 'cash' and x['inv'] == 0)
    assert cash['value'] == 777


def test_apply_file_and_errors(origin, tmp_path, capsys):
    root, data = origin
    edits = tmp_path / 'edits.json'
    edits.write_text(json.dumps({'money': [{'inv': 0, 'idx': 4, 'value': 100, 'newValue': 4242}]}))
    assert cli.main(['apply', 'SARC0001', str(edits), '--origin', str(data)]) == 0
    assert 'written' in capsys.readouterr().out
    bad = tmp_path / 'bad.json'
    bad.write_text('{not json')
    assert cli.main(['apply', 'SARC0001', str(bad), '--origin', str(data)]) == 1
    assert 'error:' in capsys.readouterr().err
    assert cli.main(['apply', 'SARC0001', str(tmp_path / 'missing.json'), '--origin', str(data)]) == 1
    assert cli.main(['set', 'SARC0001', 'bogus=1', '--origin', str(data)]) == 1
    capsys.readouterr()


def test_backups_restore_schema_keys(origin, tmp_path, capsys):
    root, data = origin
    assert cli.main(['set', 'SARC0001', 'money.cash.jason=55', '--origin', str(data)]) == 0
    capsys.readouterr()
    assert cli.main(['backups', '--json']) == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 1
    assert cli.main(['schema', 'money']) == 0
    assert 'cashMax' in capsys.readouterr().out
    assert cli.main(['restore', rows[0]['id']]) == 0
    capsys.readouterr()
    assert cli.main(['show', 'SARC0001', '--origin', str(data), '--section', 'money', '--json']) == 0
    cash = next(x for x in json.loads(capsys.readouterr().out)['items'] if x['kind'] == 'cash' and x['inv'] == 1)
    assert cash['value'] == 200
    assert cli.main(['keys', 'import', str(tmp_path / 'nope.py')]) == 1
    capsys.readouterr()


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(['--version'])
    assert e.value.code == 0
    out = capsys.readouterr().out
    assert 'vicecustom' in out and 'unofficial' in out and 'Save Garage' in out
