# Copyright (C) 2026 LotteWS. GNU GPL v3; see LICENSE.
"""Turns what went wrong in the Xbox cloud branch into a code the page can explain.

Before 1.51.0 everything that wasn't already an xbox_* code became xbox_cloud_failed ("Check the Xbox app account"),
and the real reason only reached the job log. classify() maps the broker's and the service's common failures to their
own codes; anything it doesn't recognise still ends as xbox_cloud_failed. The detail (for the job log) never holds a
token: the broker and transport already strip those before a message is made."""
import re

from .common import ToolError


class CodedError(ToolError):
    """A failure that already knows its xbox_* code, with a short detail for the log."""
    def __init__(self, code, detail=''):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


# Reasons the broker script itself throws (native_storage_broker.ps1 copies only these into its state file).
BROKER_REASONS = {
    'No Xbox app account is signed in': 'xbox_signed_out',
    'Native server profile verification failed': 'xbox_signed_out',
    'Selected Xbox app account mismatch': 'xbox_account_changed',
    'Native profile identity mismatch': 'xbox_account_changed',
    'Native authentication timed out': 'xbox_broker_timeout',
}

# .NET exception types that mean the Xbox app's sign-in libraries (Gaming Services) are missing or too old.
MISSING_PARTS = ('TypeLoadException', 'FileNotFoundException', 'FileLoadException', 'TypeInitializationException',
                 'MissingMethodException', 'BadImageFormatException')
# HRESULTs from those libraries: class not registered, no such interface, Gaming Services not installed.
MISSING_HRESULTS = {'0x80040154', '0x80004002', '0x80070002', '0x80073CF3', '0x80073D19'}
# Not signed in / no user / user cancelled the silent sign-in.
SIGNED_OUT_HRESULTS = {'0x8015DC09', '0x8015DC0A', '0x8015DC12', '0x8015DC13', '0x89235172', '0x89235175', '0x800704C7'}

CHANGED = ('Cloud save changed since download', 'Concurrent cloud modification', 'Cloud changed while preparing',
           'Container changed while downloading', 'Container index changed during backup')


def broker_init(state):
    """The code for a broker that wrote an error into its state file instead of becoming ready."""
    reason = str(state.get('reason') or '')
    if reason in BROKER_REASONS:
        return BROKER_REASONS[reason]
    kind = str(state.get('errorType') or '').rsplit('.', 1)[-1]
    hresult = str(state.get('hresult') or '').upper().replace('0X', '0x')
    if kind in MISSING_PARTS or hresult in MISSING_HRESULTS:
        return 'xbox_gaming_services'
    if hresult in SIGNED_OUT_HRESULTS:
        return 'xbox_signed_out'
    return 'xbox_broker_failed'


def from_status(status):
    status = int(status)
    if status in (401, 403):
        return 'xbox_cloud_denied'
    if status == 404:
        return 'xbox_cloud_not_found'
    if status in (409, 412):
        return 'xbox_cloud_changed'
    if status == 429 or 500 <= status <= 599:
        return 'xbox_service_busy'
    return None


def classify(exc):
    """(code, detail) for an exception from the Xbox cloud branch."""
    if isinstance(exc, CodedError):
        return exc.code, exc.detail
    text = str(exc)
    if re.fullmatch(r'xbox_[a-z_]+|busy', text):
        return text, ''
    status = getattr(exc, 'status', None)
    if status is None:
        m = re.search(r'\bHTTP (\d{3})\b', text)
        status = m and m.group(1)
    code = from_status(status) if status else None
    if code:
        return code, text
    if 'network failure' in text:
        return 'xbox_network', text
    if any(s in text for s in CHANGED):
        return 'xbox_cloud_changed', text
    if text.startswith('Native request failed'):
        # "<hresult> / <stage> / <type> / <message>": signing happens in GetNativeCredentials, sending in HttpSend.
        if '/ GetNativeCredentials /' in text:
            return 'xbox_signin_expired', text
        if '/ HttpSend /' in text:
            return 'xbox_network', text
    if text.startswith(('Native broker disconnected', 'Native broker connection is closed',
                        'Native broker session is not authenticated')):
        return 'xbox_broker_closed', text
    return 'xbox_cloud_failed', text
