"""Download checksum-pinned scanner binaries into the isolated job directory."""
from __future__ import annotations

import hashlib
import platform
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


def install_checkmake(directory: Path) -> Path:
    """Install the release's exact asset for the supported scanner runners."""
    machine = platform.machine().lower()
    if machine == 'amd64':
        machine = 'x86_64'
    asset = CHECKMAKE_ASSETS.get((platform.system(), machine))
    if not asset:
        raise RuntimeError('Checkmake release is unavailable for this runner architecture')
    suffix, checksum = asset
    filename = f'checkmake-v{CHECKMAKE_VERSION}.{suffix}'
    url = f'https://github.com/checkmake/checkmake/releases/download/v{CHECKMAKE_VERSION}/{filename}'
    with open_url(url, timeout=30, allowed_hosts={'github.com'}) as response:
        data = response.read(MAX_RELEASE_BYTES + 1)
    if len(data) > MAX_RELEASE_BYTES or hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError('Checkmake release checksum or size validation failed')
    executable = directory / filename
    executable.write_bytes(data)
    executable.chmod(0o700)
    return executable
