# Copyright (C) 2026 LotteWS. GNU GPL v3; see LICENSE.
"""Own-account Xbox-app native broker. Credentials stay in the hidden broker process."""
import os
import base64
import io
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

import httpx

from .common import ToolError, read_json, target_metadata




class NativeBroker:
    def __init__(self, target=None, *, data_dir, scripts_dir):
        from .common import write_json
        self.target = target_metadata(target) if target else {'xuid': '', 'scid': '00000000-0000-0000-0000-000000000000', 'pfn': ''}
        if target and not self.target['xuid']:
            raise ToolError('Native broker requires a confirmed account XUID')
        script = Path(scripts_dir) / 'launch_xbox_app_broker.ps1'
        if os.name != 'nt' or not script.is_file():
            raise ToolError('Native broker requires Windows and the scripts folder from the complete ZIP')
        self.job = Path(data_dir) / 'broker' / uuid.uuid4().hex
        self.job.mkdir(parents=True)
        metadata, ready = self.job / 'target.json', self.job / 'state.json'
        write_json(metadata, self.target)
        self.pipe_name = 'XboxSaveTransfer-' + uuid.uuid4().hex
        self.stream = None
        command = ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(script),
                   '-Metadata', str(metadata), '-Output', str(ready), '-PipeName', self.pipe_name]
        launched = subprocess.run(command, capture_output=True, timeout=30, creationflags=0x08000000)
        if launched.returncode:
            raise ToolError('Could not start the native Xbox package-context broker')
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                state = read_json(ready)
                if state.get('errorType'):
                    raise ToolError('Native broker initialization failed: ' + str(state.get('hresult')))
                if state.get('ready'):
                    if (self.target['xuid'] and state.get('xuid') != self.target['xuid']) or not state.get('server_profile_verified'):
                        raise ToolError('Native broker account/profile mismatch')
                    self.target['xuid'] = state['xuid']
                    self.state = state
                    raw = open('\\\\.\\pipe\\' + self.pipe_name, 'r+b', buffering=0)
                    self.stream = io.BufferedRWPair(raw, raw, 65536)
                    return
            except (FileNotFoundError, PermissionError, ValueError):
                pass
            time.sleep(0.1)
        raise ToolError('Native broker startup timed out; no app login state inferred')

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
            except (OSError, ToolError):
                pass
            try:
                self.stream.close()
            except OSError:
                pass
            self.stream = None


class NativeRoutingTransport(httpx.BaseTransport):
    def __init__(self, broker, *, service_host='titlestorage.xboxlive.com'):
        self.broker, self.service_host = broker, service_host
        self.other = httpx.HTTPTransport(retries=0, trust_env=False)

    def handle_request(self, request):
        if request.url.host == self.service_host and request.url.path.startswith('/connectedstorage/'):
            body = request.read()
            headers = {k.lower(): v for k, v in request.headers.items()
                       if k.lower() not in {'authorization', 'signature', 'host', 'content-length', 'cookie'}}
            reply = self.broker.exchange({'command': 'http', 'method': request.method,
                'url': str(request.url), 'headers': headers, 'body_base64': base64.b64encode(body).decode()})
            return httpx.Response(reply['status'], headers=reply['headers'],
                                  content=base64.b64decode(reply['body_base64']), request=request)
        return self.other.handle_request(request)

    def close(self):
        self.other.close()
        self.broker.close()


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
        # This marker is removed by NativeRoutingTransport and is NEVER sent to a service.
        return 'NativeBroker-PerRequest-Credentials'

    def summary(self):
        self.validate()
        return {'xuid': self.xuid, 'gamertag': self.broker.state.get('gamertag'), 'strategy': 'native',
                'server_profile_verified': True, 'signature': True, 'sandbox': self.sandbox,
                'device_present': None, 'credential_source': 'current Windows Xbox app native broker'}
