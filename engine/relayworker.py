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
import uuid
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


# ---------------------------------------------------------------- Save Garage's backup service for the save crypto
# When GarlicSaves can't decrypt, encrypt or re-sign a save (busy, down or unreachable), or the job has waited three
# minutes in its queue, an official build can have the same job done by savegarage.dev's relay instead (POST
# /relay/crypt), which runs it on the maintainer's worker console.
# Unlike the key relay above, this one carries the save: the encrypted image (decrypt, re-sign) or the edited save's
# folder (encrypt), and for encrypt and re-sign the PSN account ID the save is signed for, as GarlicSaves gets them.
# The relay keeps them in memory for the length of the request only. The user can switch it off (config.json
# "backupService": false); engine/app.py only uses it with a GarlicSaves sign-in, through garlic.FailoverGarlic, never on
# its own.
CRYPT_URL = os.environ.get('SAVEGARAGE_RELAY_CRYPT_URL') or 'https://savegarage.dev/relay/crypt'
NAME_RE = __import__('re').compile(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,63}\Z')    # an image's name, as the relay takes it
ACCOUNT_RE = __import__('re').compile(r'[0-9A-Fa-f]{16}\Z')
CODE_RE = __import__('re').compile(rb'[a-z_]{1,32}\Z')                     # the relay's one-word reason, if it gave one


def crypt_message(op, name, account, when, digest):
    """What a crypt request's signature covers (the relay's crypt_message): the operation, the image's name, the account,
    the time and the SHA-256 of the body."""
    return ('sg-crypt-v1\n%s\n%s\n%s\n%s\n%s' % (op, name, account, when, digest)).encode('ascii')


class BackupError(garlic.GarlicError):
    """Save Garage's backup service turned the request down or couldn't finish it. Its text is fixed words, the HTTP
    status and the relay's one-word reason only."""


class BackupJobFailed(BackupError, garlic.JobFailed):
    """The worker ran the job and it failed: about this one file, as garlic.JobFailed is."""


class BackupUnavailable(BackupError, garlic.Unavailable):
    """The backup service is busy (its queue is full, or this computer has asked too often) or its worker is down."""

    def __init__(self, status, why='unavailable'):
        garlic.GarlicError.__init__(self, "Save Garage's backup service is %s (HTTP %d)" % (why, status))
        self.status = status


class BackupNetworkError(BackupError, garlic.NetworkError):
    """No answer from the backup service at all. Its text starts with 'network: '."""


class RelayCrypto:
    """decrypt, encrypt and resign through savegarage.dev's backup service, with the signatures and answers of
    localworker.LocalWorker and garlic.Garlic, so garlic.FailoverGarlic can use it as its fallback. Needs the official
    build's relay token; without it every call raises garlic.NotSignedIn and nothing is sent. Uses curl, as garlic.py
    does; the headers (the account ID among them) go to curl on its standard input, never on its command line."""
    SERVICE = "Save Garage's backup service"
    CONNECT_TIMEOUT = 10
    TIMEOUT = 300                   # seconds for one whole request: sending the save, the job and the answer
    BUSY_TRIES = 4                  # tries in all while the service says it is busy (with a Retry-After it can wait for)
    BUSY_WAIT = 60                  # the longest Retry-After it waits for

    def __init__(self, url=None, token=None, version='', sleep=time.sleep):
        self.url = (url or CRYPT_URL).rstrip('/')
        self.token = token if token is not None else load_token()
        self.version = version
        self.sleep = sleep
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
                     if os.name == 'nt' else __import__('shutil').which('curl') or 'curl')

    def available(self):
        return bool(self.token)

    def reachable(self):
        """Whether it can be used (an official build). Nothing is sent to find out."""
        return self.available()

    # ---- the three jobs
    # busy_tries: tries in all while the service says it is busy, BUSY_TRIES unless given. garlic.FailoverGarlic gives 1
    # when it tries the service early, while GarlicSaves still has the job queued: a busy answer then ends the try at once.
    def decrypt(self, image_path, out_dir, on_status=None, *, busy_tries=None):
        """Encrypted image -> extracted into out_dir; returns the top-level folder (as Garlic.decrypt)."""
        import localworker
        name = self._name(image_path)
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.join(out_dir, '.%s.backup-%s' % (name, uuid.uuid4().hex))
        result, staged = base + '.zip', base + '.d'
        try:
            self._call('decrypt', image_path, 'application/octet-stream', name, '', result, on_status, busy_tries)
            try:
                return localworker._extract(result, out_dir, staged)
            except localworker.LocalWorkerError as e:
                raise BackupError(str(e).replace('local worker', 'backup service')) from None
        finally:
            localworker._remove(result, staged)

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, *, busy_tries=None):
        """The workspace ZIP of a decrypted save's folder -> the encrypted image for account_id_hex, at out_path."""
        return self._image('encrypt', workspace_zip, 'application/zip', '', account_id_hex, out_path, on_status, busy_tries)

    def resign(self, image_path, account_id_hex, out_path, on_status=None, *, busy_tries=None):
        """An encrypted image -> the same save signed for another PSN account, at out_path."""
        return self._image('resign', image_path, 'application/octet-stream', self._name(image_path), account_id_hex,
                           out_path, on_status, busy_tries)

    @staticmethod
    def _name(path):
        name = os.path.basename(path)
        if not NAME_RE.match(name):
            raise BackupError("backup service: the save's file name isn't one it takes")
        return name

    def _image(self, op, src, ctype, name, account, out_path, on_status, busy_tries=None):
        if not isinstance(account, str) or not ACCOUNT_RE.match(account):
            raise BackupError('backup service: the account ID must be 16 hex digits')
        folder = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(folder, exist_ok=True)
        base = os.path.join(folder, '.%s.backup-%s' % (os.path.basename(out_path), uuid.uuid4().hex))
        result = base + '.bin'
        try:
            self._call(op, src, ctype, name, account, result, on_status, busy_tries)
            with open(result, 'rb') as f:
                head = f.read(2)
            if os.path.getsize(result) < 0x1000 or head == b'PK':
                raise BackupError('backup service: the %s result is not a save image' % op)
            os.replace(result, out_path)
            return out_path
        finally:
            try:
                os.remove(result)
            except OSError:
                pass

    # ---- the request
    def _call(self, op, src, ctype, name, account, dest, on_status, busy_tries=None):
        """POST the file src to the relay, signed, and leave a 200's body at dest. Waits and tries again while the relay
        says it is busy (up to busy_tries or BUSY_TRIES tries, BUSY_WAIT seconds a wait); raises the Backup* errors
        otherwise."""
        tries = max(1, busy_tries or self.BUSY_TRIES)
        if not self.token:
            raise garlic.NotSignedIn()
        h = hashlib.sha256()
        with open(src, 'rb') as f:
            for part in iter(lambda: f.read(1024 * 1024), b''):
                h.update(part)
        digest = h.hexdigest()
        for attempt in range(1, tries + 1):
            if on_status:
                on_status("sent to Save Garage's backup service")
            status, headers, body = self._post(op, src, ctype, name, account, digest, dest)
            if status == 200:
                if on_status:
                    on_status("done by Save Garage's backup service")
                return
            try:
                os.remove(dest)
            except OSError:
                pass
            code = body.strip() if CODE_RE.match(body.strip()) else b''
            wait = retry_after(headers.get('retry-after'))
            if status in (429, 503) and code in (b'busy', b'rate_limited') and wait is not None \
                    and wait <= self.BUSY_WAIT and attempt < tries:
                if on_status:
                    on_status("Save Garage's backup service is busy, trying again in %d s" % wait)
                self.sleep(wait)
                continue
            raise self._error(status, code.decode('ascii'))

    @staticmethod
    def _error(status, code):
        if status == 429:
            return BackupUnavailable(status, 'busy (too many requests from this computer)')
        if status == 503:
            return BackupUnavailable(status, 'busy' if code == 'busy' else 'switched off' if code == 'off' else 'unavailable')
        if status in (502, 504):
            return BackupUnavailable(status, "unavailable (its worker didn't finish the job)")
        if status == 422:
            return BackupJobFailed('backup service: the job failed (%s)' % (code or 'HTTP 422'))
        if status in (401, 403):
            return BackupError('backup service: refused this build (HTTP %d)' % status)
        return BackupError('backup service: refused the request (HTTP %d%s)' % (status, ', ' + code if code else ''))

    def _post(self, op, src, ctype, name, account, digest, dest):
        """One signed POST. Returns (status, headers with lower-case names, body of a non-200, at most 64 bytes)."""
        when = int(time.time())
        auth = hmac.new(bytes.fromhex(self.token), crypt_message(op, name, account, when, digest), hashlib.sha256).hexdigest()
        conf = ['header = "Content-Type: %s"' % ctype, 'header = "Expect:"', 'header = "X-SG-Op: %s"' % op,
                'header = "X-SG-Time: %d"' % when, 'header = "X-SG-Auth: %s"' % auth,
                'header = "X-SG-Ver: %s"' % ''.join(c for c in (self.version or '')[:16] if c.isalnum() or c in '.-')]
        if name:
            conf.append('header = "X-SG-Name: %s"' % name)
        if account:
            conf.append('header = "X-SG-Account: %s"' % account)
        cmd = [self.curl, '-q', '-sS', '-m', str(self.TIMEOUT), '--connect-timeout', str(self.CONNECT_TIMEOUT),
               '-X', 'POST', '--data-binary', '@' + str(src), '-D', '-', '-o', str(dest), '-w', r'\n%{http_code}',
               '-K', '-', self.url]
        try:
            r = subprocess.run(cmd, input=''.join(c + '\n' for c in conf).encode('ascii'), capture_output=True,
                               timeout=self.TIMEOUT + 15, creationflags=NOWIN)
        except (subprocess.SubprocessError, OSError) as e:
            raise BackupNetworkError('network: backup service: ' + type(e).__name__) from None
        if r.returncode != 0:
            raise BackupNetworkError('network: backup service: curl %d' % r.returncode)
        out, _, code = r.stdout.rpartition(b'\n')
        headers, m = {}, garlic.Garlic.HEAD.match(out)
        while m:                                # the last response's headers count (a 100 Continue can come first)
            headers = {}
            for line in m.group(0).splitlines()[1:]:
                k, colon, v = line.partition(b':')
                if colon:
                    headers[k.strip().lower().decode('latin-1')] = v.strip().decode('latin-1')
            out = out[m.end():]; m = garlic.Garlic.HEAD.match(out)
        status = int(code) if code.strip().isdigit() else 0
        body = b''
        if status != 200:
            try:
                with open(dest, 'rb') as f:
                    body = f.read(64)
            except OSError:
                pass
        return status, headers, body


def retry_after(value):
    return garlic.retry_after(value)
