"""Windows Firewall and pairing (1.52.0, winfirewall.py), with Windows mocked: which inbound rules cover TCP 1004-1005 and
UDP 1006 for Save Garage on the Private profile, a Public network, third-party firewalls, and the elevated add that runs
only on request (cancelled, added, failed). No PowerShell or netsh runs here."""
import email.message
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import winfirewall as W

PROG = r'C:\Save Garage\app\python\python.exe'


def rule(name, protocol='TCP', port='Any', profile='Private', program='Any', action='Allow'):
    return {'name': name, 'action': action, 'profile': profile, 'protocol': protocol, 'port': port, 'program': program}


def raw(rules=(), profiles=None, firewall=None, third=None):
    return {'rules': list(rules), 'profiles': profiles if profiles is not None else [{'alias': 'Wi-Fi', 'category': 'Private'}],
            'firewall': firewall if firewall is not None else [{'name': 'Domain', 'enabled': 'True'}, {'name': 'Private', 'enabled': 'True'},
                                                                {'name': 'Public', 'enabled': 'True'}],
            'thirdParty': third}


class FakeWindows:
    """run= for winfirewall: answers the status PowerShell with the current rules, and the elevated add with a return
    code (adding the rules when it is 0). Records every command."""
    def __init__(self, rules=(), code=0, **kw):
        self.rules, self.code, self.kw, self.calls = list(rules), code, kw, []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        script = cmd[-1]
        if 'Start-Process' in script:
            if self.code == 0:
                self.rules += [rule(W.RULE_TCP, 'TCP', '1004-1005', 'Private', PROG), rule(W.RULE_UDP, 'UDP', '1006', 'Private', PROG)]
            return subprocess.CompletedProcess(cmd, self.code, '', '')
        return subprocess.CompletedProcess(cmd, 0, json.dumps(raw(self.rules, **self.kw)), '')


class Evaluate(unittest.TestCase):
    def test_no_rules_means_all_three_missing(self):
        r = W.evaluate(raw(), PROG)
        self.assertEqual(r['missing'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])
        self.assertTrue(r['needsRules'])

    def test_save_garage_rules_cover_everything(self):
        r = W.evaluate(raw([rule('a', 'TCP', '1004-1005', 'Private', PROG), rule('b', 'UDP', '1006', 'Private', PROG.upper())]), PROG)
        self.assertEqual((r['missing'], r['blocked'], r['needsRules']), ([], [], False))

    def test_the_old_help_rule_covers_tcp_only(self):
        r = W.evaluate(raw([rule(W.RULE_TCP, 'TCP', '1004-1005', 'Private', PROG)]), PROG)
        self.assertEqual(r['missing'], ['UDP 1006'])

    def test_windows_prompt_rule_for_the_program_any_port(self):
        r = W.evaluate(raw([rule('python', 'TCP', 'Any', 'Private, Public', PROG), rule('python', 'UDP', 'Any', 'Private, Public', PROG)]), PROG)
        self.assertEqual(r['missing'], [])

    def test_rules_for_another_program_profile_or_port_dont_count(self):
        r = W.evaluate(raw([rule('x', 'TCP', '1004-1005', 'Private', r'C:\other.exe'), rule('y', 'UDP', '1006', 'Public', PROG),
                            rule('z', 'TCP', '80,443,RPC', 'Any', 'Any'), rule('w', 'UDP', '1007-2000', 'Any', 'Any')]), PROG)
        self.assertEqual(r['missing'], ['TCP 1004', 'TCP 1005', 'UDP 1006'])

    def test_protocol_numbers_and_comma_lists(self):
        r = W.evaluate(raw([rule('a', '6', '1000,1004-1005', 'Domain, Private', 'Any'), rule('b', 'Any', '1006', 'Any', 'Any')]), PROG)
        self.assertEqual(r['missing'], [])

    def test_a_block_rule_wins(self):
        r = W.evaluate(raw([rule('a', 'TCP', 'Any', 'Any', PROG), rule('b', 'UDP', 'Any', 'Any', PROG),
                            rule('python', 'TCP', 'Any', 'Private', PROG, 'Block')]), PROG)
        self.assertEqual(r['blocked'], ['TCP 1004', 'TCP 1005'])
        self.assertTrue(r['needsRules'])

    def test_firewall_off_for_private_needs_nothing(self):
        r = W.evaluate(raw(firewall=[{'name': 'Private', 'enabled': 'False'}]), PROG)
        self.assertEqual((r['firewallOn'], r['missing'], r['needsRules']), (False, [], False))

    def test_public_network_and_third_party_firewalls(self):
        r = W.evaluate(raw(profiles=[{'alias': 'Ethernet', 'category': 'Public'}, {'alias': 'Wi-Fi', 'category': 'Private'}],
                           third=['Avast Antivirus', 'Windows Defender Firewall', 'Norton 360']), PROG)
        self.assertEqual(r['public'], ['Ethernet'])
        self.assertEqual(r['thirdParty'], ['Avast Antivirus', 'Norton 360'])

    def test_single_objects_from_convertto_json(self):
        r = W.evaluate({'rules': rule('a', 'Any', 'Any', 'Any', 'Any'), 'profiles': {'alias': 'Wi-Fi', 'category': 'Public'},
                        'firewall': None, 'thirdParty': 'Norton 360'}, PROG)
        self.assertEqual((r['missing'], r['public'], r['thirdParty']), ([], ['Wi-Fi'], ['Norton 360']))


class StatusAndAllow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        p = patch.object(W, 'supported', return_value=True)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_status_is_read_only(self):
        win = FakeWindows()
        r = W.status(PROG, run=win)
        self.assertTrue(r['checked'])
        self.assertEqual(len(win.calls), 1)
        script = win.calls[0][-1]
        for word in ('Start-Process', 'RunAs', 'netsh', 'New-NetFirewallRule', 'Set-Net', 'Remove-'):
            self.assertNotIn(word, script)
        self.assertIn('Get-NetFirewallRule', script)
        self.assertIn('SecurityCenter2', script)

    def test_status_when_powershell_fails(self):
        def boom(cmd, **kw):
            raise OSError('no powershell')
        self.assertEqual(W.status(PROG, run=boom), {'supported': True, 'checked': False})
        self.assertFalse(W.status(PROG, run=lambda c, **k: subprocess.CompletedProcess(c, 1, 'not json', ''))['checked'])

    def test_allow_adds_both_rules_elevated(self):
        win = FakeWindows()
        r = W.allow(self.data, PROG, run=win)
        self.assertEqual(r['result'], 'added')
        self.assertEqual(r['status']['missing'], [])
        elevate = win.calls[0][-1]
        self.assertIn("Start-Process -FilePath 'netsh.exe'", elevate)
        self.assertIn('-Verb RunAs', elevate)
        self.assertFalse((self.data / 'firewall_rules.txt').exists())      # the script file is removed afterwards

    def test_the_netsh_script(self):
        s = W.netsh_script(PROG)
        lines = [x for x in s.split('\r\n') if x]
        self.assertEqual(len(lines), 2)
        for line, proto, port in zip(lines, ('TCP', 'UDP'), ('1004-1005', '1006')):
            self.assertTrue(line.startswith('advfirewall firewall add rule name="Save Garage PS5 '))
            for part in ('dir=in', 'action=allow', 'program="%s"' % PROG, 'profile=private', 'remoteip=localsubnet',
                         'protocol=' + proto, 'localport=' + port):
                self.assertIn(part, line)

    def test_cancelled_uac_prompt(self):
        win = FakeWindows(code=W.CANCELLED)
        r = W.allow(self.data, PROG, run=win)
        self.assertEqual(r['result'], 'cancelled')
        self.assertTrue(r['status']['needsRules'])

    def test_failed_add(self):
        self.assertEqual(W.allow(self.data, PROG, run=FakeWindows(code=1))['result'], 'failed')

    def test_a_quote_in_the_path_is_refused(self):
        win = FakeWindows()
        self.assertEqual(W.allow(self.data, 'C:\\a"b\\python.exe', run=win)['result'], 'failed')
        self.assertFalse(any('Start-Process' in c[-1] for c in win.calls))

    def test_single_quote_in_the_data_folder_is_escaped(self):
        cmd = W.elevate_command(Path("C:/Users/O'Neil/SaveGarage/firewall_rules.txt"))
        self.assertIn("O''Neil", cmd)


class Api(unittest.TestCase):
    def call(self, method, path):
        import app
        h = app.H.__new__(app.H)
        h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
        h.requestline = '%s %s HTTP/1.1' % (method, path)
        h.headers = email.message.Message()
        h.headers['Host'] = 'localhost'
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', '2'
        h.rfile, h.wfile = io.BytesIO(b'{}'), io.BytesIO()
        getattr(h, 'do_' + method)()
        head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
        return int(head.split()[1]), json.loads(answer)

    def test_off_windows(self):
        with patch.object(W, 'supported', return_value=False):
            self.assertEqual(self.call('GET', '/api/firewall'), (200, {'supported': False}))
            code, out = self.call('POST', '/api/firewall/allow')
            self.assertNotEqual(code, 200)

    def test_on_windows_mocked(self):
        import app
        with patch.object(W, 'supported', return_value=True), patch.object(W, 'status', return_value={'supported': True, 'checked': True, 'missing': []}) as st, \
                patch.object(W, 'allow', return_value={'result': 'added', 'status': {}}) as al:
            self.assertEqual(self.call('GET', '/api/firewall')[1]['missing'], [])
            self.assertEqual(self.call('POST', '/api/firewall/allow')[1]['result'], 'added')
            st.assert_called_once_with(app.PY)
            al.assert_called_once_with(app.DATA, app.PY)


if __name__ == '__main__':
    unittest.main()
