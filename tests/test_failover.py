"""Key failover (private, 1.38.0): OracleRelay(local=...) serves transfer keys from GarlicSaves when it is healthy and
from the local worker when GarlicSaves is rate limited, busy or too slow. Nothing goes to a network: a fake GarlicSaves
(Garlic.derive stubbed) and a fake local worker stand in."""
import socket
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import garlic

LOCAL = b'L' * 40
REMOTE = b'R' * 40


class FakeLocal:
    def __init__(self):
        self.calls = 0

    def derive(self, c, s, wanted=None):
        self.calls += 1
        return LOCAL


class Relay:
    """An OracleRelay wrapping a real Garlic whose derive/limited/health we drive."""
    def __init__(self, **g):
        self.gar = garlic.Garlic('https://x', 'k' * 32, '')
        self.behave = g
        self.local = FakeLocal()
        self.r = garlic.OracleRelay(self.gar, wait=30, local=self.local)

    def ask(self):
        c = socket.create_connection(('127.0.0.1', self.r.port), timeout=5)
        c.sendall(b'\0' * 32)
        out = b''
        while len(out) < 40:
            b = c.recv(40 - len(out))
            if not b:
                break
            out += b
        c.close()
        return out


class Failover(unittest.TestCase):
    def relay(self):
        return Relay()

    def test_healthy_uses_garlicsaves(self):
        R = self.relay()
        with patch.object(R.gar, 'derive', return_value=REMOTE):
            self.assertEqual(R.ask(), REMOTE)
        self.assertEqual(R.local.calls, 0)

    def test_rate_limited_uses_the_local_worker(self):
        R = self.relay()
        R.gar.limited_until = time.monotonic() + 3600
        with patch.object(R.gar, 'derive', side_effect=AssertionError('must not ask GarlicSaves while limited')):
            self.assertEqual(R.ask(), LOCAL)
        self.assertEqual((R.local.calls, R.r.local_keys), (1, 1))

    def test_a_failed_attempt_falls_over_and_the_next_goes_local_first(self):
        R = self.relay()
        with patch.object(R.gar, 'derive', side_effect=garlic.GarlicError('derive failed: timeout')):
            self.assertEqual(R.ask(), LOCAL)                 # first: GarlicSaves fails, local serves
        self.assertEqual(R.gar.health.state()['state'], 'busy')
        with patch.object(R.gar, 'derive', side_effect=AssertionError('next should go local first')):
            self.assertEqual(R.ask(), LOCAL)                 # second: health busy, straight to local
        self.assertEqual(R.local.calls, 2)

    def test_a_refusal_also_falls_over(self):
        R = self.relay()
        with patch.object(R.gar, 'derive', side_effect=garlic.RateLimited(429, 3600)):
            self.assertEqual(R.ask(), LOCAL)
        self.assertEqual(R.local.calls, 1)

    def test_without_a_local_worker_nothing_changes(self):
        gar = garlic.Garlic('https://x', 'k' * 32, '')
        r = garlic.OracleRelay(gar, wait=30)                 # no local
        with patch.object(gar, 'derive', return_value=REMOTE):
            c = socket.create_connection(('127.0.0.1', r.port), timeout=5)
            c.sendall(b'\0' * 32)
            out = b''
            while len(out) < 40:
                b = c.recv(40 - len(out))
                if not b:
                    break
                out += b
            c.close()
        self.assertEqual(out, REMOTE)


if __name__ == '__main__':
    unittest.main()
