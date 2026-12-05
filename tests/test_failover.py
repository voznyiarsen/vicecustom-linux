"""Key failover (private, 1.38.0): OracleRelay(local=...) serves transfer keys from GarlicSaves when it is healthy and
from the local worker when GarlicSaves is rate limited, busy or too slow. Nothing goes to a network: a fake GarlicSaves
(Garlic.derive stubbed) and a fake local worker stand in."""
import socket
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import garlic
import localworker
import xboxsave
import os
import tempfile
import zipfile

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


class Recorder:
    """Stands in for GarlicSaves or a worker: each op returns a tag, or raises what it was told to."""

    def __init__(self, tag, raise_on=None):
        self.tag, self.raise_on, self.calls = tag, raise_on or {}, []

    def _do(self, op, a, k):
        self.calls.append((op, a, k))
        if op in self.raise_on:
            raise self.raise_on[op]
        return '%s:%s' % (self.tag, op)

    def decrypt(self, *a, **k):
        return self._do('decrypt', a, k)

    def encrypt(self, *a, **k):
        return self._do('encrypt', a, k)

    def resign(self, *a, **k):
        return self._do('resign', a, k)

    def reachable(self):
        return True

    greeting = 'hello'                                    # a passthrough attribute


class FailoverRouting(unittest.TestCase):
    def test_primary_used_when_it_works(self):
        g, w = Recorder('G'), Recorder('W')
        f = garlic.FailoverGarlic(g, w)
        self.assertEqual(f.decrypt('img', 'out'), 'G:decrypt')
        self.assertEqual(w.calls, [])                     # the worker was never touched
        self.assertEqual(f.failovers, {'decrypt': 0, 'encrypt': 0, 'resign': 0})

    def test_fails_over_on_busy_down_or_unreachable(self):
        for err in (garlic.RateLimited(429, 30), garlic.Unavailable(503), garlic.NetworkError('none')):
            g = Recorder('G', {'decrypt': err})
            w = Recorder('W')
            f = garlic.FailoverGarlic(g, w)
            self.assertEqual(f.decrypt('img', 'out', on_status=None), 'W:decrypt')
            self.assertEqual(len(w.calls), 1)
            self.assertEqual(f.failovers['decrypt'], 1)

    def test_bad_save_errors_never_fail_over(self):
        for err in (garlic.BadRequest(400), garlic.KeyDisabled(403)):
            g = Recorder('G', {'encrypt': err})
            w = Recorder('W')
            f = garlic.FailoverGarlic(g, w)
            with self.assertRaises(type(err)):
                f.encrypt('ws', 'acct', 'out')
            self.assertEqual(w.calls, [])                 # a bad save is not retried on the worker
            self.assertEqual(f.failovers['encrypt'], 0)

    def test_no_fallback_reraises(self):
        g = Recorder('G', {'resign': garlic.Unavailable(503)})
        f = garlic.FailoverGarlic(g, None)
        with self.assertRaises(garlic.Unavailable):
            f.resign('img', 'acct', 'out')

    def test_other_attributes_pass_through_to_primary(self):
        f = garlic.FailoverGarlic(Recorder('G'), Recorder('W'))
        self.assertEqual(f.greeting, 'hello')
        self.assertTrue(f.reachable())

    def test_args_and_kwargs_reach_the_fallback_unchanged(self):
        g = Recorder('G', {'decrypt': garlic.NetworkError('none')})
        w = Recorder('W')
        garlic.FailoverGarlic(g, w).decrypt('image', 'outdir', on_status='cb')
        self.assertEqual(w.calls, [('decrypt', ('image', 'outdir'), {'on_status': 'cb'})])


class SaveQueueFailover(unittest.TestCase):
    def setUp(self):
        self.elapsed = 0.0
        clock = SimpleNamespace(monotonic=lambda: self.elapsed, sleep=self.sleep)
        clock_patch = patch.object(garlic, 'time', clock)
        clock_patch.start()
        self.addCleanup(clock_patch.stop)

        self.status = lambda: 'queued'
        self.primary = garlic.Garlic('https://garlic.invalid', 'k' * 32, '')
        self.primary._submit = Mock(return_value='j1')
        self.primary._json = Mock(side_effect=lambda *a, **k: {'status': self.status()})
        self.primary._result = Mock(side_effect=self.write_result)
        self.backup = Recorder('W')
        self.notes = []
        self.router = garlic.FailoverGarlic(self.primary, self.backup, notify=lambda *note: self.notes.append(note))
        out = tempfile.TemporaryDirectory()
        self.addCleanup(out.cleanup)
        self.out = Path(out.name)

    def sleep(self, seconds):
        self.elapsed += seconds

    @staticmethod
    def write_result(job_id, dest):
        with zipfile.ZipFile(dest, 'w') as z:
            z.writestr('slot/test.txt', 'synthetic')

    def decrypt(self):
        return self.router.decrypt('image', str(self.out))

    def test_queued_job_switches_early_and_next_job_skips_the_primary_until_backoff_ends(self):
        self.assertEqual(self.decrypt(), 'W:decrypt')
        self.assertEqual(self.elapsed, 180)
        self.assertIsInstance(self.notes[0][2], garlic.QueueBusy)
        self.primary._result.assert_not_called()
        self.assertEqual(self.router.encrypt('workspace', 'account', 'output'), 'W:encrypt')
        self.primary._submit.assert_called_once()

        self.elapsed += 120
        self.status = lambda: 'done'
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual(self.primary._submit.call_count, 2)
        self.assertEqual([op for op, _, _ in self.backup.calls], ['decrypt', 'encrypt'])

    def test_a_running_job_switches_at_the_twenty_minute_deadline(self):
        self.status = lambda: 'running'
        self.assertEqual(self.decrypt(), 'W:decrypt')
        self.assertEqual(self.elapsed, 20 * 60)
        self.assertIsInstance(self.notes[0][2], garlic.JobTimedOut)
        self.primary._result.assert_not_called()
        self.assertFalse(self.primary.queue_busy())

    def test_a_failed_early_backup_continues_polling_the_same_job(self):
        self.backup.raise_on['decrypt'] = garlic.Unavailable(503)
        self.status = lambda: 'pending' if self.elapsed < 210 else 'done'
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual(self.elapsed, 210)
        self.assertEqual(len(self.backup.calls), 1)
        self.primary._submit.assert_called_once()
        self.primary._result.assert_called_once_with('j1', str(self.out / 'image.zip'))
        self.assertFalse(self.primary.queue_busy())

    def test_a_failed_backup_first_attempt_submits_to_the_primary(self):
        self.primary.queue_busy_until = 120
        self.backup.raise_on['decrypt'] = garlic.NetworkError('network: no answer')
        self.status = lambda: 'done'
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual(len(self.backup.calls), 1)
        self.primary._submit.assert_called_once()
        self.assertFalse(self.primary.queue_busy())

    def test_backup_setting_prevents_switching_early_and_on_timeout(self):
        self.primary.queue_busy_until = 120
        self.router.allowed = lambda: False
        with self.assertRaises(garlic.JobTimedOut):
            self.decrypt()
        self.assertEqual(self.elapsed, 20 * 60)
        self.primary._submit.assert_called_once()
        self.assertEqual(self.backup.calls, [])


    # ---- review of pull request #122 (1.50.0): one result per operation, the setting, cancel, the window
    def test_the_original_job_finishing_while_the_backup_runs_is_never_used(self):
        polls = []
        self.primary._json = Mock(side_effect=lambda *a, **k: polls.append(self.elapsed) or {'status': self.status()})

        def backup_encrypt(ws, account, out_path, **kw):
            self.status = lambda: 'done'                    # GarlicSaves finishes the same save meanwhile
            self.elapsed += 40
            Path(out_path).write_bytes(b'B' * 0x1000)
            return out_path
        self.backup.encrypt = backup_encrypt
        out = self.out / 'slot'
        self.assertEqual(self.router.encrypt('ws.zip', 'account', str(out)), str(out))
        self.assertEqual(out.read_bytes(), b'B' * 0x1000)    # the backup's image, and only it
        self.primary._result.assert_not_called()             # GarlicSaves' result is never downloaded
        self.assertEqual(max(polls), 180)                    # and its job is not asked about again
        self.assertEqual(sorted(os.listdir(self.out)), ['slot'])

    def test_each_slot_gets_its_own_result_in_the_backup_first_window(self):
        def backup_encrypt(ws, account, out_path, **kw):
            Path(out_path).write_bytes(ws.encode() * 0x400)
            return out_path
        self.backup.encrypt = backup_encrypt
        a, b = self.out / 'SARC0000', self.out / 'SARC0001'
        self.assertEqual(self.router.encrypt('A', 'account', str(a)), str(a))     # queued 180 s: the backup did it
        self.assertEqual(self.router.encrypt('B', 'account', str(b)), str(b))     # the window: the backup first
        self.assertEqual((a.read_bytes()[:1], b.read_bytes()[:1]), (b'A', b'B'))
        self.primary._submit.assert_called_once()
        self.primary._result.assert_not_called()

    def test_a_failed_early_backup_uses_the_original_result_once(self):
        def backup_decrypt(*a, **k):
            self.status = lambda: 'done'                    # GarlicSaves finished while the backup was failing
            raise garlic.Unavailable(503)
        self.backup.decrypt = backup_decrypt
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.primary._result.assert_called_once()
        self.assertEqual([n[1] for n in self.notes], ['start', 'failed', 'resume'])

    def test_any_error_from_the_early_backup_leaves_the_job_to_garlicsaves(self):
        self.backup.raise_on['decrypt'] = OSError('disk full')
        self.status = lambda: 'queued' if self.elapsed < 200 else 'done'
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual(len(self.backup.calls), 1)

    def test_switched_off_while_the_job_waits_sends_nothing(self):
        on = {'v': True}
        self.router.allowed = lambda: on['v']
        self.status = lambda: on.update(v=self.elapsed < 100) or ('queued' if self.elapsed < 400 else 'done')
        self.assertEqual(self.decrypt(), str(self.out / 'slot'))
        self.assertEqual(self.backup.calls, [])
        self.assertEqual(self.notes, [])

    def test_cancel_stops_the_wait_and_nothing_goes_to_the_backup(self):
        stop = {'set': False}

        def wait(seconds):
            self.elapsed += seconds
            stop['set'] = self.elapsed >= 60
            return stop['set']
        self.primary.stop = SimpleNamespace(is_set=lambda: stop['set'], wait=wait)
        with self.assertRaises(garlic.Cancelled):
            self.decrypt()
        self.assertLess(self.elapsed, 70)
        self.assertEqual(self.backup.calls, [])
        self.assertNotIsInstance(garlic.Cancelled(), garlic.GarlicError)

    def test_the_backup_first_window_runs_from_when_the_backup_finished(self):
        def slow_backup(*a, **k):
            self.elapsed += 100
            return 'W:decrypt'
        self.backup.decrypt = slow_backup
        self.assertEqual(self.decrypt(), 'W:decrypt')
        self.assertEqual(self.elapsed, 280)
        self.elapsed = 390
        self.assertTrue(self.primary.queue_busy())
        self.elapsed = 400
        self.assertFalse(self.primary.queue_busy())
        self.primary.key = None                             # signed out: GarlicSaves' window means nothing
        self.elapsed = 300
        self.assertFalse(self.primary.queue_busy())

    def test_a_resign_still_queued_goes_to_the_backup_once(self):
        def backup_resign(image, account, out_path, **kw):
            Path(out_path).write_bytes(b'R' * 0x1000)
            return out_path
        self.backup.resign = backup_resign
        out = self.out / 'resigned'
        self.assertEqual(self.router.resign('image', 'account', str(out)), str(out))
        self.assertEqual(out.read_bytes(), b'R' * 0x1000)
        self.primary._result.assert_not_called()
        self.assertEqual(self.router.failovers['resign'], 1)


class SlayerCarrier(unittest.TestCase):
    """chives.dat keeps the original ASAV as the re-encode's template; the wrap must round-trip through xboxsave."""

    def test_wrap_round_trips(self):
        asav = b'ASAV' + bytes(500)                       # any blob starting with the ASAV magic
        chives = localworker._slayer_wrap('SARC0000', asav)
        self.assertTrue(chives.startswith(b'SLAYER1\0'))
        self.assertEqual(xboxsave.unwrap_slayer(chives), asav)

    def test_wrap_matches_the_name_and_size(self):
        asav = b'ASAV' + os.urandom(1234)
        chives = localworker._slayer_wrap('SARC0003', asav)
        self.assertIn(b'SARC0003', chives)
        self.assertEqual(xboxsave.unwrap_slayer(chives), asav)


class KeylessWorkerIsTransport(unittest.TestCase):
    """A worker with no codec keys leaves a decrypt folder as the helper gave it (the app never routes crypto to it)."""

    def test_decode_dir_is_skipped_without_the_magic(self):
        with tempfile.TemporaryDirectory() as d:
            # a folder with no ASAV file: _decode_dir must leave it untouched and add no chives.dat
            Path(d, 'SARC0000').write_bytes(b'JSAV' + bytes(40))
            Path(d, 'other').write_bytes(b'not a save')
            localworker._decode_dir(d, None if False else _dummy_keys())
            self.assertFalse(Path(d, 'chives.dat').exists())
            self.assertEqual(Path(d, 'SARC0000').read_bytes()[:4], b'JSAV')


def _dummy_keys():
    """A non-None keys object; _decode_dir only hands it to xboxsave for a real ASAV, so its value is never read here."""
    return object()


class PreflightReachable(unittest.TestCase):
    """A download or decrypt may go ahead when GarlicSaves is down but a crypto-capable worker can do the whole flow."""

    def test_backend_reachable(self):
        import app
        from unittest.mock import patch

        class R:
            def __init__(self, ok):
                self.ok = ok

            def reachable(self):
                return self.ok

        cases = [((True, None), True), ((False, None), False), ((False, R(True)), True), ((False, R(False)), False)]
        for (g_ok, worker), expected in cases:
            with patch.object(app, 'G', R(g_ok)), patch.object(app, '_CRYPTO_FALLBACK', worker):
                self.assertEqual(app.backend_reachable(), expected, (g_ok, worker))


if __name__ == '__main__':
    unittest.main()
