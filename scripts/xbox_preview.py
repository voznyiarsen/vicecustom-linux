"""Windows desktop preview for the Xbox branch. GPL-3.0; see LICENSE and NOTICE."""
import os
from pathlib import Path
import runpy
import secrets
import socket
import sys
import threading


ROOT = Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parents[1])
sys.dont_write_bytecode = True
for part in ('engine', 'engine/workers', 'vendor'):
    sys.path.insert(0, str(ROOT / part))


def main():
    # Existing PlayStation workers run through the packaged interpreter too.
    if len(sys.argv) >= 3 and sys.argv[1] == '--mod':
        name = sys.argv[2]
        sys.argv = [name] + sys.argv[3:]
        runpy.run_module(name, run_name='__main__', alter_sys=True)
        return
    import webview
    for stream in ('stdout', 'stderr'):
        if getattr(sys, stream) is None:
            setattr(sys, stream, open(os.devnull, 'w', encoding='utf-8'))
    with socket.socket() as port:
        port.bind(('127.0.0.1', 0))
        chosen = port.getsockname()[1]
    data = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'XboxCloudPreview'
    os.environ.update(SAVEGARAGE_DATA=str(data), SAVEGARAGE_DESKTOP='1', SAVEGARAGE_NO_BROWSER='1',
                      SAVEGARAGE_TOKEN=secrets.token_urlsafe(32), SAVEGARAGE_PORT=str(chosen),
                      SAVEGARAGE_HOST='127.0.0.1', SAVEGARAGE_ALLOW='127.0.0.0/8')
    import app
    app.UPDATER.auto = False
    class PreviewHandler(app.H):
        def do_POST(self):
            if self.path.startswith('/api/update/'):
                return self._send(409, {'error': 'update_unavailable'})
            return super().do_POST()
    server = app.ThreadingHTTPServer(('127.0.0.1', chosen), PreviewHandler)
    app.SRV['s'] = server
    app.DATA.mkdir(parents=True, exist_ok=True)
    app.load_signin()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{chosen}/?sg_token={app.TOKEN}'
    webview.create_window('Xbox Cloud Preview — modified Save Garage', url, width=1420, height=980,
                          min_size=(960, 680), background_color='#100f27')
    try:
        webview.start(private_mode=False, storage_path=str(data / 'webview'))
    finally:
        if app._XBOX_CLOUD is not None:
            app._XBOX_CLOUD.close()
        app.kill_proc()
        app.cleanup_session_pairings()
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
