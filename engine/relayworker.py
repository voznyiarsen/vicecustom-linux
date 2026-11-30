# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Save Garage's official key relay: a stand-in for GarlicSaves' transfer-key service when it is overloaded, hosted at
savegarage.dev and backed by a worker console the maintainer runs. Keys only: a request carries the two 16-byte
handshake values the Data Transfer session made and nothing else, and the answer is the 40-byte key material. No save,
account ID or sign-in ever goes to it, so it is a drop-in for Garlic.derive alone, used by OracleRelay as a failover.

It is for official Save Garage releases: each request is signed with a per-release token that only official builds
carry (ship.sh writes it into the release from the maintainer's own file; it is never in the source tree, so a build
from source or a fork has no token and the relay refuses it). The token keeps the maintainer's console from being used
by anything but official Save Garage. HMAC-SHA256 over the request bytes and a timestamp; the server checks the token
and a short time window. Uses curl, as garlic.py does, because Cloudflare blocks Python's own HTTP fingerprint.
"""
import hashlib
import hmac
import os
import subprocess
import time
from pathlib import Path

import garlic

# The official relay endpoint and the per-release token. The URL may be overridden for testing; the token is read from
# a file ship.sh places in the release (RELAY_TOKEN_ENV for tests), never committed. With no token the relay is off.
RELAY_URL = os.environ.get('SAVEGARAGE_RELAY_URL') or 'https://savegarage.dev/relay/keys'
RELAY_TOKEN_ENV = 'SAVEGARAGE_RELAY_TOKEN'
TOKEN_RE = __import__('re').compile(r'[0-9a-f]{64}\Z')          # a token is 32 bytes as 64 hex chars
TIME_WINDOW = 90                                               # seconds a signed request stays valid, server-side
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def load_token(path=None):
    """The per-release relay token (64 hex chars), from RELAY_TOKEN_ENV or the file ship.sh writes into the release
    (app/relay.token next to the engine), or None. Nothing in the file is run; it is read as text."""
    env = os.environ.get(RELAY_TOKEN_ENV)
    if env and TOKEN_RE.match(env.strip()):
        return env.strip()
    for p in ([Path(path)] if path else [Path(__file__).resolve().parent.parent / 'relay.token']):
        try:
            t = p.read_text('ascii').strip()
            if TOKEN_RE.match(t):
                return t
        except (OSError, ValueError):
            pass
    return None


def sign(token, body, when):
    """The hex HMAC-SHA256 an official request carries, over the request bytes and its timestamp."""
    return hmac.new(bytes.fromhex(token), body + str(when).encode(), hashlib.sha256).hexdigest()


class RelayWorker:
    """Derives transfer keys through the official relay. Its interface is the subset of Garlic that OracleRelay uses for
    failover: derive(client_hex, server_hex, ...) -> 40 bytes, plus check(). Needs a token (official build), else every
    call raises garlic.NotSignedIn and nothing is sent."""
    SERVICE = 'the Save Garage relay'
    CONNECT_TIMEOUT = 8
    KEY_TIMEOUT = 20

    def __init__(self, url=None, token=None, version=''):
        self.url = (url or RELAY_URL).rstrip('/')
        self.token = token if token is not None else load_token()
        self.version = version
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
                     if os.name == 'nt' else __import__('shutil').which('curl') or 'curl')

    def available(self):
        return bool(self.token)

    def _post(self, body, timeout):
        """POST the raw request bytes with the official signature; return the response bytes. Raises garlic.NetworkError
        when curl can't reach it, garlic.GarlicError on a non-200 (the body is never echoed)."""
        if not self.token:
            raise garlic.NotSignedIn()
        when = int(time.time())
        # the request bytes go to curl on stdin (--data-binary @-), never on the command line
        cmd = [self.curl, '-q', '-sS', '-m', str(timeout), '--connect-timeout', str(self.CONNECT_TIMEOUT),
               '-X', 'POST', '-H', 'Content-Type: application/octet-stream',
               '-H', 'X-SG-Time: %d' % when, '-H', 'X-SG-Auth: ' + sign(self.token, body, when),
               '-H', 'X-SG-Ver: ' + (self.version or '')[:16], '--data-binary', '@-',
               '-o', '-', '-w', r'\n%{http_code}', self.url]
        try:
            r = subprocess.run(cmd, input=body, capture_output=True, timeout=timeout + 10, creationflags=NOWIN)
        except (subprocess.SubprocessError, OSError) as e:
            raise garlic.NetworkError('relay: ' + type(e).__name__)
        if r.returncode != 0:
            raise garlic.NetworkError('relay: curl %d' % r.returncode)
        out, _, code = r.stdout.rpartition(b'\n')
        status = int(code) if code.strip().isdigit() else 0
        if status == 429:
            raise garlic.RateLimited(429, None)
        if status == 401 or status == 403:
            raise garlic.KeyDisabled(status)             # the relay refused this build's token
        if 500 <= status <= 599:
            raise garlic.Unavailable(status)
        if status != 200:
            raise garlic.GarlicError('relay: HTTP %d' % status)
        return out

    def derive(self, client_hex, server_hex, timeout=None, on_request=None, on_status=None, wanted=None):
        """The 40-byte key material for one connection, from the relay. Matches Garlic.derive's signature; the extra
        arguments beyond the two handshake values are accepted and ignored (there is no job to poll)."""
        body = bytes.fromhex(client_hex) + bytes.fromhex(server_hex)
        if len(body) != 32:
            raise garlic.GarlicError('relay: a request is 32 bytes')
        if on_request:
            on_request()
        key = self._post(body, self.KEY_TIMEOUT if timeout is None else max(5, int(timeout)))
        if len(key) != 40:
            raise garlic.GarlicError('relay: the key is the wrong length')
        return key

    def check(self):
        """Whether the relay answers for this build. A HEAD-like probe: derive with throwaway values. {'ok', 'error'}."""
        try:
            self.derive('00' * 16, '11' * 16, timeout=self.CONNECT_TIMEOUT)
            return {'ok': True, 'error': None}
        except garlic.NotSignedIn:
            return {'ok': False, 'error': 'no_token'}
        except Exception as e:
            return {'ok': False, 'error': type(e).__name__}
