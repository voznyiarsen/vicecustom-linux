# Save Garage - Copyright (C) 2026 CoreyLyu76 (gta6-save-editor) and NotHGM - GNU GPL v3; NotHGM's parts also carry
# the additional terms in NOTICE. See LICENSE.
"""GarlicSaves client: decrypt, encrypt and transfer-key derivation, and the sign-in that gets this installation its
worker key. Uses curl because Cloudflare blocks Python's own HTTP fingerprint."""
import json, math, select, subprocess, time, urllib.request, urllib.parse, shutil, os, re, socket, threading, unicodedata, zipfile
from pathlib import Path

DEFAULT_SERVER = 'https://garlicsaves.com'
# No worker key is built in. GarlicSaves authorises each installation with the user's own account (Garlic.sign_in);
# engine/app.py keeps the key it gives in config.json in the data folder. For development and tests only, a key can
# come from this environment variable instead.
DEV_KEY_ENV = 'SAVEGARAGE_DEV_WORKER_KEY'
NOWIN = 0x08000000 if os.name == 'nt' else 0
# GarlicSaves takes at most so many jobs a minute from each worker key. A rate limit that comes without a Retry-After is
# taken to last this many seconds.
RATE_WINDOW = 60

# The sign-in: GarlicSaves' device authorisation, adapted from GarlicTransfer 0.4.0 (electron/device_auth.cjs, GPL-3.0).
DEVICE_NAME = 'Save Garage'     # what GarlicSaves calls this installation: the app's name, nothing about the computer
SIGNIN_LIMIT = 600              # seconds a sign-in waits for the user at most (less when its code expires sooner)
SIGNIN_EVERY = 3                # the fewest seconds between two checks, whatever interval GarlicSaves asks for
SIGNIN_SLOWER = 5               # seconds added to the interval each time GarlicSaves asks to slow down (HTTP 429)
SIGNIN_MISSES = 3               # checks in a row that may get no answer, or a 5xx, before the sign-in gives up
# What the sign-in accepts from GarlicSaves. A worker key or device code is printable ASCII without spaces, quotes or
# backslashes (it goes in a header, and to curl on its standard input); the code the user types is letters, digits,
# hyphens and spaces; an installation ID letters, digits and ._:-
TOKEN_RE = re.compile(r'[!#-\[\]-~]{16,512}')
DEVICE_CODE_RE = re.compile(r'[!#-\[\]-~]{1,512}')
USER_CODE_RE = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9 -]{0,30}[A-Za-z0-9])?')
INSTALL_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}')
# the words a device answer's "error" (or "status") may hold, lower-case: RFC 8628's and the obvious variants
PENDING = {'authorization_pending', 'pending'}
SLOW_DOWN = {'slow_down'}
EXPIRED = {'expired_token', 'expired', 'token_expired', 'code_expired', 'expired_code'}
DENIED = {'access_denied', 'denied', 'authorization_denied', 'rejected', 'declined'}


def valid_key(v):
    """Whether v can be a worker key."""
    return isinstance(v, str) and TOKEN_RE.fullmatch(v) is not None


def clean_username(v):
    """A GarlicSaves username to show on the page: text without control or formatting characters, at most 64
    characters; '' for anything that isn't text."""
    if not isinstance(v, str):
        return ''
    return ''.join(c for c in v if c == ' ' or unicodedata.category(c)[0] not in 'CZ').strip()[:64]


def web_link(v):
    """Whether v is an http or https address with a host: plain ASCII, no spaces, no user name in front of the host."""
    if not isinstance(v, str) or not 0 < len(v) <= 2048 or any(not 0x21 <= ord(c) <= 0x7e for c in v) or '\\' in v:
        return False
    try:
        u = urllib.parse.urlsplit(v)
        host = u.hostname
    except ValueError:
        return False
    return u.scheme.lower() in ('http', 'https') and bool(host) and '@' not in u.netloc


class GarlicError(Exception):
    pass


class NotSignedIn(GarlicError):
    """No worker key: Save Garage isn't signed in to GarlicSaves (and no development key is set)."""

    def __init__(self):
        super().__init__('not signed in to GarlicSaves')


class SignInError(GarlicError):
    """Why a sign-in stopped. code: unreachable (no answer from GarlicSaves), rate_limited (HTTP 429 to the first
    request), unavailable (a 5xx), expired (the code ran out first, or GarlicSaves said so), refused (GarlicSaves turned
    the sign-in down), bad_link (a sign-in link that isn't an http or https address), bad_answer (an answer Save Garage
    doesn't understand) or cancelled. status: the HTTP status of the answer it stopped at, if any. Its text is these two
    only, never GarlicSaves' words, which could quote a key."""

    def __init__(self, code, status=None):
        self.code, self.status = code, status
        super().__init__('GarlicSaves sign-in: %s%s' % (code, ' (HTTP %d)' % status if status is not None else ''))


class GarlicRefused(GarlicError):
    """GarlicSaves answered and turned the request down; `reason` says why. Its text holds the HTTP status and the wait
    only, never the server's own words, which can quote what was sent."""
    reason = what = None

    def __init__(self, status, retry_after=None):
        self.status, self.retry_after = status, retry_after
        wait = ', retry after %d s' % retry_after if retry_after is not None else ''
        super().__init__('GarlicSaves %s (HTTP %d%s)' % (self.what, status, wait))


class RateLimited(GarlicRefused):
    """HTTP 429: the worker key sent more jobs in the last minute than GarlicSaves takes from one key. retry_after is the
    wait it asked for, in seconds, or None when it gave none."""
    reason, what = 'rate_limited', 'is limiting requests'


class KeyDisabled(GarlicRefused):
    """HTTP 401, or a 403 from GarlicSaves' API: the worker key isn't accepted (the sign-in was turned off or has
    expired) or this kind of job is turned off for it."""
    reason, what = 'key_disabled', 'turned the request down for this worker key'


class BadRequest(GarlicRefused):
    """HTTP 400: GarlicSaves found a value in the request invalid."""
    reason, what = 'bad_request', 'called the request invalid'


class Unavailable(GarlicError):
    """HTTP 5xx: GarlicSaves, or Cloudflare in front of it, couldn't take the request (down or overloaded). Not a
    refusal: nothing is wrong with the request or the key. Its text is the HTTP status only, never the server's words."""

    def __init__(self, status):
        self.status = status
        super().__init__('GarlicSaves is unavailable (HTTP %d)' % status)


class JobFailed(GarlicError):
    """The job ran and its worker ended it as failed (GarlicSaves' status 'failed', e.g. 'No saves could be decrypted' for
    one Autosave of a download whose five manual saves decrypted fine). Nothing is wrong with the request, the key or
    the connection, so it is about this one file: a download leaves that slot out and goes on (app.load_slot). Its text
    is the worker's own error message."""


class JobTimedOut(GarlicError):
    """GarlicSaves accepted a save job but did not finish within the polling budget."""


class QueueBusy(GarlicError):
    """A save job waited long enough in GarlicSaves' queue to try a backup. Never raised: FailoverGarlic's notify gets it
    as the reason the fallback stepped in early."""


class Cancelled(Exception):
    """The user cancelled the job (Garlic.stop was set) while a save job was being waited for. Not a GarlicError, so
    nothing that handles GarlicSaves' own errors turns it into one; engine/app.py ends the job as cancelled."""


class NetworkError(GarlicError):
    """No answer from GarlicSaves at all: curl failed (no connection, a timeout with nothing received, a DNS or proxy
    failure). Its text starts with 'network: ' and never holds the worker key."""


DOWN_TRIES = 4      # tries in a row of a job's request (_submit), status check (_wait) or result download (_result) that may
                    # get a 5xx, or no answer at all, before Unavailable or NetworkError ends it


def retry_after(value):
    """The seconds a Retry-After header asks for (its number-of-seconds form), or None."""
    v = (value or '').strip()
    return int(v) if re.fullmatch(r'[0-9]{1,7}', v) else None


def _json_object(body):
    try:
        return isinstance(json.loads(body), dict)
    except ValueError:
        return False


def _word(ans):
    """A device answer's "error", else its "status", lower-case ('' when it has neither), to compare with the words
    above. Only compared, never shown."""
    for k in ('error', 'status'):
        v = ans.get(k) if isinstance(ans, dict) else None
        if isinstance(v, str) and v.strip():
            return v.strip().lower()[:64]
    return ''


def _seconds(ans, key, low, high, default):
    """A number of seconds from a device answer: `default` when it is missing or null, None when it isn't a number from
    low to high."""
    v = ans.get(key)
    if v is None:
        return float(default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not low <= v <= high:
        return None
    return float(v)


def _credentials(ans, status):
    """What an authorised sign-in gives: the worker key, the installation ID and the username, checked."""
    key, inst = ans.get('worker_key'), ans.get('installation_id')
    if isinstance(inst, int) and not isinstance(inst, bool) and inst >= 0:
        inst = str(inst)
    if not valid_key(key) or not isinstance(inst, str) or not INSTALL_RE.fullmatch(inst):
        raise SignInError('bad_answer', status)
    return {'worker_key': key, 'installation_id': inst, 'username': clean_username(ans.get('username'))}


class Derivation:
    """One transfer-key derivation as the transfer code sees it: when it started, how many requests went to GarlicSaves
    and what became of each, and whether it answered and after how long, or gave up and why. Timings, counts and reasons
    only, never a key, a client or server value, the worker key or an account ID, so its summary can go in a job's details."""

    def __init__(self):
        self._lock = threading.Lock()
        self.started = time.monotonic()
        self.requests = 0
        self.statuses = {}                      # request number -> the last thing seen of it (Garlic.derive's on_status)
        self.retry_after = None                 # the wait GarlicSaves asked for when it rate limited a request, in seconds
        self.held_for = None                    # seconds the relay was to hold it without asking (OracleRelay's pause)
        self.by_local = False                   # the local worker served this derivation (key failover)
        self.limited_at = None                  # when it did, a time.monotonic() value
        self.answered = None                    # True: answered, False: gave up, None: still waiting
        self.seconds = None                     # from the start until it answered or gave up
        self.reported = False                   # a job has already said it got no answer, so its end isn't logged again

    def sent(self):
        with self._lock:
            self.requests += 1

    def saw(self, n, status, retry_after=None):
        """What became of request n: Garlic.derive's on_status."""
        with self._lock:
            self.statuses[n] = status
            if status == 'rate_limited':
                self.retry_after, self.limited_at = retry_after, time.monotonic()
            elif status == 'held':
                self.held_for = retry_after
            elif status == 'local':
                self.by_local = True

    # why a derivation gave no keys, from what its requests got, the first that applies: a refusal, a worker that took
    # the request and didn't finish it, a worker that failed it, requests nobody took, requests that got no answer, and
    # none sent at all, the relay holding it while GarlicSaves was too busy (OracleRelay's pause)
    WHY = (('key_disabled', 'key_disabled'), ('rate_limited', 'rate_limited'), ('bad_request', 'bad_request'),
           ('running', 'worker_slow'), ('failed', 'worker_failed'), ('queued', 'no_worker'), ('network', 'network'),
           ('held', 'held'))

    def reason(self, wait=None):
        """Why it gave the transfer code no keys: None when it answered (within `wait` seconds when that is given) or
        while nothing is known yet, 'late' when it answered after `wait`, else rate_limited, key_disabled, bad_request,
        worker_slow, worker_failed, no_worker, network or held (see WHY)."""
        with self._lock:
            return self._reason(wait)

    def _reason(self, wait=None):
        if self.answered:
            return 'late' if wait is not None and self.seconds >= wait else None
        seen = set(self.statuses.values())
        return next((why for status, why in self.WHY if status in seen), None)

    def limit_left(self, default):
        """Seconds until the rate limit GarlicSaves announced for it is over (`default` seconds from the refusal when it
        gave no Retry-After), or None when it wasn't rate limited."""
        with self._lock:
            if self.limited_at is None:
                return None
            wait = self.retry_after if self.retry_after is not None else default
            return max(0.0, self.limited_at + wait - time.monotonic())

    def end(self, answered):
        """Record how it ended. Returns False when a job has already reported it as unanswered."""
        with self._lock:
            if self.answered is None:
                self.answered, self.seconds = bool(answered), time.monotonic() - self.started
            return not self.reported

    def late(self, wait):
        """Whether it gave no keys within `wait` seconds: it gave up, is still waiting, or answered after that."""
        with self._lock:
            return self.answered is not True or self.seconds >= wait

    def report_unanswered(self):
        """For a job that stopped waiting: the summary if it is still waiting (marked as reported), else None."""
        with self._lock:
            if self.answered is not None or self.reported:
                return None
            self.reported = True
            return self._summary()

    def summary(self, wait=None):
        """One line for the details: its timing, its requests and, when it gave no keys, why. `wait` is how long the
        transfer code waits for keys, so an answer after it reads as too late."""
        with self._lock:
            return self._summary(wait)

    def _summary(self, wait=None):
        def count(k):
            return '%d request%s' % (k, '' if k == 1 else 's')
        n = count(self.requests)
        secs = self.seconds if self.seconds is not None else time.monotonic() - self.started
        if self.by_local and self.answered:
            return 'Key service: your PS5 answered in %.1f s (GarlicSaves was busy)' % secs
        why = self._reason(wait)
        if self.answered:
            return 'Key service: %s %.1f s (%s)' % ('answered too late, after' if why == 'late' else 'answered in', secs, n)
        if why == 'rate_limited':
            return 'Key service: rate limited by GarlicSaves (%s)' % (
                'retry after %d s' % self.retry_after if self.retry_after is not None else 'no retry time given')
        if why == 'key_disabled':
            return 'Key service: refused (key requests turned off for this key)'
        if why == 'bad_request':
            return 'Key service: refused (GarlicSaves called the request invalid)'
        if why == 'no_worker':
            q = sum(1 for s in self.statuses.values() if s == 'queued')
            return 'Key service: no worker free after %d s (%s queued)' % (round(secs), count(q) if q == self.requests else '%d of %s' % (q, n))
        if why == 'worker_slow':
            return 'Key service: worker took too long (running after %d s, %s)' % (round(secs), n)
        if why == 'worker_failed':
            return 'Key service: worker failed (no keys after %d s, %s)' % (round(secs), n)
        if why == 'network':
            return 'Key service: could not reach GarlicSaves (no keys after %d s, %s)' % (round(secs), n)
        if why == 'held':
            return ('Key service: not asked, GarlicSaves was too busy for the last tries (Save Garage pauses its key '
                    'requests for %d s)' % (self.held_for or 0))
        return 'Key service: no answer after %d s (%s)' % (round(secs), n)


class Derivations:
    """The latest derivations, oldest first, for a job that needs to know whether the key service let it down."""

    def __init__(self, keep=50):
        self._lock = threading.Lock(); self._items = []; self.keep = keep

    def start(self):
        d = Derivation()
        with self._lock:
            self._items.append(d)
            del self._items[:-self.keep]
        return d

    def since(self, t):
        """The derivations started at or after t, a time.monotonic() value."""
        with self._lock:
            return [d for d in self._items if d.started >= t]


class Health:
    """How GarlicSaves has been answering this installation lately, measured on Save Garage's own requests only (nothing
    is sent to find out): the newest set of transfer keys and the newest decrypt, encrypt or re-sign job. For the status
    pill, so a player can see when GarlicSaves is slow or busy, which isn't Save Garage's doing. Timings only."""
    WINDOW = 900                # seconds an observation counts for
    KEYS_SLOW = 10              # keys that took this many seconds or more: slow (the transfer code waits 30 s for them)
    JOB_SLOW, JOB_BUSY = 60, 180    # a job that waited in GarlicSaves' queue this many seconds: slow, busy
    ORDER = ('ok', 'slow', 'busy')

    def __init__(self, clock=time.monotonic):
        self._lock = threading.Lock(); self._clock = clock; self._newest = {}

    def _note(self, kind, state, seconds):
        with self._lock:
            self._newest[kind] = (self._clock(), state, float(seconds))

    def keys(self, seconds, in_time):
        """A derivation that ended after `seconds`: with keys in time for the transfer code, or not (too late, no worker
        free, no answer)."""
        self._note('keys', 'busy' if not in_time else 'slow' if seconds >= self.KEYS_SLOW else 'ok', seconds)

    def job(self, queued, left_queue=True):
        """A decrypt, encrypt or re-sign job that left GarlicSaves' queue after `queued` seconds, or (left_queue False)
        one given up after that long while still queued or while GarlicSaves didn't answer."""
        state = 'busy' if not left_queue or queued >= self.JOB_BUSY else 'slow' if queued >= self.JOB_SLOW else 'ok'
        self._note('job', state, queued)

    def state(self):
        """The worst of the newest observations within WINDOW: {'state': 'ok', 'slow' or 'busy', 'kind': 'keys' or
        'job', 'seconds': how long it took, 'ago': seconds since}, or None when there is none."""
        now = self._clock()
        with self._lock:
            seen = [(self.ORDER.index(st), k, s, now - t) for k, (t, st, s) in self._newest.items() if now - t <= self.WINDOW]
        if not seen:
            return None
        rank, kind, secs, ago = max(seen)
        return {'state': self.ORDER[rank], 'kind': kind, 'seconds': int(round(secs)), 'ago': int(ago)}


class Garlic:
    SAVE_JOB_TIMEOUT = 20 * 60      # seconds to wait for an accepted decrypt, encrypt or resign job
    QUEUE_BACKOFF = 120             # seconds to prefer the backup after observing a backed-up save queue

    def __init__(self, server=None, key=None, proxy=None):
        self.server = (server or DEFAULT_SERVER).rstrip('/')
        self.key = key or None                  # the worker key: from the sign-in (engine/app.py), None while signed out
        self.proxy = proxy if proxy is not None else self.detect_proxy()
        # on Windows the curl Windows ships: a curl.exe in the current folder, which Windows would look in first, must never run
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe') if os.name == 'nt'
                     else shutil.which('curl') or 'curl')
        self.limited_until = 0.0                # time.monotonic() until which GarlicSaves said it is limiting requests
        self.queue_busy_until = 0.0             # time.monotonic() until which the backup goes first (a job stayed queued)
        self._queue_lock = threading.Lock()     # queue_busy_until is shared by every job that uses this sign-in
        self.stop = None                        # a threading.Event that cancels a wait for a save job (engine/app.py CANCEL)
        self.refused_key = None                 # the key GarlicSaves turned down in its latest answer (KeyDisabled)
        self.health = Health()                  # how it has been answering lately, from these requests' timings

    @staticmethod
    def detect_proxy():
        p = urllib.request.getproxies()
        v = p.get('https') or p.get('http') or ''
        if v and '://' not in v:
            v = 'http://' + v
        return v

    HEAD = re.compile(rb'HTTP/[^\r\n]*\r?\n(?:[^\r\n]+\r?\n)*\r?\n')    # a response's status line and headers

    def _curl(self, args, timeout=320, key=True, data=None):
        """Run curl. Returns (HTTP status, headers, body), the headers a dict with lower-case names. curl prints each
        response's headers (-D -; a proxy's CONNECT answer or a 100 Continue comes before the real one), then the body
        unless -o sends it to a file, then the status (-w). Without -f an HTTP error comes back like any other answer.
        The worker key (sent unless key is False: the sign-in's own requests) and a request body (data) go to curl on its
        standard input (-K -), never on its command line, which other users of the computer can read; -q keeps a
        ~/.curlrc out. Without a key NotSignedIn is raised before anything is sent. A curl failure raises
        NetworkError('network: ...')."""
        conf, k = [], None
        if key:
            k = self.key
            if not valid_key(k):
                raise NotSignedIn()
            conf.append('header = "X-Worker-Key: %s"' % k)
        if data is not None:
            conf.append('data-raw = "%s"' % data.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n'))
        cmd = [self.curl, '-q', '-sS', '-m', str(timeout - 10), '-D', '-', '-w', r'\n%{http_code}', '-K', '-']
        if self.proxy:
            cmd += ['-x', self.proxy]
        cmd += args
        r = subprocess.run(cmd, input=''.join(c + '\n' for c in conf).encode('utf-8'), capture_output=True, timeout=timeout,
                           creationflags=NOWIN)
        if r.returncode != 0:
            err = r.stderr.decode('utf-8', 'replace').strip()
            raise NetworkError('network: ' + (err.replace(k, '<worker key>') if k else err)[:200])
        out, _, code = r.stdout.rpartition(b'\n')
        headers, m = {}, self.HEAD.match(out)
        while m:                                # the last response's headers count
            headers = {}
            for line in m.group(0).splitlines()[1:]:
                name, colon, value = line.partition(b':')
                if colon:
                    headers[name.strip().lower().decode('latin-1')] = value.strip().decode('latin-1')
            out = out[m.end():]; m = self.HEAD.match(out)
        return (int(code) if code.strip().isdigit() else 0), headers, out

    def _refusal(self, status, headers, body):
        """Raise the GarlicRefused an answer stands for: RateLimited (429, which also starts limited()), KeyDisabled (401,
        or a 403 from GarlicSaves' API, which answers in JSON; a Cloudflare 403 page isn't about the key; it also marks
        the key refused()) or BadRequest (400). Any other answer returns; a 2xx clears refused()."""
        if status == 429:
            wait = retry_after(headers.get('retry-after'))
            self.limited_until = time.monotonic() + (RATE_WINDOW if wait is None else wait)
            raise RateLimited(status, wait)
        if status == 401 or status == 403 and _json_object(body):
            self.refused_key = self.key
            raise KeyDisabled(status)
        if status == 400:
            raise BadRequest(status)
        if 200 <= status < 300:
            self.refused_key = None

    def limited(self):
        """Whether a rate limit GarlicSaves announced is still on."""
        return time.monotonic() < self.limited_until

    def limit_left(self):
        """Whole seconds until that rate limit is over (at least 1), or 0 when none is on."""
        left = self.limited_until - time.monotonic()
        return max(1, int(left + 0.999)) if left > 0 else 0

    def refused(self):
        """Whether GarlicSaves turned down the worker key in use (HTTP 401, or a 403 from its API) in its latest answer
        to a request that carried it: the sign-in was turned off or has expired, or that job is turned off for it."""
        return self.key is not None and self.refused_key == self.key

    def _json(self, args, **kw):
        status, headers, body = self._curl(args, **kw)
        self._refusal(status, headers, body)
        if 500 <= status <= 599:
            raise Unavailable(status)
        try:
            return json.loads(body)
        except ValueError:                      # only the status and type: a page from a proxy can quote this computer's address
            raise GarlicError('bad response: HTTP %d, %s' % (status, headers.get('content-type', 'no content type')[:40]))

    def reachable(self):
        try:
            cmd = [self.curl, '-sS', '-m', '10', '-o', os.devnull, '-w', '%{http_code}']
            if self.proxy:
                cmd += ['-x', self.proxy]
            r = subprocess.run(cmd + [self.server + '/'], capture_output=True, timeout=15, creationflags=NOWIN)
            return r.stdout.strip() == b'200'
        except Exception:
            return False

    # How often a job's status is checked: every 1.5 s at first, then less often the longer it has waited, since a long
    # wait means a long queue at GarlicSaves, where every check is one more request to answer. At most every 5 s.
    CHECK_EVERY = ((30, 1.5), (120, 3.0), (None, 5.0))     # (while it has waited less than so many seconds, check every)

    def check_every(self, waited):
        """Seconds until the next status check of a job that has waited `waited` seconds (CHECK_EVERY)."""
        return next(every for until, every in self.CHECK_EVERY if until is None or waited < until)

    def queue_busy(self):
        """Whether recent save jobs suggest asking the backup first, while this sign-in is usable."""
        with self._queue_lock:
            until = self.queue_busy_until
        return valid_key(self.key) and not self.refused() and time.monotonic() < until

    def set_queue_busy(self, busy):
        """Prefer the backup for QUEUE_BACKOFF seconds from now (a job stayed queued and the backup did it), or not."""
        with self._queue_lock:
            self.queue_busy_until = time.monotonic() + self.QUEUE_BACKOFF if busy else 0.0

    def _pause(self, seconds):
        """Sleep between status checks; raises Cancelled at once when stop is set."""
        if self.stop is None:
            time.sleep(seconds)
        elif self.stop.wait(seconds):
            raise Cancelled()

    def _wait(self, job_id, timeout=SAVE_JOB_TIMEOUT, on_status=None, on_queue_busy=None):
        """Return the completed job, or None if on_queue_busy finished the save using the backup."""
        t0 = time.monotonic()
        deadline = t0 + timeout
        last, down, queued = None, 0, True

        def given_up():                         # for the status pill: a job that never left the queue, or got no answer
            if queued:
                self.health.job(time.monotonic() - t0, left_queue=False)

        while (remaining := deadline - time.monotonic()) > 0:
            if self.stop is not None and self.stop.is_set():
                raise Cancelled()
            try:
                j = self._json([self.server + '/api/v1/jobs/' + job_id], timeout=min(60, max(11, remaining)))
            except (Unavailable, NetworkError) as e:    # the job may still be running: asked again, as _submit asks
                down += 1
                if down == DOWN_TRIES:
                    given_up()
                    raise
                if on_status and isinstance(e, NetworkError):
                    on_status('no answer from GarlicSaves, asking again')
                self._pause(min(3 * down, max(0, deadline - time.monotonic())))
                continue
            down = 0
            if j.get('status') != last and on_status:
                on_status(j.get('status'))
            last = j.get('status')
            waited = time.monotonic() - t0
            if queued and last not in (None, 'queued', 'pending'):
                queued = False                  # a worker has it: how long it waited in the queue
                self.set_queue_busy(False)
                self.health.job(waited)
            if last == 'done':
                return j
            if last == 'failed':
                raise JobFailed(j.get('error') or 'job failed')
            if queued and last in ('queued', 'pending') and waited >= Health.JOB_BUSY and on_queue_busy is not None:
                self.health.job(waited, left_queue=False)
                try_backup, on_queue_busy = on_queue_busy, None    # one attempt, then keep polling this job if needed
                # The backup runs here, in this thread, while this job is not polled: when it succeeds this job is left
                # in GarlicSaves' queue (it has no way to cancel one) and its result is never downloaded, so only one
                # result is ever used. When it fails, the polling goes on with this same job.
                if try_backup(QueueBusy('still queued after %d s' % round(waited))):
                    self.set_queue_busy(True)   # from when the backup finished, not from when it started
                    return None
            self._pause(min(self.check_every(waited), max(0, deadline - time.monotonic())))
        given_up()
        raise JobTimedOut('the save job timed out after %g s' % timeout)

    def _submit(self, fields, file_path, filename):
        if self.limited():                      # a rate limit GarlicSaves announced is still on: nothing goes out (issue #49)
            raise RateLimited(429, self.limit_left())
        args = ['-X', 'POST', self.server + '/api/v1/jobs']
        for k, v in fields.items():
            args += ['--form-string', '%s=%s' % (k, v)]
        args += ['-F', 'files=@%s;filename=%s;type=application/octet-stream' % (Path(file_path).as_posix(), filename)]
        last = None
        # Cloudflare sometimes answers 5xx: retry. Not a refusal, which would only be refused again and count against the
        # key's limit. A 5xx to the last try too ends it with Unavailable.
        for attempt in range(DOWN_TRIES):
            try:
                j = self._json(args)
                if j.get('job_id'):
                    return j['job_id']
                last = GarlicError(j.get('error') or 'no job id')
            except GarlicRefused:
                raise
            except GarlicError as e:
                last = e
            time.sleep(3 + attempt * 3)
        raise last

    def _result(self, job_id, path):
        """Download a finished job's result to path. A 5xx or no answer at all is tried again, up to DOWN_TRIES tries in
        all, as a status check is; then, or at any other HTTP error, it raises (a refusal as its GarlicRefused, a 5xx as
        Unavailable, no answer as NetworkError) and leaves no file."""
        for attempt in range(1, DOWN_TRIES + 1):
            try:
                return self._fetch_result(job_id, path)
            except (Unavailable, NetworkError):
                if attempt == DOWN_TRIES:
                    raise
                time.sleep(3 * attempt)

    def _fetch_result(self, job_id, path):
        """One try of _result."""
        try:
            status, headers, _ = self._curl([self.server + '/api/v1/jobs/%s/result' % job_id, '-o', path])
        except NetworkError:
            try:
                os.remove(path)                 # a part of the file curl had written
            except OSError:
                pass
            raise
        if 200 <= status < 300:
            self.refused_key = None
            return
        body = b''
        try:
            with open(path, 'rb') as f:
                body = f.read(4096)
            os.remove(path)
        except OSError:
            pass
        self._refusal(status, headers, body)
        if 500 <= status <= 599:
            raise Unavailable(status)
        raise GarlicError('result: HTTP %d' % status)

    def decrypt(self, image_path, out_dir, on_status=None, *, on_queue_busy=None):
        """Encrypted image -> extracted into out_dir; returns the top-level folder."""
        jid = self._submit({'operation': 'decrypt', 'include_sce_sys': 'true', 'platform': 'ps5'}, image_path, os.path.basename(image_path))
        if self._wait(jid, on_status=on_status, on_queue_busy=on_queue_busy) is None:
            return None
        z = os.path.join(out_dir, os.path.basename(image_path) + '.zip')
        os.makedirs(out_dir, exist_ok=True)
        self._result(jid, z)
        with zipfile.ZipFile(z) as zf:
            for i in zf.infolist():                         # guard against path traversal
                n = i.filename.replace('\\', '/')
                if n.startswith('/') or '..' in n.split('/') or ':' in n:
                    raise GarlicError('unsafe archive')
            zf.extractall(out_dir)
            top = zf.infolist()[0].filename.split('/')[0]
        os.remove(z)
        return os.path.join(out_dir, top)

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, *, on_queue_busy=None):
        jid = self._submit({'operation': 'encrypt', 'account_id': account_id_hex, 'platform': 'ps5'}, workspace_zip, 'workspace.zip')
        if self._wait(jid, on_status=on_status, on_queue_busy=on_queue_busy) is None:
            return None
        z = out_path + '.zip'
        self._result(jid, z)
        with zipfile.ZipFile(z) as zf:
            files = [i for i in zf.infolist() if not i.is_dir()]
            if len(files) != 1:
                raise GarlicError('unexpected encrypt result')
            data = zf.read(files[0])
        os.remove(z)
        if len(data) < 0x1000 or data[:2] == b'PK':
            raise GarlicError('encrypt result is not a save image')
        with open(out_path, 'wb') as f:
            f.write(data)
        return out_path

    def resign(self, image_path, account_id_hex, out_path, on_status=None, *, on_queue_busy=None):
        """An encrypted save image -> the same save signed for another PSN account (GarlicSaves' resign job), written to
        out_path. account_id_hex is in the order param.sfo stores it, the same as encrypt takes."""
        jid = self._submit({'operation': 'resign', 'account_id': account_id_hex, 'platform': 'ps5'}, image_path, os.path.basename(image_path))
        if self._wait(jid, on_status=on_status, on_queue_busy=on_queue_busy) is None:
            return None
        z = out_path + '.zip'
        self._result(jid, z)
        with zipfile.ZipFile(z) as zf:
            files = [i for i in zf.infolist() if not i.is_dir()]
            if len(files) != 1:
                raise GarlicError('unexpected resign result')
            data = zf.read(files[0])
        os.remove(z)
        if len(data) < 0x1000 or data[:2] == b'PK':
            raise GarlicError('resign result is not a save image')
        with open(out_path, 'wb') as f:
            f.write(data)
        return out_path

    # ---- the sign-in: GarlicSaves' device authorisation ----
    def _device(self, path, obj):
        """POST obj as JSON to one of GarlicSaves' device endpoints, without the worker key. Returns (HTTP status,
        headers, the answer when it is a JSON object, else None). No answer at all raises SignInError('unreachable')."""
        try:
            status, headers, body = self._curl(['-X', 'POST', '-H', 'Content-Type: application/json', '-H', 'Accept: application/json',
                                                self.server + path], timeout=40, key=False, data=json.dumps(obj))
        except (GarlicError, subprocess.SubprocessError, OSError):   # curl's own words can name this computer's address
            raise SignInError('unreachable') from None
        if not 100 <= status <= 599:
            raise SignInError('unreachable')
        try:
            ans = json.loads(body)
        except ValueError:
            ans = None
        return status, headers, ans if isinstance(ans, dict) else None

    def sign_in(self, on_code, stop, name=DEVICE_NAME, limit=None, clock=time.monotonic):
        """Sign this installation in to GarlicSaves, as GarlicTransfer 0.4.0 does (electron/device_auth.cjs): ask for a
        code (POST /api/v1/device/code with the installation's name), hand it to on_code(user_code, verification_uri,
        seconds left) for the user to enter on GarlicSaves, then check (POST /api/v1/device/token) every
        max(SIGNIN_EVERY, interval) seconds until they approve it: authorization_pending (HTTP 202) waits on, HTTP 429
        slows down. Gives up after `limit` seconds (SIGNIN_LIMIT) or when the code expires, whichever is sooner.
        stop: a threading.Event that cancels it. Returns {'worker_key', 'installation_id', 'username'}, every field
        checked; anything else raises SignInError. Of GarlicSaves' answers nothing but those fields is kept or shown."""
        limit = SIGNIN_LIMIT if limit is None else limit
        start = clock()
        status, headers, ans = self._device('/api/v1/device/code', {'name': str(name)[:64]})
        if not 200 <= status < 300:
            raise SignInError('rate_limited' if status == 429 else 'unavailable' if status >= 500 else 'bad_answer', status)
        a = ans or {}
        dc, uc, link = a.get('device_code'), a.get('user_code'), a.get('verification_uri')
        expires, interval = _seconds(a, 'expires_in', 1, 86400, SIGNIN_LIMIT), _seconds(a, 'interval', 0, 3600, SIGNIN_EVERY)
        if (ans is None or not isinstance(dc, str) or not DEVICE_CODE_RE.fullmatch(dc) or not isinstance(uc, str)
                or not USER_CODE_RE.fullmatch(uc) or not isinstance(link, str) or not link or expires is None or interval is None):
            raise SignInError('bad_answer', status)
        if not web_link(link):                  # never opened, never shown: javascript:, file:, a user name before the host...
            raise SignInError('bad_link', status)
        deadline = min(start + limit, clock() + expires)
        on_code(uc, link, max(0.0, deadline - clock()))
        interval, misses = max(SIGNIN_EVERY, interval), 0
        while True:
            if stop.wait(max(0.0, min(interval, deadline - clock()))):
                raise SignInError('cancelled')
            if clock() >= deadline:
                raise SignInError('expired')
            try:
                status, headers, ans = self._device('/api/v1/device/token', {'device_code': dc})
            except SignInError:                 # no answer this time
                misses += 1
                if misses >= SIGNIN_MISSES:
                    raise
                continue
            if stop.is_set():
                raise SignInError('cancelled')
            word = _word(ans)
            if status == 429 or word in SLOW_DOWN:  # wait longer from now on: 5 s more (RFC 8628), or what Retry-After asks
                interval, misses = max(interval + SIGNIN_SLOWER, retry_after(headers.get('retry-after')) or 0), 0
                continue
            if status >= 500:
                misses += 1
                if misses >= SIGNIN_MISSES:
                    raise SignInError('unavailable', status)
                continue
            misses = 0
            if word in PENDING:
                continue
            if 200 <= status < 300 and word == 'authorized':
                return _credentials(ans, status)
            if word in EXPIRED or status == 410:
                raise SignInError('expired', status)
            if word in DENIED or status == 403 and ans is not None:
                raise SignInError('refused', status)
            raise SignInError('bad_answer', status)

    # ---- transfer key derivation ----
    # GarlicSaves hands its queued jobs to worker consoles oldest first, and has no way to call a job off. So a second
    # request for the same keys can't be answered before a first one that is still queued: it only waits behind it, and
    # later a worker derives keys nobody waits for, while the queue is at its longest. A second request therefore goes out
    # only when the first has been on a worker (running) for HEDGE_AFTER seconds, a slow console, or ended without keys
    # (failed, or its request got no answer: then RETRY_AFTER seconds later), and never once HEDGE_LAST seconds have gone,
    # when its keys couldn't come in time. Before 1.37.2 a second request went out at 7 s and a third at 14 s, queued or not.
    HEDGES, HEDGE_AFTER, HEDGE_LAST, RETRY_AFTER = 2, 7, 20, 3
    POLL = 1.0                  # seconds between two status checks of one request (GarlicTransfer checks every second)
    TICK = 0.25                 # seconds between two looks at how the requests are doing
    DERIVE_LIMIT = 42           # seconds a derivation goes on at most, while its asker still waits (the pairing can)
    STATUSES = ('queued', 'running', 'done', 'failed')     # a job's statuses on GarlicSaves, in order

    def derive(self, client_hex, server_hex, timeout=None, on_request=None, on_status=None, wanted=None):
        """The transfer keys for one connection: a ppr_derive job on GarlicSaves, and at most one more when the first is
        slow on its worker or ends without keys (see HEDGES above). Gives up after `timeout` seconds in all (DERIVE_LIMIT),
        or as soon as wanted() says nobody waits for the keys any more (the transfer code stopped waiting): then no
        request goes on asking. A status check that gets no answer doesn't end its request: the job goes on at GarlicSaves,
        so it is asked about again. Once a request is refused no other goes out, and while a rate limit is known
        (limited()) none does; the refusal is raised once no other request is waited on.
        on_request() is called as each request goes out. on_status(n, status, retry_after) is told what became of
        request n (0, 1): each job status seen ('queued', 'running', 'done', 'failed'), 'network' when a request or a
        check got no usable answer, or the refusal's reason ('rate_limited' with the seconds GarlicSaves asked to wait or
        None, 'key_disabled', 'bad_request'). Without a worker key it raises NotSignedIn and sends nothing."""
        if not self.key:
            raise NotSignedIn()
        if self.limited():                      # a rate limit GarlicSaves announced is still on: nothing goes out (issue #49)
            left = self.limit_left()
            if on_status:
                on_status(0, 'rate_limited', left)
            raise RateLimited(429, left)
        start = time.monotonic()
        deadline = start + (self.DERIVE_LIMIT if timeout is None else timeout)
        result = {}; done = threading.Event(); stop = threading.Event(); lock = threading.Lock()
        reqs = []                               # per request: when it went out, its last status and since when, whether it ended

        def tell(n, status, retry_after=None):
            with lock:
                r, now = reqs[n], time.monotonic()
                if status != r['status']:
                    r['status'], r['since'] = status, now
                if status == 'running' and r['running'] is None:
                    r['running'] = now
                elif status == 'queued':        # back in the queue (a worker failed it and GarlicSaves gave it to another)
                    r['running'] = None
            if on_status:
                on_status(n, status, retry_after)

        def check(args):
            # a check doesn't outlast the derivation by much: curl's limit is the time left plus a little (at most 20 s)
            return self._json(args, timeout=min(30, max(11, deadline - time.monotonic() + 10)))

        def one(n):
            try:
                j = self._json(['-X', 'POST', self.server + '/api/v1/jobs', '-F', 'operation=ppr_derive',
                                '-F', 'client_value=' + client_hex, '-F', 'server_value=' + server_hex], timeout=40)
                jid = j['job_id']
                tell(n, j.get('status') if j.get('status') in self.STATUSES else 'queued')
                while not stop.wait(self.POLL):
                    try:
                        s = check([self.server + '/api/v1/jobs/' + jid]).get('status')
                        if s == 'done':
                            tell(n, s)
                            if stop.is_set():   # the derivation has ended meanwhile: nobody takes these keys
                                return
                            r = check([self.server + '/api/v1/jobs/%s/result' % jid])
                            out = bytes.fromhex(r['key1'] + r['key2'] + r['nonce1'] + r['nonce2'])
                            if len(out) != 40:
                                raise GarlicError('derive: keys of the wrong length')
                            with lock:
                                result.setdefault('v', out)
                            done.set()
                            return
                    except (Unavailable, NetworkError):     # no answer this time: the job goes on, ask again
                        tell(n, 'network')
                        continue
                    if s in self.STATUSES:
                        tell(n, s)
                    if s == 'failed':
                        return
            except GarlicRefused as e:
                with lock:
                    result.setdefault('refused', e)
                tell(n, e.reason, e.retry_after)
            except Exception as e:
                with lock:
                    result.setdefault('err', repr(e))
                tell(n, 'network')
            finally:
                with lock:
                    reqs[n]['over'] = time.monotonic()
                    if 'refused' in result and all(r['over'] for r in reqs):
                        done.set()              # refused, and no other request left to wait for

        def send():
            with lock:
                n = len(reqs)
                now = time.monotonic()
                reqs.append({'sent': now, 'status': None, 'since': now, 'running': None, 'over': None})
            if on_request:
                on_request()
            threading.Thread(target=one, args=(n,), daemon=True).start()

        def another(now):
            """'now' when a second request should go out now (see HEDGES above), 'later' while one still may, else None."""
            with lock:
                if (len(reqs) >= self.HEDGES or now - start > self.HEDGE_LAST or 'refused' in result or 'v' in result
                        or self.limited()):
                    return None
                last = reqs[-1]
                if last['over']:                # ended without keys (failed, or no answer to the request itself)
                    return 'now' if now - last['over'] >= self.RETRY_AFTER else 'later'
                return 'now' if last['running'] is not None and now - last['running'] >= self.HEDGE_AFTER else 'later'
        send()
        try:
            while not done.is_set():
                now = time.monotonic()
                if now >= deadline or (wanted is not None and not wanted()):
                    break
                more = another(now)
                if more == 'now':
                    send()
                else:
                    with lock:
                        over = all(r['over'] for r in reqs)
                    if over and more is None:   # every request ended without keys and none more may go out
                        break
                done.wait(min(self.TICK, max(0.01, deadline - now)))
        finally:
            stop.set()                          # the requests stop asking
        with lock:
            keys, refused, err = result.get('v'), result.get('refused'), result.get('err')
        if keys:
            return keys
        if refused:
            raise refused
        raise GarlicError('derive failed: ' + (err or 'timeout'))


def still_waiting(c):
    """Whether the other end of the relay connection c still waits for its keys: False once it has closed it (the
    transfer code stopped waiting, after 30 s) or the connection failed."""
    try:
        ready, _, _ = select.select([c], [], [], 0)
        return not ready or c.recv(1, socket.MSG_PEEK) != b''
    except (OSError, ValueError):
        return False


# Derivations that ended without keys for one of these reasons are about the sign-in, not about how busy GarlicSaves is
NOT_CAPACITY = ('rate_limited', 'key_disabled', 'bad_request')


class OracleRelay:
    """Local port: receives 32 bytes, returns 40. The transfer code in vendor/poc uses it as its local key oracle.
    Each derivation is kept in self.derivations and summed up in the log (timings, counts and reasons only). `wait` is
    how long the transfer code waits for its keys, so an answer after that is logged as too late. A derivation stops
    once the transfer code has stopped waiting for it (still_waiting), and its timing goes to the client's health.

    When GarlicSaves gave no keys in time BUSY_IN_A_ROW times in a row (no worker free, a slow worker, no answer), the
    relay asks it nothing for PAUSE seconds: the PS5 tries again by itself every half minute or so, and while
    GarlicSaves is that busy each try would only add a job to its queue that comes too late. A request that arrives
    meanwhile is held, unsent, until the pause is over (then asked for, if its asker still waits) or its asker gives up.
    A refusal (rate limit, key turned off) is handled by the client itself, and keys in time end the streak."""
    BUSY_IN_A_ROW, PAUSE = 2, 120
    FAILOVER_PRIMARY_WAIT = 12       # with a local worker set, how long to wait on GarlicSaves before the local one takes over

    def __init__(self, garlic, log=lambda m: None, wait=None, local=None):
        self.g = garlic; self.log = log; self.wait = wait
        self.local = local                      # a localworker.LocalWorker for key failover, or None
        self.derivations = Derivations()
        self._lock = threading.Lock(); self._busy = 0; self._paused_until = 0.0
        self.local_keys = 0                     # key requests the local worker served (for the usage view)
        self.sock = socket.socket(); self.sock.bind(('127.0.0.1', 0)); self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            c, _ = self.sock.accept()
            threading.Thread(target=self._handle, args=(c,), daemon=True).start()

    def paused(self):
        """Seconds left of the pause after GarlicSaves was too busy (see above), 0 when there is none."""
        with self._lock:
            return max(0.0, self._paused_until - time.monotonic())

    def _hold(self, c, rec):
        """While the relay pauses: hold this request, unsent. True when its asker still waits once the pause is over."""
        left = self.paused()
        if not left:
            return True
        rec.saw(0, 'held', math.ceil(left))
        while self.paused():
            if not still_waiting(c):
                return False
            time.sleep(Garlic.TICK)
        return still_waiting(c)

    def _handle(self, c):
        try:
            d = b''
            while len(d) < 32:
                x = c.recv(32 - len(d))
                if not x:
                    return
                d += x
            rec = self.derivations.start()
            try:
                key = self._keys(c, d, rec)
            except Exception:
                if rec.end(False):
                    self.log(rec.summary())
                self._after(rec, False)
                return
            if rec.end(True):
                self.log(rec.summary(self.wait))
            self._after(rec, True)
            c.sendall(key)
        except Exception as e:                  # only the type: the text of a failure can quote a server answer
            self.log('key relay: %s' % type(e).__name__)
        finally:
            c.close()

    def _degraded(self):
        """Whether the primary (GarlicSaves) is in no state to serve keys in time: it has a rate limit on, or its latest
        requests have been busy/slow. Used only to decide to go to the local worker first, when one is set."""
        g = self.g
        if g.limited():
            return True
        health = getattr(g, 'health', None)
        state = health.state() if health is not None else None
        return bool(state and state['state'] == 'busy')

    def _derive_local(self, c, d, rec):
        """Keys from the local worker (used when GarlicSaves can't). Its timings don't feed GarlicSaves' health; counted
        for the usage view."""
        rec.saw(0, 'local')
        key = self.local.derive(d[:16].hex(), d[16:].hex(), wanted=lambda: still_waiting(c))
        with self._lock:
            self.local_keys += 1
            self._busy = 0; self._paused_until = 0.0     # the local worker served it: GarlicSaves' streak is moot
        return key

    def _mark_busy(self, start):
        """Tell GarlicSaves' health a key attempt took this long without keys, so _degraded() sends the next request to
        the local worker first, instead of waiting FAILOVER_PRIMARY_WAIT on GarlicSaves again."""
        health = getattr(self.g, 'health', None)
        if health is not None:
            health.keys(max(Health.KEYS_SLOW, time.monotonic() - start), in_time=False)

    def _keys(self, c, d, rec):
        """Transfer keys for one request. Without a local worker: GarlicSaves, holding while it is paused (1.37.2). With
        one: the local worker when GarlicSaves is degraded (rate limited, busy, or the pause is on) or when a GarlicSaves
        try gives no keys and the asker still waits; otherwise GarlicSaves, as normal."""
        if self.local is None:
            if not self._hold(c, rec):
                raise GarlicError('held while GarlicSaves was busy')
            return self.g.derive(d[:16].hex(), d[16:].hex(), on_request=rec.sent, on_status=rec.saw,
                                 wanted=lambda: still_waiting(c))
        if self.paused() or self._degraded():
            try:
                return self._derive_local(c, d, rec)
            except Exception:
                if not still_waiting(c):
                    raise
        start = time.monotonic()
        try:
            return self.g.derive(d[:16].hex(), d[16:].hex(), timeout=self.FAILOVER_PRIMARY_WAIT,
                                 on_request=rec.sent, on_status=rec.saw, wanted=lambda: still_waiting(c))
        except GarlicRefused:
            self._mark_busy(start)              # a rate limit or refusal: the next request should go local first
            if still_waiting(c):
                return self._derive_local(c, d, rec)
            raise
        except Exception:
            self._mark_busy(start)              # GarlicSaves was too slow or failed: mark it, so the next goes local first
            if still_waiting(c):
                return self._derive_local(c, d, rec)
            raise

    def _after(self, rec, answered):
        """Note how this derivation went, in the client's health and in the busy streak (see above): keys in time or not.
        A refusal is about the sign-in, not how busy GarlicSaves is; neither is a derivation that sent nothing (held) or
        that was given up within seconds (a cancelled job)."""
        if rec.by_local:
            return                              # the local worker served it: not a GarlicSaves health or busy signal
        in_time = answered and (self.wait is None or rec.seconds < self.wait)
        busy = not in_time and (answered or rec.reason() not in NOT_CAPACITY + ('held',)) and rec.seconds >= Health.KEYS_SLOW
        health = getattr(self.g, 'health', None)
        if health is not None and (in_time or busy):
            health.keys(rec.seconds, in_time)
        with self._lock:
            if in_time:
                self._busy = 0
            elif busy:
                self._busy += 1
                if self._busy >= self.BUSY_IN_A_ROW:
                    self._busy, self._paused_until = 0, time.monotonic() + self.PAUSE
                    self.log('Key service: GarlicSaves was too busy for %d tries in a row, so Save Garage asks it nothing '
                             'for %d s' % (self.BUSY_IN_A_ROW, self.PAUSE))


class FailoverGarlic:
    """GarlicSaves with a fallback for the save crypto. Decrypt, encrypt and resign try GarlicSaves first unless it has
    a recently observed queue backlog. Each job tries its fallback at most once on a service failure, a timeout or
    while still queued after Health.JOB_BUSY seconds. If a backup tried early fails, GarlicSaves continues the job.
    The fallback is a worker on the user's own console or Save Garage's backup service (relayworker.RelayCrypto).
    Every other attribute is GarlicSaves' own. .failovers counts the attempts to use the fallback.

    An early try (QueueBusy) asks the fallback once only: a fallback that is busy or limiting requests (the backup
    service's 503 or 429) is not waited for, and no early try is made for EARLY_HOLD seconds after, so a backed-up
    GarlicSaves doesn't pile jobs on the backup's one console; the job carries on with GarlicSaves.

    allowed, when given, is asked each time before the fallback runs (the user's "use the backup service" setting); while
    it says no, GarlicSaves' error stands and nothing goes to the fallback. notify(op, phase, error), when given, hears
    about each fallback: phase 'start' (error: what GarlicSaves raised, or QueueBusy), then 'done' (error None) or
    'failed' (error: what the fallback raised), and after an early try that failed, 'resume' (error None): GarlicSaves
    goes on with the job."""
    RETRYABLE = (RateLimited, Unavailable, NetworkError, JobTimedOut)
    # a job GarlicSaves' worker ran and failed in a way that is about its own console, not the save: tried once on the
    # fallback (another console) too. 'Cannot finalize the populated CoW image' is the encrypt worker's last step (the
    # kernel's CoW conversion of the filled image); what Save Garage sends is checked for it first (encsave.check_cow).
    # When the fallback fails as well, GarlicSaves' own error is the one raised, so the page names it (enc_cow_failed).
    WORKER_FAILED = ('populated CoW image',)
    EARLY_HOLD = 300        # seconds with no early try after the fallback was busy, limiting or unreachable on one

    def __init__(self, primary, fallback, allowed=None, notify=None):
        self.primary, self.fallback = primary, fallback
        self.allowed, self.notify = allowed, notify
        self.failovers = {'decrypt': 0, 'encrypt': 0, 'resign': 0}
        self.early_hold_until = 0.0
        self._lock = threading.Lock()

    def _tell(self, op, phase, error):
        if self.notify is not None:
            try:
                self.notify(op, phase, error)
            except Exception:                                   # a log line must never change the job's outcome
                pass

    def _can_failover(self):
        return self.fallback is not None and (self.allowed is None or self.allowed())

    def _early_ok(self):
        """Whether an early try may go to the fallback now: allowed, and not just after it was busy on one."""
        with self._lock:
            held = time.monotonic() < self.early_hold_until
        return not held and self._can_failover()

    def _hold_early(self):
        with self._lock:
            self.early_hold_until = time.monotonic() + self.EARLY_HOLD

    def _run_fallback(self, op, args, kw, reason):
        with self._lock:
            self.failovers[op] += 1
        self._tell(op, 'start', reason)
        try:
            out = getattr(self.fallback, op)(*args, **kw)
        except Exception as e:
            self._tell(op, 'failed', e)
            raise
        self._tell(op, 'done', None)
        return out

    def _run(self, op, args, kw):
        tried_backup, backup_result = False, None
        # an early try asks the backup service once, without waiting out its busy answers (relayworker.RelayCrypto)
        early_kw = dict(kw, busy_tries=1) if getattr(self.fallback, 'BUSY_TRIES', None) else kw

        def try_early_backup(reason):
            nonlocal tried_backup, backup_result
            if not self._early_ok():            # asked again here: the setting may have changed while the job waited
                return False
            tried_backup = True
            try:
                backup_result = self._run_fallback(op, args, early_kw, reason)
                return True
            except Cancelled:
                raise
            except Exception as e:              # whatever went wrong there, GarlicSaves gets the rest of its time
                if isinstance(e, self.RETRYABLE):
                    self._hold_early()          # busy, limiting or unreachable: leave it alone for a while
                self._tell(op, 'resume', None)
                return False

        primary_kw = kw
        if isinstance(self.primary, Garlic) and self._early_ok():
            if self.primary.queue_busy():
                if try_early_backup(QueueBusy('its queue was backed up a moment ago')):
                    return backup_result
                self.primary.set_queue_busy(False)
            if not tried_backup:
                primary_kw = dict(kw, on_queue_busy=try_early_backup)
        try:
            out = getattr(self.primary, op)(*args, **primary_kw)
        except self.RETRYABLE as e:
            if tried_backup or not self._can_failover():
                raise
            return self._run_fallback(op, args, kw, e)
        except JobFailed as e:
            if tried_backup or not self._can_failover() or not any(t in str(e) for t in self.WORKER_FAILED):
                raise
            try:
                return self._run_fallback(op, args, kw, e)
            except Cancelled:
                raise
            except Exception:
                raise e from None
        return backup_result if out is None else out

    def decrypt(self, *a, **k):
        return self._run('decrypt', a, k)

    def encrypt(self, *a, **k):
        return self._run('encrypt', a, k)

    def resign(self, *a, **k):
        return self._run('resign', a, k)

    def __getattr__(self, name):                               # everything else (sign_in, health, reachable, key, ...)
        return getattr(self.primary, name)
