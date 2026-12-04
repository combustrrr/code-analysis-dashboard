"""Download checksum-pinned scanner binaries into the isolated job directory."""
from __future__ import annotations

import hashlib
import io
import platform
import tarfile
import zipfile
from pathlib import Path

from scripts.code_analysis.network_access import open_url

CHECKMAKE_VERSION = '0.3.2'
CHECKMAKE_ASSETS = {
    ('Linux', 'x86_64'): (
        'linux.amd64', 'e2effb876913f3ee2caef0ba35f6202c5e8a3cd55a077d8d2b9ce2034257b6af'),
    ('Windows', 'x86_64'): (
        'windows.amd64.exe', '6adf4bde2dbfe8001ecf2918abfe02f7a57191568f1d185537eccd9c59625dca'),
}
MAX_RELEASE_BYTES = 20_000_000
DOTENV_VERSION = '4.0.0'
DOTENV_ASSETS = {
    ('Linux', 'x86_64'): (
        'dotenv-linter-linux-x86_64.tar.gz', '9e2f1f6eb88a71ac15ef209f78f5a68644db82f132d2677112b4f80ec2bd2127'),
    ('Windows', 'x86_64'): (
        'dotenv-linter-win-x64.zip', '771214659b86d2de5c8c5214e6d59484ceb0de8a87037d488ce37d6ca6f6cc1a'),
}


def release_platform() -> tuple[str, str]:
    machine = platform.machine().lower()
    return platform.system(), 'x86_64' if machine == 'amd64' else machine


def verified_release(repository: str, version: str, filename: str, checksum: str) -> bytes:
    url = f'https://github.com/{repository}/releases/download/v{version}/{filename}'
    with open_url(url, timeout=30, allowed_hosts={'github.com'}) as response:
        data = response.read(MAX_RELEASE_BYTES + 1)
    if len(data) > MAX_RELEASE_BYTES or hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError('Scanner release checksum or size validation failed')
    return data


def write_executable(directory: Path, filename: str, data: bytes) -> Path:
    if not data or len(data) > MAX_RELEASE_BYTES:
        raise ValueError('Scanner executable exceeds the release byte bound')
    executable = directory / filename
    executable.write_bytes(data)
    executable.chmod(0o700)
    return executable


def install_checkmake(directory: Path) -> Path:
    """Install the release's exact asset for the supported scanner runners."""
    asset = CHECKMAKE_ASSETS.get(release_platform())
    if not asset:
        raise RuntimeError('Checkmake release is unavailable for this runner architecture')
    suffix, checksum = asset
    filename = f'checkmake-v{CHECKMAKE_VERSION}.{suffix}'
    return write_executable(directory, filename, verified_release(
        'checkmake/checkmake', CHECKMAKE_VERSION, filename, checksum))


def install_dotenv_linter(directory: Path) -> Path:
    """Read only the executable member from the verified upstream archive."""
    asset = DOTENV_ASSETS.get(release_platform())
    if not asset:
        raise RuntimeError('dotenv-linter release is unavailable for this runner architecture')
    filename, checksum = asset
    data = verified_release('dotenv-linter/dotenv-linter', DOTENV_VERSION, filename, checksum)
    if filename.endswith('.zip'):
        binary = 'dotenv-linter.exe'
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            member, = (entry for entry in archive.infolist() if Path(entry.filename).name == binary
                       and not entry.is_dir())
            with archive.open(member) as stream:
                return write_executable(directory, binary, stream.read(MAX_RELEASE_BYTES + 1))
    binary = 'dotenv-linter'
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        member, = (entry for entry in archive if Path(entry.name).name == binary and entry.isfile())
        stream = archive.extractfile(member)
        if stream is None:
            raise ValueError('dotenv-linter release executable is missing')
        with stream:
            return write_executable(directory, binary, stream.read(MAX_RELEASE_BYTES + 1))
