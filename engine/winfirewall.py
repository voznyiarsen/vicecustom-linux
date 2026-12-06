"""Windows Firewall and pairing (1.52.0): players hit CE-112025-1 ("can't find your other console") when Windows has no
inbound rule that lets the PS5 reach Save Garage on TCP 1004-1005 and UDP 1006.

status() reads, never changes: the inbound rules that cover those ports for Save Garage's program on the Private
profile, the network profiles in use (a Public network gets none of the Private rules), whether the firewall is on for
the Private profile, and the firewall products Windows Security Center knows about (Avast, Norton and others have their
own firewalls, which these rules don't reach). It runs one PowerShell command and parses its JSON, so nothing depends on
the language Windows is in.

allow() adds the two rules, only when the player clicks the button for it: one elevated netsh run (PowerShell's
Start-Process -Verb RunAs, so Windows shows its UAC prompt) that reads both add commands from a small script file in
Save Garage's data folder. Cancelling the prompt changes nothing. Afterwards status() is read again, so the page shows
what Windows really has. Experimental: not tested on a Windows PC by us yet.

Both take run= (a function like subprocess.run) so the tests can mock Windows."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# the two rules, by name: the TCP one has the name the Help's PowerShell command used since 1.37.2, so a player who ran
# that already has it
RULE_TCP = 'Save Garage PS5 TCP 1004-1005'
RULE_UDP = 'Save Garage PS5 UDP 1006'
NEEDED = (('TCP', 1004), ('TCP', 1005), ('UDP', 1006))
NOWIN = 0x08000000 if os.name == 'nt' else 0      # CREATE_NO_WINDOW
CANCELLED = 1223                                  # ERROR_CANCELLED: the UAC prompt was answered No

PS_STATUS = r"""
$ErrorActionPreference = 'SilentlyContinue'
$o = [ordered]@{}
$o.profiles = @(Get-NetConnectionProfile | ForEach-Object { [ordered]@{alias = [string]$_.InterfaceAlias; category = [string]$_.NetworkCategory} })
$o.firewall = @(Get-NetFirewallProfile | ForEach-Object { [ordered]@{name = [string]$_.Name; enabled = [string]$_.Enabled} })
$ports = @{}; Get-NetFirewallPortFilter -All | ForEach-Object { $ports[$_.InstanceID] = $_ }
$apps = @{}; Get-NetFirewallApplicationFilter -All | ForEach-Object { $apps[$_.InstanceID] = $_ }
$o.rules = @(Get-NetFirewallRule -Direction Inbound -Enabled True | ForEach-Object {
  $p = $ports[$_.InstanceID]; $a = $apps[$_.InstanceID]
  [ordered]@{name = [string]$_.DisplayName; action = [string]$_.Action; profile = [string]$_.Profile;
             protocol = [string]$p.Protocol; port = (@($p.LocalPort) -join ','); program = [string]$a.Program} })
$o.thirdParty = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName FirewallProduct | ForEach-Object { [string]$_.displayName })
ConvertTo-Json -InputObject $o -Depth 4 -Compress
"""


def supported():
    return sys.platform == 'win32'


def _as_list(v):
    """ConvertTo-Json gives one item where a list of one was meant; nothing gives null."""
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _proto_ok(rule_proto, proto):
    p = str(rule_proto or 'Any').strip().upper()
    return p in ('ANY', '') or p == proto or p == {'TCP': '6', 'UDP': '17'}[proto]


def _port_ok(rule_port, port):
    """LocalPort as Windows gives it: Any, 1005, 1004-1005, a comma list of those, or keywords (RPC, PlayToDiscovery...)
    that never cover our ports."""
    for part in str(rule_port or 'Any').split(','):
        part = part.strip()
        if part.lower() in ('any', ''):
            return True
        m = re.fullmatch(r'(\d+)(?:-(\d+))?', part)
        if m and int(m[1]) <= port <= int(m[2] or m[1]):
            return True
    return False


def _profile_ok(rule_profile, profile='Private'):
    p = str(rule_profile or 'Any')
    return 'any' in p.lower() or profile.lower() in [x.strip().lower() for x in p.split(',')]


def _program_ok(rule_program, program):
    p = str(rule_program or 'Any').strip().strip('"')
    if p.lower() in ('any', ''):
        return True
    norm = lambda x: str(x).replace('/', '\\').lower()          # Windows paths: either slash, any case
    return norm(os.path.expandvars(p)) == norm(program)


def evaluate(raw, program):
    """The page's view of status()'s raw JSON: what is missing and what to tell the player."""
    rules = [r for r in _as_list(raw.get('rules')) if isinstance(r, dict)]
    fw = {str(f.get('name', '')).lower(): str(f.get('enabled', '')) for f in _as_list(raw.get('firewall')) if isinstance(f, dict)}
    firewall_on = fw.get('private', 'True').lower() != 'false'    # NotConfigured means the default, which is on
    missing, blocked = [], []
    for proto, port in NEEDED:
        match = [r for r in rules if _proto_ok(r.get('protocol'), proto) and _port_ok(r.get('port'), port)
                 and _profile_ok(r.get('profile')) and _program_ok(r.get('program'), program)]
        if any(str(r.get('action', '')).lower() == 'block' for r in match):
            blocked.append('%s %d' % (proto, port))           # a block rule wins over any allow rule
        elif not any(str(r.get('action', '')).lower() == 'allow' for r in match):
            missing.append('%s %d' % (proto, port))
    profiles = [p for p in _as_list(raw.get('profiles')) if isinstance(p, dict)]
    public = sorted({str(p.get('alias', '')) for p in profiles if str(p.get('category', '')).lower() == 'public'})
    third = sorted({str(n) for n in _as_list(raw.get('thirdParty')) if n and 'windows' not in str(n).lower()})
    return {'supported': True, 'checked': True, 'firewallOn': firewall_on,
            'missing': missing if firewall_on else [], 'blocked': blocked if firewall_on else [],
            'needsRules': bool(firewall_on and (missing or blocked)),
            'public': public, 'thirdParty': third}


def status(program=None, run=subprocess.run):
    """What Windows has now (read only). Off Windows: {'supported': False}."""
    if not supported() and run is subprocess.run:
        return {'supported': False}
    program = program or sys.executable
    try:
        out = run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', PS_STATUS],
                  capture_output=True, text=True, timeout=60, creationflags=NOWIN)
        raw = json.loads((out.stdout or '').strip() or '{}')
    except (OSError, subprocess.SubprocessError, ValueError):
        return {'supported': True, 'checked': False}
    if not isinstance(raw, dict):
        return {'supported': True, 'checked': False}
    return evaluate(raw, program)


def netsh_script(program):
    """The two add commands, as netsh -f reads them (one per line). program= keeps the rules to Save Garage itself, and
    remoteip=localsubnet to the home network."""
    common = 'dir=in action=allow program="%s" profile=private remoteip=localsubnet enable=yes' % program
    return ('advfirewall firewall add rule name="%s" %s protocol=TCP localport=1004-1005\r\n'
            'advfirewall firewall add rule name="%s" %s protocol=UDP localport=1006\r\n') % (RULE_TCP, common, RULE_UDP, common)


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def elevate_command(script_path):
    """PowerShell that runs netsh -f <script> elevated (UAC prompt), waits, and exits with netsh's code, or 1223 when the
    prompt was answered No."""
    return ("try { $p = Start-Process -FilePath 'netsh.exe' -ArgumentList @('-f', %s) -Verb RunAs -WindowStyle Hidden "
            "-Wait -PassThru -ErrorAction Stop; exit $p.ExitCode } catch { $e = $_.Exception; "
            "while ($e -and -not $e.NativeErrorCode) { $e = $e.InnerException }; "
            "if ($e -and $e.NativeErrorCode -eq 1223) { exit 1223 }; exit 2 }") % _ps_quote('"%s"' % script_path)


def allow(data_dir, program=None, run=subprocess.run):
    """Add both rules, elevated, after the player clicked for it. {'result': 'added'|'cancelled'|'failed', 'status': ...}"""
    if not supported() and run is subprocess.run:
        return {'result': 'failed', 'status': {'supported': False}}
    program = program or sys.executable
    if '"' in program or '\n' in program:
        return {'result': 'failed', 'status': status(program, run)}
    script = Path(data_dir) / 'firewall_rules.txt'
    try:
        script.write_text(netsh_script(program), encoding='utf-8')
        out = run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', elevate_command(script)],
                  capture_output=True, text=True, timeout=300, creationflags=NOWIN)
        code = out.returncode
    except (OSError, subprocess.SubprocessError):
        code = -1
    finally:
        try:
            script.unlink()
        except OSError:
            pass
    now = status(program, run)
    if code == CANCELLED:
        return {'result': 'cancelled', 'status': now}
    ok = now.get('checked') and not now.get('missing') and not now.get('blocked')
    return {'result': 'added' if code == 0 and ok else 'failed', 'status': now}
