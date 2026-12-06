# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""An end-to-end simulation of a save's crypto job with its failover (1.51.0): a fake GarlicSaves and a fake backup
service (savegarage.dev's relay) as HTTP servers on 127.0.0.1, and the engine's own garlic.Garlic, relayworker.RelayCrypto
and garlic.FailoverGarlic talking to them through curl, as they do for real. Nothing goes to a network.

Time is scaled: every wait of the engine and of the fakes is divided by SCALE, so a scenario that takes four minutes for
a player takes seconds here; the times reported are the player's (real seconds times SCALE). curl's --speed-time is
whole seconds, so a stalled request is given up after 1 real second here (SCALE "seconds" rather than 30).

Run it as a script to print each scenario's outcome and time, for this engine or another (--engine path/to/engine, e.g.
the previous release's, which has no race, status endpoint or result check: what it lacks is left out):
    python3 tests/sendback_sim.py [--engine DIR] [--scale 20] [--only NAME ...]
tests/test_sendback_sim.py runs every scenario and checks each ends with exactly one correct result, or a clear error,
within its time bound."""
import argparse
import http.server
import importlib
import inspect
import io
import json
import os
import struct
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

os.environ['no_proxy'] = os.environ['NO_PROXY'] = '*'      # curl must never go through a proxy here
for k in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(k, None)

PFS_MAGIC = struct.pack('<I', 20130315)
ACCOUNT = '0123456789abcdef'
TOKEN = 'c' * 64
G_IMAGE = b'\0' * 8 + PFS_MAGIC + b'G' * (0x20000 - 12)    # what GarlicSaves makes: a PFS image of two 64 KiB blocks
R_IMAGE = b'\0' * 8 + PFS_MAGIC + b'R' * (0x20000 - 12)    # what the backup makes (the same save, told apart here)


def image_check(path):
    """The app's check of a result (allocation_warning's): PFS magic at 0x08, whole 64 KiB blocks."""
    with open(path, 'rb') as f:
        head = f.read(16)
    if head[8:12] != PFS_MAGIC or os.path.getsize(path) % 0x10000:
        raise ValueError('not a save image')


def zipped(name, data):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr(name, data)
    return out.getvalue()


class Fake(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass                                    # a client that hung up (a try called off) is no news here

    def __init__(self, handler, sim):
        super().__init__(('127.0.0.1', 0), handler)
        self.sim = sim
        self.lock = threading.Lock()
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return 'http://127.0.0.1:%d' % self.server_address[1]


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def answer(self, status, body=b'', headers=None, ctype='application/json'):
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def hang(self):
        self.server.sim.closing.wait()          # never answers while the scenario runs
        self.close_connection = True

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n)


class GarlicHandler(Handler):
    """GarlicSaves' worker API: POST /api/v1/jobs, GET /api/v1/jobs/<id> and /api/v1/jobs/<id>/result."""

    def do_POST(self):
        sim, sc = self.server.sim, self.server.sim.sc
        self.body()
        with self.server.lock:
            sim.g_posts += 1
            n = sim.g_posts
        g = sc.get('garlic', {})
        if g.get('submit') == 'hang':
            return self.hang()
        if g.get('submit') == '5xx' or (isinstance(g.get('submit'), int) and n <= g['submit']):
            return self.answer(503, b'<html>overloaded</html>', ctype='text/html')
        jid = 'job%d' % n
        with self.server.lock:
            sim.jobs[jid] = time.monotonic()
        self.answer(200, json.dumps({'job_id': jid, 'status': 'queued'}).encode())

    def do_GET(self):
        sim, sc = self.server.sim, self.server.sim.sc
        g = sc.get('garlic', {})
        parts = self.path.split('?')[0].strip('/').split('/')
        if len(parts) < 4 or parts[:3] != ['api', 'v1', 'jobs'] or parts[3] not in sim.jobs:
            return self.answer(404, b'{}')
        jid = parts[3]
        if len(parts) == 5 and parts[4] == 'result':
            with self.server.lock:
                sim.g_results += 1
            if g.get('result') == 'wrong':
                return self.answer(200, zipped('image', b'PK\3\4 not an image' * 300), ctype='application/zip')
            return self.answer(200, zipped('image', G_IMAGE), ctype='application/zip')
        with self.server.lock:
            sim.g_polls += 1
        if g.get('poll') == 'hang':
            return self.hang()
        if g.get('poll') == '5xx':
            return self.answer(502, b'bad gateway', ctype='text/html')
        waited = (time.monotonic() - sim.jobs[jid]) * sim.scale
        queue, run = g.get('queue', 2), g.get('run', 5)
        if queue is None or waited < queue:
            j = {'job_id': jid, 'status': 'queued'}
            if g.get('position') is not None:
                j['queue_position'] = g['position']
        elif waited < queue + run:
            j = {'job_id': jid, 'status': 'running'}
        else:
            j = {'job_id': jid, 'status': 'done'}
        self.answer(200, json.dumps(j).encode())


class RelayHandler(Handler):
    """The backup service: POST /relay/crypt (one job at a time, as its one console runs them) and GET /relay/status."""

    def do_GET(self):
        sim, r = self.server.sim, self.server.sim.sc.get('relay', {})
        if not self.path.rstrip('/').endswith('/status'):
            return self.answer(404, b'')
        with self.server.lock:
            sim.r_status += 1
        if r.get('status') == 'none':           # a relay from before 1.51.0: no such endpoint
            return self.answer(404, b'')
        state = r.get('status') or ('busy' if r.get('crypt') == 'busy' else 'idle')     # 429 is per address: the service may be idle
        with self.server.lock:
            if sim.r_active and state == 'idle':
                state = 'queued'
        self.answer(200, json.dumps({'crypt': state}).encode())

    def do_POST(self):
        sim, r = self.server.sim, self.server.sim.sc.get('relay', {})
        body = self.body()
        with self.server.lock:
            sim.r_posts += 1
            sim.r_active += 1
            sim.r_max = max(sim.r_max, sim.r_active)
        try:
            mode = r.get('crypt', 'ok')
            if mode == 'busy':
                return self.answer(503, b'busy', {'Retry-After': '30', 'Connection': 'close'}, 'text/plain')
            if mode == '429':
                return self.answer(429, b'rate_limited', {'Retry-After': '12', 'Connection': 'close'}, 'text/plain')
            end = time.monotonic() + r.get('job', 7) / sim.scale
            while time.monotonic() < end:
                if sim.closing.wait(0.01):
                    return
            with self.server.lock:
                sim.r_done += 1
            self.answer(200, R_IMAGE, {'Connection': 'close'}, 'application/octet-stream')
        finally:
            with self.server.lock:
                sim.r_active -= 1


class Sim:
    """One scenario: the two fakes, the engine pointed at them, one encrypt, and what came of it."""

    def __init__(self, engine, sc, scale):
        self.garlic, self.relayworker = engine
        self.sc, self.scale = sc, scale
        self.closing = threading.Event()
        self.jobs = {}
        self.g_posts = self.g_polls = self.g_results = 0
        self.r_posts = self.r_status = self.r_active = self.r_max = self.r_done = 0

    def build(self, tmp):
        garlic, relayworker, K = self.garlic, self.relayworker, self.scale
        self.gs = Fake(GarlicHandler, self)
        garlic_url = 'http://127.0.0.1:9' if self.sc.get('garlic', {}).get('down') else self.gs.url    # nothing listens there
        if self.sc.get('relay', {}).get('crypt') == 'down':
            self.rs = None                       # nothing listens there
            relay_url = 'http://127.0.0.1:9/relay/crypt'
        else:
            self.rs = Fake(RelayHandler, self)
            relay_url = self.rs.url + '/relay/crypt'
        g = garlic.Garlic(garlic_url, 'k' * 32, '')
        g.CHECK_EVERY = ((30 / K, 1.5 / K), (120 / K, 3.0 / K), (None, 5.0 / K))
        g.SAVE_JOB_TIMEOUT = garlic.Garlic.SAVE_JOB_TIMEOUT / K
        g.QUEUE_BACKOFF = garlic.Garlic.QUEUE_BACKOFF / K
        if 'OUTAGE_BACKOFF' in vars(garlic.Garlic):
            g.OUTAGE_BACKOFF = garlic.Garlic.OUTAGE_BACKOFF / K
        for name in ('RUNNING_EVERY', 'POLL_TIMEOUT', 'CONNECT_TIMEOUT'):
            if name in vars(garlic.Garlic):
                setattr(g, name, getattr(garlic.Garlic, name) / K)
        if 'STALL_TIME' in vars(garlic.Garlic):
            g.STALL_TIME = 1                     # curl's --speed-time is whole seconds
            g.SEND_TIMEOUT = 20
            g.DOWN_WAITS = tuple(w / K for w in garlic.Garlic.DOWN_WAITS)
        self.stop = g.stop = threading.Event()
        crypto = relayworker.RelayCrypto(url=relay_url, token=TOKEN, version='sim', sleep=lambda s: time.sleep(s / K))
        crypto.TIMEOUT = 20
        if 'STATUS_TIMEOUT' in vars(relayworker.RelayCrypto):
            crypto.STATUS_TIMEOUT = 2
        self.notes = []
        f = garlic.FailoverGarlic(g, crypto, allowed=lambda: self.sc.get('allowed', True),
                                  notify=lambda op, phase, e: self.notes.append((phase, type(e).__name__)))
        f.EARLY_HOLD = garlic.FailoverGarlic.EARLY_HOLD / K
        for name in ('HEDGE_AFTER', 'SEND_HEDGE', 'EARLY_AFTER', 'RUN_HEDGE', 'PRIMARY_DELAY', 'STATUS_EVERY'):
            if name in vars(garlic.FailoverGarlic):
                setattr(f, name, getattr(garlic.FailoverGarlic, name) / K)
        if 'TICK' in vars(garlic.FailoverGarlic):
            f.TICK = 0.01
        self.w, self.g = f, g
        self.ws = Path(tmp) / 'ws.zip'
        with zipfile.ZipFile(self.ws, 'w') as z:
            z.writestr('sdimg_SAVEDATASARC0000/SARC0000', b'JSAV' + b'j' * 200)
        self.out_dir = Path(tmp) / 'enc'
        self.out_dir.mkdir()
        self.out = self.out_dir / 'sdimg_SAVEDATASARC0000'

    def run(self):
        """{'outcome': 'garlic' | 'backup' | the error's type, 'seconds' (the player's), 'files' (what the folder holds
        after), the fakes' counts}."""
        garlic, K = self.garlic, self.scale
        legacy = 'on_progress' not in inspect.getsource(garlic.FailoverGarlic)
        with tempfile.TemporaryDirectory() as tmp:
            self.build(tmp)
            patches = []
            if legacy:                           # the previous engine's waits are time.sleep and Health.JOB_BUSY
                real = time
                patches.append((garlic, 'time', garlic.time))
                garlic.time = SimpleNamespace(monotonic=real.monotonic, time=real.time, sleep=lambda s: real.sleep(s / K))
                patches.append((garlic.Health, 'JOB_BUSY', garlic.Health.JOB_BUSY))
                garlic.Health.JOB_BUSY = garlic.Health.JOB_BUSY / K
            cancel_at = self.sc.get('cancel')
            if cancel_at is not None:
                threading.Timer(cancel_at / K, self.stop.set).start()
            kw = {} if legacy else {'check': image_check}
            def one():
                t0 = time.monotonic()
                try:
                    self.w.encrypt(str(self.ws), ACCOUNT, str(self.out), **kw)
                    data = self.out.read_bytes()
                    outcome = 'garlic' if data == G_IMAGE else 'backup' if data == R_IMAGE else 'WRONG'
                    if outcome != 'WRONG':
                        image_check(str(self.out))
                except BaseException as e:
                    outcome = type(e).__name__
                return outcome, (time.monotonic() - t0) * K
            outcome, seconds = one()
            again = None
            if self.sc.get('again'):             # the next save of the same session, 'again' seconds later (1.53.0)
                time.sleep(self.sc['again'] / K)
                self.out.unlink(missing_ok=True)
                again = one()
            time.sleep(0.3)                      # a try that was called off has its moment to clean up after itself
            files = sorted(os.listdir(self.out_dir))
            self.closing.set()
            for obj, name, value in patches:
                setattr(obj, name, value)
            for s in (self.gs, self.rs):
                if s is not None:
                    s.shutdown()
                    s.server_close()
        return {'outcome': outcome, 'seconds': round(seconds, 1), 'files': files, 'garlic_jobs': self.g_posts,
                'again': None if again is None else {'outcome': again[0], 'seconds': round(again[1], 1)},
                'garlic_results': self.g_results, 'relay_posts': self.r_posts, 'relay_max_at_once': self.r_max,
                'relay_status': self.r_status, 'notes': self.notes}


# name: (what it is, the scenario, what must come of it (outcomes allowed), the player's time bound in seconds)
SCENARIOS = {
    'fast': ('GarlicSaves queues 2 s, runs 5 s', {'garlic': {'queue': 2, 'run': 5}}, ('garlic',), 15),
    'slow_queue': ('GarlicSaves queues 4 min', {'garlic': {'queue': 240, 'run': 5}}, ('backup',), 40),
    'long_queue_position': ('GarlicSaves says number 9 in its queue',
                            {'garlic': {'queue': 240, 'run': 5, 'position': 9}}, ('backup',), 25),
    'stuck': ('GarlicSaves never starts the job', {'garlic': {'queue': None}}, ('backup',), 40),
    '5xx': ('GarlicSaves answers 503 to everything', {'garlic': {'submit': '5xx'}}, ('backup',), 25),
    '5xx_once': ('GarlicSaves answers 503 once, then works', {'garlic': {'submit': 1, 'queue': 2, 'run': 5}},
                 ('garlic', 'backup'), 25),
    'timeout': ('GarlicSaves takes the job, then its status checks hang', {'garlic': {'poll': 'hang'}}, ('backup',), 60),
    'wrong_result': ('GarlicSaves sends back something that is not a save image',
                     {'garlic': {'queue': 2, 'run': 5, 'result': 'wrong'}}, ('backup',), 30),
    'relay_busy': ('GarlicSaves queues 4 min, the backup is busy',
                   {'garlic': {'queue': 240, 'run': 5}, 'relay': {'crypt': 'busy'}}, ('garlic',), 260),
    'relay_429': ('GarlicSaves queues 2 min, the backup limits requests',
                  {'garlic': {'queue': 120, 'run': 5}, 'relay': {'crypt': '429'}}, ('garlic',), 140),
    'relay_down': ('GarlicSaves answers 503, the backup is unreachable',
                   {'garlic': {'submit': '5xx'}, 'relay': {'crypt': 'down'}},
                   ('Unavailable', 'BackupNetworkError', 'NetworkError'), 90),
    'relay_old': ('GarlicSaves queues 4 min, the backup has no status endpoint (before 1.51.0)',
                  {'garlic': {'queue': 240, 'run': 5}, 'relay': {'status': 'none'}}, ('backup',), 80),
    'opted_out': ('GarlicSaves queues 2 min, the user switched the backup off',
                  {'garlic': {'queue': 120, 'run': 5}, 'allowed': False}, ('garlic',), 140),
    'cancel': ('GarlicSaves never starts, the backup takes 60 s, Cancel at 30 s',
               {'garlic': {'queue': None}, 'relay': {'job': 60}, 'cancel': 30}, ('Cancelled',), 40),
    # 1.53.0: GarlicSaves down (it was, for about an hour, on 6 Dec 2026): the backup starts at the first sign of it, and
    # the next save of the session goes to the backup first (Garlic.OUTAGE_BACKOFF) instead of waiting for it again
    # (curl gives up on a request moving nothing after whole seconds only, so here the hang lasts 1 real second, SCALE
    # player seconds, rather than STALL_TIME)
    'submit_hang': ('GarlicSaves takes the connection and never answers', {'garlic': {'submit': 'hang'}}, ('backup',), 60),
    'garlic_down': ('Nothing answers at GarlicSaves (connection refused)', {'garlic': {'down': True}}, ('backup',), 20),
    'outage_next_save': ('GarlicSaves never answers, then the next save 3 min 20 s later',
                         {'garlic': {'submit': 'hang'}, 'again': 200}, ('backup',), 60),
    'both_at_once': ('Both finish within the same moment',
                     {'garlic': {'queue': 16, 'run': 6}, 'relay': {'job': 7}}, ('garlic', 'backup'), 40),
}


def load_engine(path):
    sys.path.insert(0, str(Path(path).resolve()))
    for m in ('garlic', 'relayworker', 'localworker'):
        sys.modules.pop(m, None)
    return importlib.import_module('garlic'), importlib.import_module('relayworker')


def run(engine, name, scale=20):
    return Sim(engine, SCENARIOS[name][1], scale).run()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--engine', default=str(Path(__file__).resolve().parents[1] / 'engine'))
    ap.add_argument('--scale', type=float, default=20)
    ap.add_argument('--only', nargs='*')
    a = ap.parse_args()
    engine = load_engine(a.engine)
    for name in a.only or SCENARIOS:
        what, _, allowed, bound = SCENARIOS[name]
        r = run(engine, name, a.scale)
        ok = r['outcome'] in allowed and r['seconds'] <= bound
        print('%-20s %-7s %-20s %7.1f s  garlic jobs %d, results %d; backup requests %d (at once %d), status %d  %s%s'
              % (name, 'ok' if ok else 'MISSED', r['outcome'], r['seconds'], r['garlic_jobs'], r['garlic_results'],
                 r['relay_posts'], r['relay_max_at_once'], r['relay_status'], r['files'],
                 '  next save: %s %.1f s' % (r['again']['outcome'], r['again']['seconds']) if r.get('again') else ''), flush=True)


if __name__ == '__main__':
    main()
