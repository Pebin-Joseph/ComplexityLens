"""ComplexityLens for Windows."""

import argparse
import ctypes
import json
import logging
import os
import sys
import threading
import winreg
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile

import webview

from app import Handler, InputError, MAX_BYTES, ROOT, configure_server
from updater import Updater


def webview2_installed():
    client = r'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, client, 0, winreg.KEY_READ | view) as key:
                    version, _ = winreg.QueryValueEx(key, 'pv')
                    if version and version != '0.0.0.0':
                        return True
            except OSError:
                continue
    return False


class Workspace:
    """Store the latest editor draft in the current Windows user's app data."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()

    def __call__(self, body):
        if body.get('action') in ('check_update', 'install_update', 'update_progress'):
            if not hasattr(self, 'updater'):
                raise InputError('Updates are available in the Windows setup build.')
            return self.updater(body)
        with self.lock:
            action = body.get('action')
            if action in ('read_layout', 'write_layout'):
                path = self.path.with_name('layout.json')
                if action == 'read_layout':
                    return self.read(path)
                tab, compact = body.get('tab'), body.get('compact')
                if tab not in ('evidence', 'findings', 'models', 'features') or type(compact) is not bool:
                    raise InputError('Invalid layout preferences.')
                self.write(path, {'tab': tab, 'compact': compact})
                return {}
            if action == 'read_update_result':
                path = self.path.with_name('update-result.json')
                try:
                    return json.loads(path.read_text(encoding='utf-8-sig'))
                except (FileNotFoundError, ValueError):
                    return {}
                finally:
                    path.unlink(missing_ok=True)
            if action == 'read':
                return self.read(self.path)
            code, name = body.get('source'), body.get('name')
            if not (isinstance(code, str) and len(code.encode('utf-8')) <= MAX_BYTES
                    and isinstance(name, str) and 0 < len(name) <= 512):
                raise InputError('Draft is outside the supported editor size.')
            self.write(self.path, {'source': code, 'name': name})
            return {}

    @staticmethod
    def read(path):
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (FileNotFoundError, ValueError):
            return {}

    @staticmethod
    def write(path, value):
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                delete=False) as handle:
            temporary = Path(handle.name)
        try:
            temporary.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, help='Store settings and the editor draft in this folder.')
    parser.add_argument('--verify-model', action='store_true', help='Run a packaged model smoke test and exit.')
    args = parser.parse_args()
    if args.verify_model:
        from app import Lab
        result = Lab(ROOT / 'models').analyze('def size(values):\n    return len(values)')
        return 0 if result['classroom']['label'] == 'O(1)' else 1
    if not webview2_installed():
        raise RuntimeError('Install Microsoft Edge WebView2 Runtime, then reopen ComplexityLens.')

    data = (args.data_dir or Path(os.environ['LOCALAPPDATA']) / 'ComplexityLens').resolve()
    data.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=data / 'desktop.log', encoding='utf-8', level=logging.WARNING)
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        configure_server(server, ROOT / 'models')
        server.workspace = Workspace(data / 'draft.json')
        threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True).start()
        try:
            url = f'http://127.0.0.1:{server.server_port}/'
            webview.settings['ALLOW_DOWNLOADS'] = True
            webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
            window = webview.create_window('ComplexityLens', url, width=1380, height=920,
                                  min_size=(720, 480), background_color='#f4f3f8',
                                  text_select=True)
            if getattr(sys, 'frozen', False):
                server.workspace.updater = Updater(data / 'updates', window.destroy)
            webview.start(gui='edgechromium', private_mode=False, storage_path=str(data / 'WebView'))
        finally:
            server.shutdown()
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        logging.exception('ComplexityLens could not start')
        ctypes.windll.user32.MessageBoxW(None, str(error), 'ComplexityLens', 0x10)
        sys.exit(1)
