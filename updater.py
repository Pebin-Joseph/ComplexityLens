"""Opt-in download of the official ComplexityLens Windows installer."""

from contextlib import contextmanager
import hashlib
import logging
import os
import json
import re
import subprocess
import threading
import time
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
from pathlib import Path

from app import InputError

VERSION = '2.0.11'
REPOSITORY = 'Pebin-Joseph/ComplexityLens'
SETUP = 'ComplexityLens-Setup-x64.exe'
MAX_SIZE = 512 * 1024 * 1024


@contextmanager
def open_github(url):
    try:
        response = urlopen(Request(url, headers={'User-Agent': 'ComplexityLens-Desktop'}), timeout=20)
    except OSError:
        # The packaged Python runtime can disagree with Windows about proxy or certificate settings.
        curl = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'curl.exe'
        if not curl.is_file():
            raise
        max_bytes = MAX_SIZE if url.endswith('.exe') else 1024 * 1024
        command = [str(curl), '-q', '--fail', '--silent', '--show-error', '--location',
                   '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '15',
                   '--max-time', '900' if url.endswith('.exe') else '30',
                   '--max-filesize', str(max_bytes), '--user-agent', 'ComplexityLens-Desktop', url]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as client:
            try:
                yield client.stdout
                client.stdout.close()
                if client.wait(timeout=5):
                    raise OSError('Windows HTTPS request failed')
            finally:
                if client.poll() is None:
                    client.kill()
    else:
        with response:
            yield response


def release_info():
    url = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
    with open_github(url) as response:
        release = json.loads(response.read(1024 * 1024))
    tag = release.get('tag_name', '')
    match = re.fullmatch(r'v(\d+)\.(\d+)\.(\d+)', tag)
    if not match or release.get('draft') or release.get('prerelease'):
        raise InputError('GitHub did not return a supported stable release.')
    version = tag[1:]
    if tuple(map(int, match.groups())) <= tuple(map(int, VERSION.split('.'))):
        return None
    url = f'https://github.com/{REPOSITORY}/releases/download/{tag}/{SETUP}'
    for asset in release.get('assets', []):
        if asset.get('name') == SETUP and asset.get('browser_download_url') == url:
            digest = asset.get('digest') or ''
            size = asset.get('size')
            if type(size) is int and 0 < size <= MAX_SIZE and re.fullmatch('sha256:[0-9a-f]{64}', digest):
                return dict(version=version, url=url, size=size, sha256=digest[7:])
    raise InputError('The release does not have a verifiable Windows setup.')


class Updater:
    def __init__(self, directory, close):
        self.directory = directory
        self.close = close
        self.lock = threading.Lock()

    def __call__(self, body):
        if not self.lock.acquire(blocking=False):
            raise InputError('An update check or download is already running.')
        try:
            release = release_info()
            if body['action'] == 'check_update':
                return dict(current=VERSION, available=release and release['version'],
                            size=release and release['size'])
            if not release or release['version'] != body.get('version'):
                raise InputError('The available version changed. Check for updates again.')
            self.download_and_launch(release)
            threading.Timer(1.0, self.close).start()
            return {'launched': True}
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            logging.warning('Update failed: %s', error)
            raise InputError('Could not download or verify the update. Please try again.') from error
        finally:
            self.lock.release()

    def download_and_launch(self, release):
        self.directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.directory, suffix='.exe', delete=False) as output:
            path = Path(output.name)
        try:
            digest = hashlib.sha256()
            received = 0
            deadline = time.monotonic() + 900
            with open_github(release['url']) as response, path.open('wb') as output:
                while chunk := response.read(256 * 1024):
                    received += len(chunk)
                    if received > release['size'] or time.monotonic() > deadline:
                        raise ValueError('Unexpected download size or duration')
                    digest.update(chunk)
                    output.write(chunk)
            if received != release['size'] or digest.hexdigest() != release['sha256']:
                raise ValueError('Installer does not match release metadata')
            subprocess.Popen([str(path)], cwd=self.directory)
        except Exception:
            path.unlink(missing_ok=True)
            raise
