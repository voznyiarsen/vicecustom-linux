# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""3D models for the View in 3D dialog (Save Garage feature module; GET /api/models3d, GET /api/models3d/file,
POST /api/models3d/settings). READ ONLY as far as saves go: nothing here reads or writes a save.

TWO SOURCES, BOTH OPTIONAL
  six     GTA VI Explorer (https://six.mics.dev, by Mic Scripts). models3ddata.py lists its model files for the
          garments and vehicles Save Garage shows (tools/gen_models3d.py). On by default; config.json "models3d"
          {"six": false} switches it off, and then the page only links to the site.
          The site sends no CORS headers, so a page can't read its files itself: when the player opens View in 3D,
          the page asks GET /api/models3d/file?f=<file>, and this module fetches that one file from the site (curl,
          HTTPS only, no redirects, the user's proxy), checks it (check_glb) and hands it to the page with a
          private browser-cache lifetime. Nothing is written to disk. Only a file name listed in models3ddata.py
          is ever asked for (never free text), and no Referer or cookie goes with it.
  assets  "Save Garage assets": 3D files exported from the game's own files, hosted as static files with a
          manifest.json (docs/API.md, "3D models"), for the Wardrobe's 3D outfit editor and View in 3D. They live at
          https://savegarage.dev/assets3d/ (DEFAULT_ASSETS) unless config.json "models3d" {"assetsBase": "<URL>/"}
          names another address, or "" (off). The page reads those files itself, so the page's
          Content-Security-Policy (app.py, page_csp) lets it connect to that one origin, and to no other, only while
          one is set. Nothing about the player or the save goes with a request.

check_glb is the same check the page's viewer (ui/viewer3d.js) runs on every file before it parses it: a glTF 2.0
binary whose buffers and images are all inside the file (no URI, so nothing else is loaded from anywhere), with no
extension that needs a decoder (Draco, meshopt, Basis). The one exception is the page's own: the Save Garage assets
(the web3d export, manifest format "save-garage-web3d/1") are meshopt-compressed, so the viewer bundles meshoptimizer's
plain-JavaScript reference decoder (ui/vendor/meshoptimizer, MIT; no WebAssembly, so the CSP needs no
'wasm-unsafe-eval') and lets EXT_meshopt_compression through for those files only. GTA VI Explorer's files, the ones
this module fetches, never use it, and check_glb still refuses it.
"""
import json
import re
import struct
import subprocess
import threading
from urllib.parse import urlsplit

import models3ddata as D
import updater

FEATURE = 'models3d'
SETTING = 'models3d'                            # its entry in config.json: {"six": bool, "assetsBase": str}
SIX_ORIGIN = 'https://six.mics.dev'
SIX_BASE = SIX_ORIGIN + '/explorer/assets/glb/'
SIX_PAGE_ITEM = SIX_ORIGIN + '/clothes?item='
DEFAULT_ASSETS = 'https://savegarage.dev/assets3d/'   # the Save Garage assets, unless the player sets another or ""
FILE = re.compile(r'^(?:clothing|characters|vehicles|airsea)_[0-9a-f]{4,8}_[a-z0-9_]{1,120}\.glb(?:\?v=[a-z0-9]{1,8})?$')
SIX_FILES = frozenset([v[0] for v in D.GARMENTS.values()] + [v[0] for v in D.VEHICLES.values()])
MAX_BYTES = 48 << 20                            # the largest file the site lists is about 13 MB
TIMEOUT = 90
USER_AGENT = 'SaveGarage (+https://github.com/NotHGM/save-garage)'
ASSETS_BASE = re.compile(r'^(?:https://[a-z0-9.-]{1,253}(?::[0-9]{1,5})?|http://(?:127\.0\.0\.1|localhost):[0-9]{2,5})'
                         r'/(?:[A-Za-z0-9._~-]+/){0,8}$')

# extensions a model may use: three.js's GLTFLoader reads these without a decoder. Draco, meshopt and Basis need one
# (a WASM or worker), which Save Garage doesn't bundle, so a model that uses them is refused.
OK_EXTENSIONS = frozenset({
    'EXT_texture_webp', 'KHR_mesh_quantization', 'KHR_texture_transform', 'KHR_materials_emissive_strength',
    'KHR_materials_specular', 'KHR_materials_ior', 'KHR_materials_unlit', 'KHR_materials_clearcoat',
    'KHR_materials_sheen', 'KHR_materials_transmission', 'KHR_materials_volume', 'KHR_materials_iridescence',
    'KHR_materials_anisotropy', 'KHR_materials_dispersion', 'KHR_materials_diffuse_transmission',
    'KHR_materials_variants'})
NEEDS_DECODER = frozenset({'KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_meshopt_compression',
                           'KHR_texture_basisu', 'EXT_texture_avif'})
_INFLIGHT = threading.BoundedSemaphore(2)       # at most two downloads from the site at a time


class Refused(Exception):
    """code: models3d_off, models3d_unknown, models3d_offline, models3d_too_large, models3d_bad."""

    def __init__(self, code, detail=''):
        super().__init__(detail or code)
        self.code = code


def settings(cfg):
    """The two settings from config.json: six on unless false, assetsBase DEFAULT_ASSETS when not set, '' when off
    (set to "", or not a valid address)."""
    m = cfg.get(SETTING) if isinstance(cfg, dict) else None
    m = m if isinstance(m, dict) else {}
    base = m.get('assetsBase', DEFAULT_ASSETS)
    return {'six': m.get('six', True) is not False,
            'assetsBase': base if isinstance(base, str) and ASSETS_BASE.match(base) else ''}


def clean_base(value):
    """A Save Garage assets address as typed: '' (off) or an https:// address (http:// only for this computer, for
    testing) ending in '/', with no query, fragment or user name. ValueError otherwise."""
    if value is None or value == '':
        return ''
    if not isinstance(value, str) or len(value) > 300:
        raise ValueError('assetsBase must be an address')
    v = value.strip()
    if not v.endswith('/'):
        v += '/'
    if not ASSETS_BASE.match(v):
        raise ValueError('assetsBase must be an https:// address ending in a folder, with no query')
    return v


def origin_of(base):
    """'https://host[:port]' of a valid assets address, for the page's Content-Security-Policy; '' when off."""
    if not base or not ASSETS_BASE.match(base):
        return ''
    u = urlsplit(base)
    return '%s://%s' % (u.scheme, u.netloc)


def index(cfg):
    """GET /api/models3d: the settings, and GTA VI Explorer's files for the page (garments by drawable, vehicles by
    model hash), so the page knows which rows get View in 3D."""
    s = settings(cfg)
    return {'feature': FEATURE, 'six': {'on': s['six'], 'origin': SIX_ORIGIN, 'pageItem': SIX_PAGE_ITEM,
                                        'garments': D.GARMENTS, 'vehicles': D.VEHICLES},
            'assets': {'base': s['assetsBase'], 'default': DEFAULT_ASSETS},
            'source': 'GTA VI Explorer (six.mics.dev) by Mic Scripts: its model files, fetched one at a time when asked'}


def six_url(f):
    """The address of one of GTA VI Explorer's files: only a file models3ddata.py lists, matching FILE."""
    if not isinstance(f, str) or f not in SIX_FILES or not FILE.match(f):
        raise Refused('models3d_unknown')
    return SIX_BASE + f


def check_glb(data):
    """Whether bytes are a self-contained glTF 2.0 binary Save Garage may show; Refused('models3d_bad') if not."""
    def bad(why):
        raise Refused('models3d_bad', why)
    if len(data) < 28 or data[:4] != b'glTF':
        bad('not a glTF binary')
    version, length = struct.unpack_from('<II', data, 4)
    if version != 2 or length != len(data):
        bad('glTF version or length')
    clen, ctype = struct.unpack_from('<II', data, 12)
    if ctype != 0x4E4F534A or 20 + clen > len(data):
        bad('no JSON chunk')
    try:
        j = json.loads(data[20:20 + clen].decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        bad('JSON chunk')
    if not isinstance(j, dict) or not str((j.get('asset') or {}).get('version', '')).startswith('2.'):
        bad('asset version')
    used = set(j.get('extensionsUsed') or []) | set(j.get('extensionsRequired') or [])
    if used & NEEDS_DECODER:
        bad('needs a decoder: %s' % ', '.join(sorted(used & NEEDS_DECODER)))
    if set(j.get('extensionsRequired') or []) - OK_EXTENSIONS:
        bad('required extension')
    for kind in ('buffers', 'images'):
        for x in j.get(kind) or []:
            if not isinstance(x, dict) or 'uri' in x:
                bad('%s with a URI' % kind)
    for x in j.get('images') or []:
        if 'bufferView' not in x:
            bad('image outside the file')
    return True


def _curl_get(url, proxy=''):
    """GET with curl, as updater.Fetcher does, but no redirects: HTTPS to six.mics.dev only."""
    if not url.startswith(SIX_BASE):
        raise Refused('models3d_unknown')
    cmd = [updater.curl_path(), '-q', '-sS', '-f', '--proto', '=https', '--max-redirs', '0',
           '--connect-timeout', '10', '-m', str(TIMEOUT), '--max-filesize', str(MAX_BYTES),
           '-A', USER_AGENT, '-H', 'Accept: model/gltf-binary, application/octet-stream']
    if proxy:
        cmd += ['-x', proxy]
    cmd.append(url)
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=TIMEOUT + 15, creationflags=updater.NOWIN)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused('models3d_offline', str(e)[:160])
    if p.returncode == 63 or len(p.stdout) > MAX_BYTES:
        raise Refused('models3d_too_large')
    if p.returncode == 22:
        raise Refused('models3d_unknown', p.stderr.decode('utf-8', 'replace')[:160])
    if p.returncode != 0:
        raise Refused('models3d_offline', 'curl exit %d' % p.returncode)
    return p.stdout


def six_file(cfg, f, proxy='', get=None):
    """GET /api/models3d/file: one of GTA VI Explorer's files, fetched now, checked, never stored. get(url, proxy):
    the download (tests pass their own)."""
    if not settings(cfg)['six']:
        raise Refused('models3d_off')
    url = six_url(f)
    if not _INFLIGHT.acquire(timeout=60):
        raise Refused('models3d_offline', 'busy')
    try:
        data = (get or _curl_get)(url, proxy)
    finally:
        _INFLIGHT.release()
    if len(data) > MAX_BYTES:
        raise Refused('models3d_too_large')
    check_glb(data)
    return data


IMPORTMAP = re.compile(rb'<script type="importmap">(.*?)</script>', re.S)


def page_csp(html, cfg):
    """The page's one Content-Security-Policy (app.py sends it with every .html; View in 3D and the Teleport tab's map
    both live under it). Everything comes from this server. Scripts: the page's own files, three.js under ui/vendor/three,
    and the page's import map by its hash, no other inline script and no eval. Connections: this server and blob: (the
    viewer reads a model's own pictures as blobs), plus the Save Garage assets origin only while one is set. GTA VI
    Explorer is never listed: this server fetches its files (six_file). Styles allow inline style attributes (the page
    sets a few); pictures may be data: or blob: URLs. No workers, plugins, frames or other base."""
    import base64
    import hashlib
    hashes = ["'sha256-%s'" % base64.b64encode(hashlib.sha256(m.group(1)).digest()).decode()
              for m in IMPORTMAP.finditer(html)]
    connect = ["'self'", 'blob:']
    o = origin_of(settings(cfg)['assetsBase'])
    script = ["'self'"] + hashes
    if o:
        # the Save Garage assets: the page reads them itself. They are meshopt-compressed, decoded by plain JavaScript
        # (ui/vendor/meshoptimizer's reference decoder), so script-src stays as it is: no WebAssembly, no eval
        connect.append(o)
    return '; '.join([
        "default-src 'self'", 'script-src ' + ' '.join(script),
        "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob:", "font-src 'self'",
        'connect-src ' + ' '.join(connect), "media-src 'self'", "worker-src 'none'", "object-src 'none'", "base-uri 'none'",
        "form-action 'self'", "frame-ancestors 'none'"])
