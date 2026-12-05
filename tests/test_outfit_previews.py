"""Outfit previews: local user-supplied outfit screenshots (/api/outfit-art) and UI preview wiring."""
import email.message
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine/ on the path)
import app

ROOT = Path(__file__).resolve().parents[1]


def get_raw(path):
    """Issue a local GET against app.H without starting a socket."""
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
    h.requestline = f'GET {path} HTTP/1.1'
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
    h.do_GET()
    head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
    status = int(head.split()[1])
    ctype = ''
    for line in head.decode('latin-1').splitlines()[1:]:
        if line.lower().startswith('content-type:'):
            ctype = line.split(':', 1)[1].strip()
    return status, ctype, body


class OutfitArtEndpoint(unittest.TestCase):
    def test_empty_when_folders_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui_dir = Path(tmp) / 'ui'
            data_dir = Path(tmp) / 'data'
            with patch.object(app, 'UI', ui_dir), patch.object(app, 'DATA', data_dir):
                status, _, body = get_raw('/api/outfit-art')
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body), {'items': {}})

    def test_scans_ui_and_data_with_priority_and_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui_dir = Path(tmp) / 'ui'
            data_dir = Path(tmp) / 'data'
            ui_out = ui_dir / 'art' / 'outfits'
            user_out = data_dir / 'outfit-art'
            ui_out.mkdir(parents=True)
            user_out.mkdir(parents=True)

            # ui/art/outfits: .webp beats .png for same stem; non-images and empty files ignored
            (ui_out / 'l-9c0b9d3b.png').write_bytes(b'\x89PNG\r\n\x1a\n123')
            (ui_out / 'l-9c0b9d3b.webp').write_bytes(b'RIFF\x00\x00\x00\x00WEBP')
            (ui_out / 'jason-police.jpg').write_bytes(b'\xff\xd8\xff\xe0jpg')
            (ui_out / 'empty.png').write_bytes(b'')
            (ui_out / 'readme.txt').write_text('ignore me', encoding='utf-8')
            (ui_out / 'vector.svg').write_text('<svg/>', encoding='utf-8')

            # <DATA>/outfit-art overrides ui/art/outfits for same stem and adds custom slot art
            (user_out / 'jason-police.png').write_bytes(b'\x89PNG\r\n\x1a\nuser')
            (user_out / 'lucia-slot-1.webp').write_bytes(b'RIFF\x00\x00\x00\x00WEBPuser')

            with patch.object(app, 'UI', ui_dir), patch.object(app, 'DATA', data_dir):
                status, _, body = get_raw('/api/outfit-art')
                self.assertEqual(status, 200)
                items = json.loads(body)['items']
                self.assertEqual(set(items), {'l-9c0b9d3b', 'jason-police', 'lucia-slot-1'})
                self.assertTrue(items['l-9c0b9d3b'].startswith('art/outfits/l-9c0b9d3b.webp?m='))
                self.assertTrue(items['jason-police'].startswith('/api/outfit-art/jason-police.png?m='))
                self.assertTrue(items['lucia-slot-1'].startswith('/api/outfit-art/lucia-slot-1.webp?m='))

                # Serve valid user image with correct MIME type
                st2, ct2, raw2 = get_raw('/api/outfit-art/lucia-slot-1.webp')
                self.assertEqual(st2, 200)
                self.assertEqual(ct2, 'image/webp')
                self.assertEqual(raw2, b'RIFF\x00\x00\x00\x00WEBPuser')

                st3, ct3, raw3 = get_raw('/api/outfit-art/jason-police.png')
                self.assertEqual(st3, 200)
                self.assertEqual(ct3, 'image/png')
                self.assertEqual(raw3, b'\x89PNG\r\n\x1a\nuser')

    def test_traversal_and_invalid_names_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / 'data'
            user_out = data_dir / 'outfit-art'
            user_out.mkdir(parents=True)
            (data_dir / 'secret.png').write_bytes(b'\x89PNG\r\n\x1a\nsecret')
            (user_out / 'notes.txt').write_text('no', encoding='utf-8')
            with patch.object(app, 'DATA', data_dir):
                for bad in ('../secret.png', '..%2Fsecret.png', 'notes.txt', '.hidden.png', 'missing.webp'):
                    status, _, _ = get_raw('/api/outfit-art/' + bad)
                    self.assertEqual(status, 404, bad)


class PreviewUiHooks(unittest.TestCase):
    def test_ui_symbols_and_wiring(self):
        html = (ROOT / 'ui' / 'index.html').read_text('utf-8')
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        self.assertIn('id="i-eye"', html)
        self.assertIn('id="i-image"', html)
        for token in ('/api/garments', '/api/outfit-art', 'outfitPreviewHtml', 'wdDollSvg', 'data-act="of-preview"', 'data-act="of-art-refresh"'):
            self.assertIn(token, js)
        for cls in ('.opv-studio', '.wd-3d-link', '.of-art-tip', '.lightbox--outfit'):
            self.assertIn(cls, css)


if __name__ == '__main__':
    unittest.main()
