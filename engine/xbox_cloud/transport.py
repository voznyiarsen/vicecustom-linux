# Copyright (C) 2026 LotteWS. GNU GPL v3; see LICENSE.
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .common import ToolError, now, sha


class ServiceError(ToolError):
    def __init__(self, stage, status, code=None, description=None):
        self.stage, self.status, self.code = stage, status, code
        self.description = description
        super().__init__(f"{stage}: HTTP {status}, service code={code or 'unknown'}" + (f"; {description}" if description else ''))


def error_description(response):
    try:
        p = response.json()
        if isinstance(p, str):
            p = json.loads(p)
        if not isinstance(p, dict):
            return None
        value = p.get('description') or p.get('Description') or p.get('message') or p.get('Message')
        if not isinstance(value, str):
            return None
        # Suppress authentication-related text and redact URLs/opaque long strings.
        if re.search(r'(?i)token|cookie|secret|password|ticket|signature|private.?key|bearer', value):
            return '[authentication details omitted]'
        value = re.sub(r'https?://\S+|[A-Za-z0-9_+/=-]{48,}', '[redacted]', value)
        return value[:300]
    except (ValueError, TypeError):
        return None


def error_code(response):
    try:
        p = response.json()
        if isinstance(p, dict):
            for key in ("code", "Code", "XErr", "error"):
                value = p.get(key)
                if isinstance(value, dict):
                    value = value.get("code")
                if value is not None:
                    value = str(value)
                    return value if re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", value) else "unrecognized"
    except ValueError:
        pass
    if response.content.lstrip().startswith(b"<"):
        try:
            from xml.etree.ElementTree import fromstring
            value = fromstring(response.content).findtext("Code")
            if value and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", value):
                return value
        except Exception:
            pass
    value = response.headers.get("x-ms-error-code") or response.headers.get("x-err")
    return value if value and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", value) else None


class Audit:
    """Allowlisted fields only: never log arbitrary bodies, URLs, headers or exceptions."""
    def __init__(self, path=None, *, environment="microsoft-live", strategy="none"):
        self.path = Path(path) if path else None
        self.environment, self.strategy = environment, strategy
        self.events = []

    def emit(self, **fields):
        entry = {"time_utc": now(), "environment": self.environment,
                 "strategy": self.strategy, **fields}
        self.events.append(entry)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def response_hook(self, response):
        response.read()
        r = response.request
        default_stage = {"device.auth.xboxlive.com": "DeviceAuthentication",
                         "user.auth.xboxlive.com": "UserAuthentication",
                         "xsts.auth.xboxlive.com": "XSTSAuthorization",
                         "login.live.com": "MicrosoftOAuth"}.get(r.url.host, "Authentication")
        stage = r.extensions.get("stage", default_stage)
        # Paths and query strings may contain SAS/device codes. Record host and phase only.
        self.emit(stage=stage, method=r.method, host=r.url.host,
                  status=response.status_code, service_code=error_code(response),
                  service_description=error_description(response) if response.status_code >= 400 else None,
                  response_bytes=len(response.content), response_sha256=sha(response.content))

    def request_hook(self, request):
        stage = request.extensions.get("stage") or {
            "device.auth.xboxlive.com": "DeviceAuthentication", "user.auth.xboxlive.com": "UserAuthentication",
            "xsts.auth.xboxlive.com": "XSTSAuthorization", "login.live.com": "MicrosoftOAuth"
        }.get(request.url.host, "Authentication")
        self.emit(stage=stage, method=request.method, host=request.url.host, status=None, event="request-started")


class Transport:
    def __init__(self, audit=None, *, timeout=30, retries=2, client=None, mock=False):
        self.audit = audit or Audit(environment="mock" if mock else "microsoft-live")
        self.retries, self.mock = retries, mock
        self.client = client or httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False,
                                            event_hooks={"request": [self.audit.request_hook], "response": [self.audit.response_hook]})

    def close(self):
        self.client.close()

    def request(self, method, url, *, stage, headers=None, data=None, json_body=None,
                expected=(200,), retry=False):
        p = urlsplit(url)
        if self.mock and p.hostname not in {"127.0.0.1", "localhost"}:
            raise ToolError("Mock transport can only contact loopback hosts")
        if p.scheme != "https" and not (self.mock and p.scheme == "http" and p.hostname in {"127.0.0.1", "localhost"}):
            raise ToolError("HTTPS required (HTTP allowed only for loopback Mock Server)")
        for attempt in range(self.retries + 1):
            try:
                body = json.dumps(json_body, separators=(",", ":")).encode() if json_body is not None else data
                r = self.client.request(method, url, headers=headers, content=body, extensions={"stage": stage})
            except httpx.TransportError as exc:
                self.audit.emit(stage=stage, method=method, status=None, error_type=type(exc).__name__, attempt=attempt)
                if retry and attempt < self.retries:
                    time.sleep(min(0.1 * 2**attempt, 1))
                    continue
                raise ToolError(f"{stage}: network failure ({type(exc).__name__}); inspect journal before retry") from None
            if r.status_code in expected:
                return r
            if retry and r.status_code in {429, 500, 502, 503, 504} and attempt < self.retries:
                delay = r.headers.get("retry-after", "0.1")
                try:
                    seconds = float(delay)
                except ValueError:
                    seconds = 1
                if seconds > 30:
                    raise ServiceError(stage, r.status_code, error_code(r), error_description(r))
                time.sleep(max(0, seconds))
                continue
            raise ServiceError(stage, r.status_code, error_code(r), error_description(r))
