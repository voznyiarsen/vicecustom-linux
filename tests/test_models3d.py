"""View in 3D (engine/models3d.py, ui/viewer3d.js): which addresses the engine and the page may ever reach for a model,
what a model file must be before it is shown, the setting, and the page's Content-Security-Policy.

- GTA VI Explorer's files are fetched by the engine, one at a time, only for a file name engine/models3ddata.py lists
  (never free text), only while the setting is on, and are checked before the page gets them; nothing is written.
- A model must be a glTF 2.0 binary with every buffer and image inside it and no extension that needs a decoder.
- The page's policy lets scripts come from the server and its import map only, and connections go to the server,
  blob: and, while it is set, the Save Garage assets origin alone (never six.mics.dev: the engine fetches those).
- three.js is vendored unmodified (the npm three@0.170.0 files, by hash), and so is meshoptimizer's plain-JavaScript
  reference decoder (npm meshoptimizer@1.3.0), which reads the Save Garage assets' EXT_meshopt_compression without
  WASM or a worker.
- The Save Garage assets are https://savegarage.dev/assets3d/ unless the player sets another address or "" (off)."""
import base64
import email.message
import hashlib
import io
import json
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app  # noqa: E402
import garagedata  # noqa: E402
import garmentdata  # noqa: E402
import models3d as M  # noqa: E402
import models3ddata as D  # noqa: E402
import money  # noqa: E402

# sha256 of the files of the npm tarball three@0.170.0 (integrity sha512-FQK+LEpYc0fBD+J8g6oSEyyNzjp+Q7Ks1C568WWaoM
# RLW+TkNNWmenWeGgJjV105Gd+p/2ql1ZcjYvNiPZBhuQ==), as vendored in ui/vendor/three
THREE = {
    'LICENSE': '4c40a1ef62450b857c3b2aaf294936304cd552d965fbcd9d32d4c5bcf4ba4454',
    'build/three.module.min.js': '08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7',
    'examples/jsm/controls/OrbitControls.js': '80efaadea4f8a636a65fb0bd08bfef62f3d93a0bb94e2e7500f23176c5c07f4e',
    'examples/jsm/environments/RoomEnvironment.js': '85869bdd22f7cf0b22e68dcefe6cb710480af0f5c901a76f7a7764fd07fc8014',
    'examples/jsm/lines/LineMaterial.js': '4a58808a6e3a48f2a98eb2a410022ae648f801eaae89d457fcd662b077a7cf27',
    'examples/jsm/lines/LineSegments2.js': '9dcce823f86d7f00c4faa8c80ea3833fa86bf4957f394a1f64f3b126f6eea661',
    'examples/jsm/lines/LineSegmentsGeometry.js': '213a12e0e1ea878495d4998817cb83b1945441f19194267dba108c3a9e8f31ac',
    'examples/jsm/loaders/GLTFLoader.js': '45139faddd5aaf48ed2d62203d976e5cbd703db1a592de40527f9f6cf58abd44',
    'examples/jsm/utils/BufferGeometryUtils.js': 'c25b7930e570e9ec56173cd3b866ec8d2e10016630db3937efb439daf1cedbf6',
}
MESHOPT = {
    'LICENSE.md': 'f03037ca7bad1e3eb7f4a63fa6084a8baabd5ba30d3c239a9a7f35705d873e26',
    'meshopt_decoder_reference.js': '207f64595be3d5d0c0d728a981673c3fee8b4d9e671341831d556485d96de8dc',
}


def glb(j, bin_bytes=b''):
    """A glTF binary with this JSON (and a BIN chunk when given)."""
    js = json.dumps(j).encode()
    js += b' ' * ((4 - len(js) % 4) % 4)
    out = struct.pack('<II', len(js), 0x4E4F534A) + js
    if bin_bytes:
        bin_bytes += b'\0' * ((4 - len(bin_bytes) % 4) % 4)
        out += struct.pack('<II', len(bin_bytes), 0x004E4942) + bin_bytes
    return b'glTF' + struct.pack('<II', 2, 12 + len(out)) + out


GOOD = glb({'asset': {'version': '2.0'}, 'extensionsUsed': ['EXT_texture_webp'], 'extensionsRequired': ['EXT_texture_webp'],
            'buffers': [{'byteLength': 4}], 'bufferViews': [{'buffer': 0, 'byteLength': 4}],
            'images': [{'bufferView': 0, 'mimeType': 'image/webp'}]}, b'abcd')


def request(method, path, body=None):
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    raw = json.dumps(body).encode() if body is not None else b''
    if body is not None:
        h.headers['Content-Type'] = 'application/json'
        h.headers['Content-Length'] = str(len(raw))
    h.rfile, h.wfile = io.BytesIO(raw), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, out = h.wfile.getvalue().partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    return int(lines[0].split()[1]), dict(x.split(': ', 1) for x in lines[1:] if ': ' in x), out


class Data(unittest.TestCase):
    def test_every_file_name_matches_the_pattern(self):
        self.assertTrue(M.SIX_FILES)
        for f in M.SIX_FILES:
            self.assertRegex(f, M.FILE)
            self.assertNotIn('/', f)

    def test_garments_are_the_drawables_garmentdata_links_to(self):
        links = set(garmentdata.LINKS.values())
        for d, (f, size) in D.GARMENTS.items():
            self.assertIn(d, links)
            self.assertIn(d, f)
            self.assertGreater(size, 0)

    def test_vehicles_are_models_of_the_same_hash(self):
        ours = {'%08x' % r[1]: r[0] for r in garagedata.MODELS}
        for h, (f, size, page) in D.VEHICLES.items():
            self.assertIn(h, ours)
            stem = re.match(r'^(?:vehicles|airsea)_[0-9a-f]{4,8}_([a-z0-9_]+)_mid\.glb', f)
            self.assertIsNotNone(stem, f)
            self.assertEqual('%08x' % money.joaat(stem.group(1)), h, f)
            self.assertTrue(page == '' or re.match(r'^/vehicles/[a-z0-9-]+$', page), page)
        self.assertEqual(D.VEHICLES['1044926f'][0], 'vehicles_0054_tempesta_mid.glb?v=hq3')


class Addresses(unittest.TestCase):
    def test_only_listed_files_are_fetched_from_six(self):
        f = D.VEHICLES['1044926f'][0]
        self.assertEqual(M.six_url(f), 'https://six.mics.dev/explorer/assets/glb/' + f)
        for bad in ('', '../x.glb', 'https://evil.example/x.glb', 'vehicles_0054_tempesta_mid.glb', f + '#',
                    'clothing_0000_nope.glb', None, 3):
            with self.assertRaises(M.Refused) as e:
                M.six_url(bad)
            self.assertEqual(e.exception.code, 'models3d_unknown')

    def test_the_download_is_refused_when_off_and_checked_when_on(self):
        f = next(iter(D.GARMENTS.values()))[0]
        asked = []
        get = lambda url, proxy: asked.append((url, proxy)) or GOOD
        with self.assertRaises(M.Refused) as e:
            M.six_file({'models3d': {'six': False}}, f, get=get)
        self.assertEqual((e.exception.code, asked), ('models3d_off', []))
        self.assertEqual(M.six_file({}, f, proxy='http://p:1', get=get), GOOD)
        self.assertEqual(asked, [('https://six.mics.dev/explorer/assets/glb/' + f, 'http://p:1')])
        with self.assertRaises(M.Refused) as e:
            M.six_file({}, f, get=lambda url, proxy: b'<html>not a model</html>')
        self.assertEqual(e.exception.code, 'models3d_bad')

    def test_curl_never_follows_redirects_or_leaves_https(self):
        import inspect
        src = inspect.getsource(M._curl_get)
        self.assertIn("'--max-redirs', '0'", src)
        self.assertIn("'--proto', '=https'", src)
        self.assertNotIn("'-L'", src)
        with self.assertRaises(M.Refused):
            M._curl_get('https://example.com/x.glb')

    def test_assets_address(self):
        self.assertEqual(M.clean_base(''), '')
        self.assertEqual(M.clean_base('https://savegarage.dev/web3d'), 'https://savegarage.dev/web3d/')
        self.assertEqual(M.clean_base('http://127.0.0.1:8907/web3d/'), 'http://127.0.0.1:8907/web3d/')
        for bad in ('http://savegarage.dev/web3d/', 'https://u:p@savegarage.dev/', 'https://savegarage.dev/?x=1',
                    'https://savegarage.dev/#a', 'javascript:alert(1)', 'https://savegarage.dev/a b/', 'ftp://x/', 7):
            with self.assertRaises(ValueError):
                M.clean_base(bad)
        self.assertEqual(M.settings({'models3d': {'assetsBase': 'http://evil/'}})['assetsBase'], '')
        self.assertEqual(M.settings({})['assetsBase'], 'https://savegarage.dev/assets3d/')
        self.assertEqual(M.settings({'models3d': {'assetsBase': ''}})['assetsBase'], '')


class Checks(unittest.TestCase):
    def test_a_self_contained_model_passes(self):
        self.assertTrue(M.check_glb(GOOD))

    def test_refused_models(self):
        cases = {
            'external image': {'asset': {'version': '2.0'}, 'images': [{'uri': 'https://example.com/a.png'}]},
            'data image': {'asset': {'version': '2.0'}, 'images': [{'uri': 'data:image/png;base64,AAAA'}]},
            'external buffer': {'asset': {'version': '2.0'}, 'buffers': [{'uri': 'model.bin', 'byteLength': 4}]},
            'draco': {'asset': {'version': '2.0'}, 'extensionsUsed': ['KHR_draco_mesh_compression']},
            'meshopt': {'asset': {'version': '2.0'}, 'extensionsUsed': ['EXT_meshopt_compression']},
            'basis': {'asset': {'version': '2.0'}, 'extensionsUsed': ['KHR_texture_basisu']},
            'unknown required': {'asset': {'version': '2.0'}, 'extensionsRequired': ['EXT_something']},
            'glTF 1': {'asset': {'version': '1.0'}},
        }
        for why, j in cases.items():
            with self.assertRaises(M.Refused, msg=why):
                M.check_glb(glb(j))
        for raw in (b'', b'glTF', GOOD[:-4], b'GLTF' + GOOD[4:]):
            with self.assertRaises(M.Refused):
                M.check_glb(raw)

    def test_the_page_runs_the_same_check(self):
        js = (ROOT / 'ui' / 'viewer3d.js').read_text('utf-8')
        for ext in M.NEEDS_DECODER:
            self.assertIn("'%s'" % ext, js)
        # the one decoder the page bundles: meshopt, the plain-JavaScript one (no WASM, so the CSP stays as it is)
        self.assertIn("const DECODED = new Set(['EXT_meshopt_compression'])", js)
        self.assertIn("from './vendor/meshoptimizer/meshopt_decoder_reference.js'", js)
        self.assertNotIn('WebAssembly', (ROOT / 'ui' / 'vendor' / 'meshoptimizer' / 'meshopt_decoder_reference.js').read_text('utf-8'))
        self.assertIn("setURLModifier(u => (/^(blob|data):/.test(u) ? u : 'data:,'))", js)
        self.assertIn("'uri' in x", js)


class Endpoints(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(app.CFG)
        self.saved = []
        self._save = app.save_config

        def fake_save(remove=(), **changes):
            self.saved.append((tuple(remove), changes))
            app.CFG.update(changes)
            for k in remove:
                app.CFG.pop(k, None)
        app.save_config = fake_save

    def tearDown(self):
        app.save_config = self._save
        app.CFG.clear()
        app.CFG.update(self.cfg)

    def test_index(self):
        status, headers, body = request('GET', '/api/models3d')
        j = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual((j['six']['on'], j['six']['origin'], j['assets']['base']), (True, 'https://six.mics.dev', M.DEFAULT_ASSETS))
        self.assertEqual(len(j['six']['vehicles']), len(D.VEHICLES))

    def test_file_endpoint(self):
        f = next(iter(D.GARMENTS.values()))[0]
        real = M._curl_get
        M._curl_get = lambda url, proxy='': GOOD
        try:
            status, headers, body = request('GET', '/api/models3d/file?f=' + f.replace('?', '%3F'))
            self.assertEqual((status, headers['Content-Type'], body), (200, 'model/gltf-binary', GOOD))
            self.assertEqual(headers['Cache-Control'], 'private, max-age=604800')
            self.assertEqual(request('GET', '/api/models3d/file?f=https://evil.example/x.glb')[0], 404)
            app.CFG['models3d'] = {'six': False}
            self.assertEqual(request('GET', '/api/models3d/file?f=' + f.replace('?', '%3F'))[0], 403)
        finally:
            M._curl_get = real

    def test_settings(self):
        status, _, body = request('POST', '/api/models3d/settings', {'six': False})
        self.assertEqual((status, json.loads(body)), (200, {'six': False, 'assetsBase': M.DEFAULT_ASSETS}))
        status, _, body = request('POST', '/api/models3d/settings', {'assetsBase': 'https://savegarage.dev/web3d'})
        self.assertEqual(json.loads(body), {'six': False, 'assetsBase': 'https://savegarage.dev/web3d/'})
        self.assertEqual(request('POST', '/api/models3d/settings', {'assetsBase': 'http://evil.example/'})[0], 400)
        self.assertEqual(request('POST', '/api/models3d/settings', {'six': 'no'})[0], 400)
        request('POST', '/api/models3d/settings', {'six': True, 'assetsBase': ''})
        self.assertEqual(app.CFG['models3d'], {'six': True, 'assetsBase': ''})   # off is kept
        request('POST', '/api/models3d/settings', {'assetsBase': None})
        self.assertNotIn('models3d', app.CFG)                 # the defaults leave nothing in config.json

    def test_page_policy(self):
        status, headers, body = request('GET', '/')
        csp = headers['Content-Security-Policy']
        m = re.search(rb'<script type="importmap">(.*?)</script>', body, re.S)
        self.assertIsNotNone(m)
        digest = base64.b64encode(hashlib.sha256(m.group(1)).digest()).decode()
        parts = dict(p.split(' ', 1) for p in csp.split('; '))
        self.assertEqual(parts['script-src'], "'self' 'sha256-%s'" % digest)
        self.assertEqual(parts['connect-src'], "'self' blob: https://savegarage.dev")   # the default assets
        self.assertNotIn('six.mics.dev', csp)
        app.CFG['models3d'] = {'assetsBase': ''}
        csp = request('GET', '/')[1]['Content-Security-Policy']
        self.assertEqual(dict(p.split(' ', 1) for p in csp.split('; '))['connect-src'], "'self' blob:")
        self.assertNotIn('unsafe-eval', csp)
        app.CFG['models3d'] = {'assetsBase': 'https://savegarage.dev/web3d/'}
        csp = request('GET', '/')[1]['Content-Security-Policy']
        self.assertEqual(dict(p.split(' ', 1) for p in csp.split('; '))['connect-src'], "'self' blob: https://savegarage.dev")
        self.assertEqual(request('GET', '/app.js')[1].get('Content-Security-Policy'), None)

    def test_no_inline_handlers_in_the_page(self):
        for f in ('app.js', 'index.html', 'i18n.js'):
            self.assertIsNone(re.search(r'\son(?:click|submit|load|error|input|change)="', (ROOT / 'ui' / f).read_text('utf-8')), f)


class Vendored(unittest.TestCase):
    def test_three_is_the_npm_release_unmodified(self):
        base = ROOT / 'ui' / 'vendor' / 'three'
        got = {str(p.relative_to(base)): hashlib.sha256(p.read_bytes()).hexdigest() for p in base.rglob('*') if p.is_file()}
        self.assertEqual(got, THREE)

    def test_meshopt_decoder_is_the_npm_release_unmodified(self):
        base = ROOT / 'ui' / 'vendor' / 'meshoptimizer'
        got = {str(p.relative_to(base)): hashlib.sha256(p.read_bytes()).hexdigest() for p in base.rglob('*') if p.is_file()}
        self.assertEqual(got, MESHOPT)
        self.assertIn('MIT License', (base / 'LICENSE.md').read_text('utf-8'))

    def test_the_import_map_points_at_it(self):
        html = (ROOT / 'ui' / 'index.html').read_text('utf-8')
        imports = json.loads(re.search(r'<script type="importmap">(.*?)</script>', html, re.S).group(1))['imports']
        self.assertTrue((ROOT / 'ui' / imports['three']).is_file())
        self.assertTrue((ROOT / 'ui' / imports['three/addons/'] / 'loaders' / 'GLTFLoader.js').is_file())


if __name__ == '__main__':
    unittest.main()
