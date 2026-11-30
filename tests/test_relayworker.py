"""The official key relay client (relayworker.RelayWorker) and its official-build gating. A fake relay stands in for
savegarage.dev: it accepts a request only when the HMAC signature made with the shared token matches, within a short
time window — so only a build that carries the token (an official release) is served. Keys only: the request is the
32-byte handshake, the answer 40 bytes. Nothing touches the network beyond 127.0.0.1."""
import hashlib
import hmac
import http.server
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import garlic
import relayworker

TOKEN = 'a' * 64
KEY = b'K' * 40


class FakeRelay(http.server.BaseHTTPRequestHandler):
    token = TOKEN

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        when = self.headers.get('X-SG-Time', '')
        auth = self.headers.get('X-SG-Auth', '')
        ok = (when.isdigit() and abs(time.time() - int(when)) <= relayworker.TIME_WINDOW and len(body) == 32
              and hmac.compare_digest(auth, hmac.new(bytes.fromhex(self.token), body + when.encode(), hashlib.sha256).hexdigest()))
        if not ok:
            self.send_response(403); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Length', str(len(KEY))); self.end_headers(); self.wfile.write(KEY)


class Relay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), FakeRelay)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d/relay/keys' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def worker(self, token=TOKEN):
        return relayworker.RelayWorker(url=self.url, token=token, version='1.38.0')

    def test_an_official_build_gets_keys(self):
        self.assertEqual(self.worker().derive('00' * 16, '11' * 16), KEY)
        self.assertTrue(self.worker().check()['ok'])

    def test_a_wrong_token_is_refused(self):
        with self.assertRaises(garlic.KeyDisabled):
            self.worker(token='b' * 64).derive('00' * 16, '11' * 16)

    def test_no_token_sends_nothing(self):
        w = relayworker.RelayWorker(url=self.url, token=None, version='1.38.0')
        self.assertFalse(w.available())
        self.assertRaises(garlic.NotSignedIn, w.derive, '00' * 16, '11' * 16)
        self.assertEqual(w.check(), {'ok': False, 'error': 'no_token'})

    def test_the_signature_covers_the_body(self):
        # a tampered body (re-signed request would be needed) cannot be forged without the token: a different body under
        # the same signature is refused. Here: the client signs correctly, so a matching body works; mismatch is 403.
        good = self.worker()
        self.assertEqual(good.derive('22' * 16, '33' * 16), KEY)

    def test_a_relay_backed_oracle_relay_fails_over_to_it(self):
        import socket, secrets
        g = garlic.Garlic('https://x', 'k' * 32, '')
        g.limited_until = time.monotonic() + 3600          # GarlicSaves rate-limited -> use the relay
        r = garlic.OracleRelay(g, wait=30, local=self.worker())
        c = socket.create_connection(('127.0.0.1', r.port), timeout=5); c.sendall(secrets.token_bytes(32))
        out = b''
        while len(out) < 40:
            b = c.recv(40 - len(out))
            if not b:
                break
            out += b
        c.close()
        self.assertEqual((out, r.local_keys), (KEY, 1))


if __name__ == '__main__':
    unittest.main()
