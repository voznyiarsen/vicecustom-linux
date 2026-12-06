# Copyright (C) 2026 LotteWS. GNU GPL v3; see LICENSE.
"""Own-account Xbox-app native broker. Credentials stay in the hidden broker process.

Windows only. windows/launch_xbox_app_broker.ps1 starts windows/native_storage_broker.ps1 inside the Xbox app's package
(Invoke-CommandInDesktopPackage), where the Xbox app's own sign-in can sign requests. The broker:
- runs as the signed-in Windows user, never elevated, and installs or downloads nothing;
- signs and sends only GETs of this account's Title Hub history (to find GTA VI) and requests under GTA VI's own
  Connected Storage for this account (titlestorage.xboxlive.com/connectedstorage/users/xuid(<you>)/scids/<GTA VI>);
- talks to this process over a named pipe only this Windows user can open, and exits when the pipe closes, or after a
  minute if nothing connects. No token, cookie or password is written anywhere or passed to this process."""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

from .common import ToolError, read_json, require_gta6, target_metadata
from .errors import CodedError, broker_detail, broker_init

CREATE_NO_WINDOW = 0x08000000


# The broker loads the Xbox app's own sign-in library (Microsoft.GamePlatform.Services) into Windows PowerShell, so the
# PowerShell has to be the machine's own: on 64-bit Windows a 32-bit Save Garage would get the 32-bit one from System32
# (redirected to SysWOW64), so it asks for Sysnative. On Windows on ARM (an ARM laptop, Discord 1.51.0: "Powershell pops
# up for a second") System32 holds ARM64 PowerShell, which can load the library only from an ARM64 Xbox app; nobody has
# tested Xbox cloud saves there, so a broker that doesn't start on ARM gets its own message (xbox_windows_arm).
MACHINES = {0xAA64: 'ARM64', 0x8664: 'AMD64', 0x014C: 'x86'}


def native_machine():
    """The PC's own processor ('ARM64', 'AMD64', 'x86'), not this process's: an x64 Save Garage emulated on an ARM PC
    reads AMD64 from its environment, so IsWow64Process2 is asked first (Windows 10 1709 and later)."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        proc, machine = wintypes.USHORT(), wintypes.USHORT()
        if k.IsWow64Process2(k.GetCurrentProcess(), ctypes.byref(proc), ctypes.byref(machine)):
            return MACHINES.get(machine.value, '0x%04X' % machine.value)
    except (AttributeError, OSError, ImportError, ValueError):
        pass
    env = os.environ
    return str(env.get('PROCESSOR_ARCHITEW6432') or env.get('PROCESSOR_ARCHITECTURE') or '').upper()


def powershell():
    """Windows PowerShell by its full path, so a powershell.exe next to Save Garage or in the current folder is never run.
    The machine's own one: Sysnative from a 32-bit process on 64-bit Windows, where System32 would give the 32-bit one."""
    root = Path(os.environ.get('SystemRoot') or r'C:\Windows')
    tail = Path('WindowsPowerShell') / 'v1.0' / 'powershell.exe'
    exe = root / 'System32' / tail
    if sys.maxsize <= 2 ** 32 and (root / 'Sysnative' / tail).is_file():
        exe = root / 'Sysnative' / tail
    if not exe.is_file():
        raise ToolError('xbox_windows_required')
    return str(exe)


def broker_command(script, metadata, ready, pipe_name):
    """The launcher's command line. Paths are ours (the data folder); still, none may hold a quote the launcher could
    be confused by, and the pipe name is a fixed pattern."""
    if not re.fullmatch(r'XboxSaveTransfer-[0-9a-f]{32}', pipe_name):
        raise ToolError('Invalid broker pipe name')
    for p in (script, metadata, ready):
        if any(c in str(p) for c in '"\r\n\x00'):
            raise ToolError('The data folder path holds a character the Xbox broker cannot use')
    return [powershell(), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(script),
            '-Metadata', str(metadata), '-Output', str(ready), '-PipeName', pipe_name]


# How long a starting broker may take to say ready or failed. The broker's own waits: the Xbox app's silent sign-in
# (up to 30 s) and the profile check, which asks again for up to ~25 s when Xbox Live refuses or is busy (1.53.0, #160).
STARTUP_SECONDS = 90
# A session folder (broker/<32 hex>) left by a Save Garage that closed without cleaning up: it holds the account's XUID
# and gamertag and is never used again. Nothing else is touched: the Xbox app's own sign-in and its tokens are the Xbox
# app's, and Save Garage keeps no sign-in of its own that could go stale.
STALE_SESSION_SECONDS = 3600
SESSION_RE = re.compile(r'[0-9a-f]{32}')
# Start failures worth one more go with a new broker (a new PowerShell and a new Xbox app sign-in object): an unexplained
# start failure, a profile check Xbox Live refused, a dropped connection. Not timeouts (another full wait), not a busy
# service (the broker already waited), not account problems (the person has to act).
RETRY_START = ('xbox_broker_failed', 'xbox_profile_check_failed', 'xbox_network')
RETRY_PAUSE = 3


def clear_stale_sessions(root, now=None):
    """Removes leftover broker session folders under root older than STALE_SESSION_SECONDS. Only folders named like a
    session (32 hex digits); never a link or a file. Returns how many went."""
    now = time.time() if now is None else now
    try:
        entries = list(Path(root).iterdir())
    except OSError:
        return 0
    removed = 0
    for p in entries:
        try:
            if not SESSION_RE.fullmatch(p.name) or p.is_symlink() or not p.is_dir():
                continue
            if now - p.stat().st_mtime < STALE_SESSION_SECONDS:
                continue
        except OSError:
            continue
        shutil.rmtree(p, ignore_errors=True)
        removed += 1
    return removed


def start(target=None, *, data_dir, scripts_dir, log=None):
    """A ready NativeBroker. A start that failed in a way a new broker might not (RETRY_START) is tried once more after a
    short pause; the first failure goes to the job log either way."""
    try:
        return NativeBroker(target, data_dir=data_dir, scripts_dir=scripts_dir)
    except CodedError as e:
        if e.code not in RETRY_START:
            raise
        if log:
            log('Xbox app sign-in failed (%s: %s); trying once more' % (e.code, e.detail))
    time.sleep(RETRY_PAUSE)
    return NativeBroker(target, data_dir=data_dir, scripts_dir=scripts_dir)


# broker failures that, on Windows on ARM, may well be the processor: the sign-in library didn't load or never answered
ARM_SUSPECT = ('xbox_app_missing', 'xbox_gaming_services', 'xbox_broker_failed', 'xbox_broker_timeout')


class NativeBroker:
    def __init__(self, target=None, *, data_dir, scripts_dir):
        from .common import write_json
        if target:
            self.target = require_gta6(target_metadata(target))
            if not self.target['xuid']:
                raise ToolError('Native broker requires a confirmed account XUID')
        else:   # sign-in: the profile and Title Hub only; no storage address is usable with this all-zero SCID
            self.target = {'xuid': '', 'scid': '00000000-0000-0000-0000-000000000000', 'pfn': ''}
        script = Path(scripts_dir) / 'launch_xbox_app_broker.ps1'
        if os.name != 'nt' or not script.is_file():
            raise ToolError('xbox_windows_required')
        self.stream = None
        self.state = {}
        clear_stale_sessions(Path(data_dir) / 'broker')
        self.job = Path(data_dir) / 'broker' / uuid.uuid4().hex
        self.job.mkdir(parents=True)
        try:
            metadata, ready = self.job / 'target.json', self.job / 'state.json'
            write_json(metadata, self.target)
            self.pipe_name = 'XboxSaveTransfer-' + uuid.uuid4().hex
            command = broker_command(script, metadata, ready, self.pipe_name)
            try:
                launched = subprocess.run(command, capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
            except subprocess.TimeoutExpired:
                raise CodedError('xbox_broker_timeout', 'The Xbox app broker launcher did not finish in 30 s') from None
            if launched.returncode:
                # Invoke-CommandInDesktopPackage fails when the Xbox app (Microsoft.GamingApp) isn't installed for
                # this Windows user, or is too old to host the broker.
                raise CodedError('xbox_app_missing', 'Could not start the native Xbox package-context broker (exit '
                                 + str(launched.returncode) + ')')
            self._connect(ready)
        except CodedError as e:
            self.close()
            machine = native_machine()
            if machine == 'ARM64' and e.code in ARM_SUSPECT:
                raise CodedError('xbox_windows_arm', e.detail + ' (' + e.code + ', Windows on ARM)') from None
            raise
        except BaseException:
            self.close()
            raise

    def _connect(self, ready):
        deadline = time.monotonic() + STARTUP_SECONDS
        while time.monotonic() < deadline:
            try:
                state = read_json(ready)
            except (FileNotFoundError, PermissionError, ValueError):
                time.sleep(0.1)
                continue
            if state.get('errorType'):
                raise CodedError(broker_init(state), broker_detail(state))
            if state.get('ready'):
                # Connect first, so a refusal below can tell the broker to stop rather than leave it waiting.
                raw = open('\\\\.\\pipe\\' + self.pipe_name, 'r+b', buffering=0)
                self.stream = io.BufferedRWPair(raw, raw, 65536)
                if ((self.target['xuid'] and state.get('xuid') != self.target['xuid']) or not state.get('server_profile_verified')
                        or not re.fullmatch(r'\d{1,20}', str(state.get('xuid', '')))):
                    raise CodedError('xbox_account_changed', 'Native broker account/profile mismatch')
                self.target['xuid'] = state['xuid']
                self.state = state
                return
            time.sleep(0.1)
        raise CodedError('xbox_broker_timeout', 'Native broker startup timed out; no app login state inferred')

    def exchange(self, payload):
        if self.stream is None:
            raise ToolError('Native broker connection is closed')
        raw = json.dumps(payload, ensure_ascii=True, separators=(',', ':')).encode() + b'\n'
        self.stream.write(raw)
        self.stream.flush()
        line = self.stream.readline()
        if not line:
            raise ToolError('Native broker disconnected; inspect the upload journal before retrying')
        result = json.loads(line)
        if result.get('native_error'):
            raise ToolError('Native request failed: ' + str(result.get('hresult')) + ' / ' +
                            str(result.get('stage')) + ' / ' + str(result.get('native_error')) + ' / ' +
                            str(result.get('diagnostic', '')))
        return result

    def close(self):
        if self.stream:
            try:
                self.exchange({'command': 'close'})
            except (OSError, ValueError, ToolError):
                pass
            try:
                self.stream.close()
            except OSError:
                pass
            self.stream = None
        # target.json and state.json hold the account's XUID and gamertag: they go with the session.
        if getattr(self, 'job', None) is not None:
            shutil.rmtree(self.job, ignore_errors=True)


class NativeIdentity:
    strategy = 'native'
    signer = None
    native_signing = True
    sandbox = 'RETAIL'
    relying_party = 'http://xboxlive.com'
    device_present = None  # Native broker owns the actual device context; no invented token claims.

    def __init__(self, broker):
        self.broker = broker
        self.xuid = broker.target['xuid']
        self.token = self

    def validate(self):
        if self.broker.stream is None or not self.broker.state.get('server_profile_verified'):
            raise ToolError('Native broker session is not authenticated')

    def authorization_header(self):
        # This marker is removed by Transport before the broker sees the request and is NEVER sent to a service.
        return 'NativeBroker-PerRequest-Credentials'

    def summary(self):
        self.validate()
        return {'xuid': self.xuid, 'gamertag': self.broker.state.get('gamertag'), 'strategy': 'native',
                'server_profile_verified': True, 'signature': True, 'sandbox': self.sandbox,
                'device_present': None, 'credential_source': 'current Windows Xbox app native broker'}
