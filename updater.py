"""Opt-in download of the official ComplexityLens Windows installer."""

from contextlib import contextmanager
import base64
import hashlib
import logging
import os
import json
import re
import subprocess
import sys
import threading
import time
from tempfile import NamedTemporaryFile
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from pathlib import Path

from app import InputError

VERSION = '2.0.12'
REPOSITORY = 'Pebin-Joseph/ComplexityLens'
SETUP = 'ComplexityLens-Setup-x64.exe'
MAX_SIZE = 512 * 1024 * 1024


@contextmanager
def open_github(url):
    try:
        response = urlopen(Request(url, headers={'User-Agent': 'ComplexityLens-Desktop'}), timeout=20)
    except HTTPError:
        raise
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


def release_version(tag):
    match = re.fullmatch(r'v(\d+)\.(\d+)\.(\d+)', tag)
    if not match:
        raise InputError('GitHub did not return a supported stable release.')
    return tag[1:] if tuple(map(int, match.groups())) > tuple(map(int, VERSION.split('.'))) else None


def setup_url(tag):
    return f'https://github.com/{REPOSITORY}/releases/download/{tag}/{SETUP}'


def api_release_info():
    with open_github(f'https://api.github.com/repos/{REPOSITORY}/releases/latest') as response:
        release = json.loads(response.read(1024 * 1024))
    if release.get('draft') or release.get('prerelease'):
        raise InputError('GitHub did not return a supported stable release.')
    tag = release.get('tag_name', '')
    version = release_version(tag)
    if version is None:
        return None
    url = setup_url(tag)
    for asset in release.get('assets', []):
        if asset.get('name') == SETUP and asset.get('browser_download_url') == url:
            digest = asset.get('digest') or ''
            size = asset.get('size')
            if type(size) is int and 0 < size <= MAX_SIZE and re.fullmatch('sha256:[0-9a-f]{64}', digest):
                return dict(version=version, url=url, size=size, sha256=digest[7:])
    raise InputError('The release does not have a verifiable Windows setup.')


class SetupDigest(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = set()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == 'clipboard-copy' and attributes.get('aria-label') == f'Copy to clipboard digest for {SETUP}':
            self.values.add(attributes.get('value', ''))


def github_headers(url, *args):
    curl = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'curl.exe'
    return subprocess.check_output(
        [str(curl), '-q', '--fail', '--silent', '--location', '--head',
         '--proto', '=https', '--proto-redir', '=https', '--max-time', '25', *args, url],
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=30, text=True,
        stderr=subprocess.DEVNULL)


def website_release_info():
    origin = f'https://github.com/{REPOSITORY}/releases'
    latest = github_headers(f'{origin}/latest', '--output', os.devnull,
                            '--write-out', '%{url_effective}').strip()
    prefix = f'{origin}/tag/'
    if not latest.startswith(prefix):
        raise InputError('Could not find the latest release on GitHub.')
    tag = latest[len(prefix):]
    version = release_version(tag)
    if version is None:
        return None
    details = SetupDigest()
    with open_github(f'{origin}/expanded_assets/{tag}') as response:
        details.feed(response.read(256 * 1024).decode('utf-8'))
    if len(details.values) != 1:
        raise InputError('GitHub did not provide a unique checksum for the Windows setup.')
    digest = next(iter(details.values))
    if not re.fullmatch('sha256:[0-9a-f]{64}', digest):
        raise InputError('GitHub did not provide a usable checksum for the Windows setup.')
    url = setup_url(tag)
    blocks = re.split(r'\n\s*\n', github_headers(url).strip())
    size_match = re.search(r'^Content-Length:\s*(\d+)\s*$', blocks[-1], flags=re.I | re.M)
    if not size_match or not 0 < int(size_match[1]) <= MAX_SIZE:
        raise InputError('GitHub did not provide a usable size for the Windows setup.')
    return dict(version=version, url=url, size=int(size_match[1]), sha256=digest[7:])


class Updater:
    def __init__(self, directory, close):
        self.directory = directory
        self.close = close
        self.lock = threading.Lock()
        self.api_retry_after = 0
        self.metadata_expires = 0
        self.metadata = None
        self.progress = {'phase': 'idle', 'received': 0, 'total': 0}

    def __call__(self, body):
        if body['action'] == 'update_progress':
            return self.progress.copy()
        if not self.lock.acquire(blocking=False):
            raise InputError('An update check or download is already running.')
        try:
            release = self.release_info()
            if body['action'] == 'check_update':
                return dict(current=VERSION, available=release and release['version'],
                            size=release and release['size'])
            if not release or release['version'] != body.get('version'):
                raise InputError('The available version changed. Check for updates again.')
            self.progress = {'phase': 'downloading', 'received': 0, 'total': release['size']}
            self.download_and_launch(release)
            self.progress = dict(self.progress, phase='installing')
            threading.Timer(1.0, self.close).start()
            return {'launched': True}
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.progress = dict(self.progress, phase='failed')
            logging.warning('Update failed: %s', error)
            raise InputError('Could not download or verify the update. Please try again.') from error
        finally:
            self.lock.release()

    def release_info(self):
        now = time.time()
        if now < self.metadata_expires:
            return self.metadata
        if now >= self.api_retry_after:
            try:
                self.metadata = api_release_info()
            except HTTPError as error:
                if error.code not in (403, 429):
                    raise
                retry = error.headers.get('Retry-After', '')
                reset = error.headers.get('X-RateLimit-Reset', '')
                self.api_retry_after = max(now + (int(retry) if retry.isdecimal() else 60),
                                           int(reset) if reset.isdecimal() else 0)
            except (OSError, ValueError, subprocess.SubprocessError):
                self.api_retry_after = now + 60
            else:
                self.metadata_expires = now + 90
                return self.metadata
        self.metadata = website_release_info()
        self.metadata_expires = now + 90
        return self.metadata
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
                    self.progress = dict(self.progress, received=received)
                    digest.update(chunk)
                    output.write(chunk)
            if received != release['size'] or digest.hexdigest() != release['sha256']:
                raise ValueError('Installer does not match release metadata')
            self.install_and_restart(path)
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def install_and_restart(self, installer):
        """Hand off the silent install to a process that survives the app closing."""
        powershell = (Path(os.environ.get('SystemRoot', r'C:\Windows')) /
                      'System32/WindowsPowerShell/v1.0/powershell.exe')

        def literal(value):
            return "'" + str(value).replace("'", "''") + "'"

        exe = Path(sys.executable)
        profile = self.directory.parent
        restart_args = subprocess.list2cmdline(['--data-dir', str(profile)])
        outcome = literal(profile / 'update-result.json')
        script = f"""
$ErrorActionPreference = 'Stop'
$parent = Get-Process -Id {os.getpid()} -ErrorAction SilentlyContinue
if ($parent -and !$parent.WaitForExit(45000)) {{
    ConvertTo-Json -InputObject @{{ok=$false; message='Close ComplexityLens and try the update again.'}} -Compress |
        Set-Content -LiteralPath {outcome} -Encoding UTF8
    exit 1
}}
try {{
    $setup = Start-Process -FilePath {literal(installer)} -ArgumentList '/S' -WindowStyle Hidden -Wait -PassThru
    if ($setup.ExitCode -ne 0) {{ throw "Setup exited with code $($setup.ExitCode)." }}
    $result = @{{ok=$true; message='ComplexityLens updated successfully.'}}
}} catch {{
    $result = @{{ok=$false; message="Update setup failed. $($_.Exception.Message)"}}
}}
$result | ConvertTo-Json -Compress | Set-Content -LiteralPath {outcome} -Encoding UTF8
Remove-Item -LiteralPath {literal(installer)} -ErrorAction SilentlyContinue
$env:PYINSTALLER_RESET_ENVIRONMENT = '1'
Start-Process -FilePath {literal(exe)} -ArgumentList {literal(restart_args)} -WorkingDirectory {literal(exe.parent)}
"""
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        subprocess.Popen([str(powershell), '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                         creationflags=subprocess.CREATE_NO_WINDOW)
