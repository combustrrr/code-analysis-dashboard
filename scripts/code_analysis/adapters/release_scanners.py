"""Download checksum-pinned scanner binaries into the isolated job directory."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import platform
import tarfile
import time
import zipfile
from pathlib import Path
from urllib.error import URLError

from scripts.code_analysis.network_access import open_url

CHECKMAKE_VERSION = '0.3.2'
CONFTEST_VERSION = '0.71.1'
CONFTEST_ASSETS = {
    ('Linux', 'x86_64'): (
        'conftest_0.71.1_Linux_x86_64.tar.gz', 'c3f6b2a753bd56e377a1e51a95ae3e057f926f2e9139f7d5b5dfbbaf810f7985'),
    ('Windows', 'x86_64'): (
        'conftest_0.71.1_Windows_x86_64.zip', '34d623334b5e7ed4465bf62a4cb3b092684859cd3d224bbd390925a0852b922a'),
}
GIT_SECRETS_REVISION = '7d6b970cbd3c216353cb22b383b70c150140662e'
GIT_SECRETS_BLOB = 'e46ba8ce963d71debc669043dc8662e286f66362'
GIT_SECRETS_DIGEST = '775e3f0d2f2f8e4b5922115f1235f7369805de76f4efc69cb674bcba5590d0fa'
CHECKMAKE_ASSETS = {
    ('Linux', 'x86_64'): (
        'linux.amd64', 'e2effb876913f3ee2caef0ba35f6202c5e8a3cd55a077d8d2b9ce2034257b6af'),
    ('Windows', 'x86_64'): (
        'windows.amd64.exe', '6adf4bde2dbfe8001ecf2918abfe02f7a57191568f1d185537eccd9c59625dca'),
}
MAX_RELEASE_BYTES = 20_000_000
MAX_EXECUTABLE_BYTES = 60_000_000
NOSEY_PARKER_VERSION = '0.24.0'
NOSEY_PARKER_ASSETS = {
    ('Linux', 'x86_64'): (
        'noseyparker-v0.24.0-x86_64-unknown-linux-musl.tar.gz',
        '013b06f1f29271150585cb35d2a150929871126f51715744714ad5843179f57c'),
}
POUTINE_VERSION = '1.1.6'
PMD_VERSION = '7.30.0'
KTLINT_VERSION = '1.8.0'
DETEKT_VERSION = '1.23.8'
KOTLIN_JARS = {
    'ext-ktlint': ('com/pinterest/ktlint/ktlint-cli', 'ktlint-cli', KTLINT_VERSION,
                   '369ad2b789f95a011f807e1fcb690ccef80bd7cd014fd139e73ae82dcc0baeab'),
    'ext-detekt': ('io/gitlab/arturbosch/detekt/detekt-cli', 'detekt-cli', DETEKT_VERSION,
                   '3afe89a11120303c73c9bdda3d8fe558dd9070a6937d27819ddc04b275381245'),
}
KOTLIN_MAVEN_REPOSITORIES = (
    ('https://repo.maven.apache.org/maven2', 'repo.maven.apache.org'),
    ('https://repo1.maven.org/maven2', 'repo1.maven.org'),
)
KOTLIN_GITHUB_RELEASES = {
    # ktlint's release launcher is the Maven fat JAR with a fixed shell
    # preamble. The full release and normalized JAR are independently pinned.
    'ext-ktlint': (
        'ktlint/ktlint', '1.8.0', 'ktlint',
        'a3fd620207d5c40da6ca789b95e7f823c54e854b7fade7f613e91096a3706d75',
        776, '369ad2b789f95a011f807e1fcb690ccef80bd7cd014fd139e73ae82dcc0baeab',
    ),
    'ext-detekt': (
        'detekt/detekt', 'v1.23.8', 'detekt-cli-1.23.8-all.jar',
        '2ce2ff952e150baf28a29cda70a363b0340b3e81a55f43e51ec5edffc3d066c1',
        0, '2ce2ff952e150baf28a29cda70a363b0340b3e81a55f43e51ec5edffc3d066c1',
    ),
}
PMD_DIGEST = '14fbf34dbcb51e895e27c33898cd6d7e9d028b1cc22ae23a5e8b100f7538446e'
FRIZBEE_VERSION = '0.1.12'
SYFT_VERSION = '1.57.2'
GRYPE_VERSION = '0.122.1'
GRYPE_ASSETS = {
    ('Linux', 'x86_64'): ('grype_0.122.1_linux_amd64.tar.gz',
                          'f1ba7e2917ee1395618de20a98da0aa7c0fb1788927797651047c50502a37538'),
    ('Windows', 'x86_64'): ('grype_0.122.1_windows_amd64.zip',
                            '24e19d6378782d2da343b80c632e342bcdd3bd1bf44e415a0ff81cf85ce1043a'),
}
TFLINT_VERSION = '0.66.0'
TFSEC_VERSION = '1.28.14'
TFSEC_ASSETS = {
    ('Linux', 'x86_64'): ('tfsec-linux-amd64',
                          'a32d0799bbefababaa4fcd814da9f4d251cd932789590b99d1d5fcb89ace6f68'),
    ('Windows', 'x86_64'): ('tfsec-windows-amd64.exe',
                            'c177de9da7f75965fdd7b7785ad7d668dfec36b28e6f6b5d62c84a4dfa6374b5'),
}
TFLINT_ASSETS = {
    ('Linux', 'x86_64'): ('tflint_linux_amd64.zip',
                          '22be11cadc25cd02401e94c0ccc91aa63467debb8485c2a755d98f4c0a9d1e2e'),
    ('Windows', 'x86_64'): ('tflint_windows_amd64.zip',
                            'e3acd1d89c735ce6e09108c9277f26076ebeb385c1f77a73c1cbf1826ed626a7'),
}
SYFT_ASSETS = {
    ('Linux', 'x86_64'): ('syft_1.57.2_linux_amd64.tar.gz',
                          'ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b'),
    ('Windows', 'x86_64'): ('syft_1.57.2_windows_amd64.zip',
                            '0a10e03ffd124c304fd7e7491262dba2e5f68eb12378b106d7525146675b2e3a'),
}
FRIZBEE_ASSETS = {
    ('Linux', 'x86_64'): ('frizbee_0.1.12_linux_amd64.tar.gz',
                          'feb47270e00843f96caf7b8790a51990eeef70199bc16fd0d3b1718d0f0994e6'),
    ('Windows', 'x86_64'): ('frizbee_0.1.12_windows_amd64.zip',
                            '31725a30acaf660429a42d562e5269bc1fbe04be0c1a2aaf75e2e606f5ac1b98'),
}
POUTINE_ASSETS = {
    ('Linux', 'x86_64'): (
        'poutine_Linux_x86_64.tar.gz', 'abde716599a65608b023a69ed9316e5f083a7bca48612151c2720835883757ea'),
}
VACUUM_VERSION = '0.43.0'
VACUUM_ASSETS = {
    ('Linux', 'x86_64'): (
        'vacuum_0.43.0_linux_x86_64.tar.gz', 'dda7f381ad4429b0a788b888e646989554246c0116e93b7cf577b1ed1e8864c5'),
    ('Windows', 'x86_64'): (
        'vacuum_0.43.0_windows_x86_64.tar.gz', '75fc30b50ef3e0e2e2b6e888587cd322ea8aba3959e5e3387a1db613e2411b61'),
}
DOTENV_VERSION = '4.0.0'
DOTENV_ASSETS = {
    ('Linux', 'x86_64'): (
        'dotenv-linter-linux-x86_64.tar.gz', '9e2f1f6eb88a71ac15ef209f78f5a68644db82f132d2677112b4f80ec2bd2127'),
    ('Windows', 'x86_64'): (
        'dotenv-linter-win-x64.zip', '771214659b86d2de5c8c5214e6d59484ceb0de8a87037d488ce37d6ca6f6cc1a'),
}
EDITORCONFIG_VERSION = '4.0.2'
EDITORCONFIG_ASSETS = {
    ('Linux', 'x86_64'): (
        'editorconfig-checker-linux-amd64.tar.gz', '44efaef3ed14c6ab52eb87481d78e5e5c204796dccf26e2f4598a61ba17f8003'),
    ('Windows', 'x86_64'): (
        'editorconfig-checker-windows-amd64.zip', '857f8f74dfc259d73dac93573e37cf3ce01150787d7b139bf839549cc6b5beb9'),
}
VALE_VERSION = '3.29.0'
VALE_ASSETS = {
    ('Linux', 'x86_64'): (
        'vale_3.29.0_Linux_64-bit.tar.gz', '00356ae1bacd1160aa415664f3ed0d34ce9ef5319c61d31123a97366ea1a2f64'),
    ('Windows', 'x86_64'): (
        'vale_3.29.0_Windows_64-bit.zip', '5977efcb833248b69c870759c74d368cdaf8845103ac59b986cad1467affc1a0'),
}
LYCHEE_VERSION = '0.24.2'
LYCHEE_ASSETS = {
    ('Linux', 'x86_64'): (
        'lychee-x86_64-unknown-linux-gnu.tar.gz', '1f4e0ef7f6554a6ed33dd7ac144fb2e1bbed98598e7af973042fc5cd43951c9a'),
    ('Windows', 'x86_64'): (
        'lychee-x86_64-pc-windows-msvc.zip', '32975d1493ee1a975d6bb41e4fb56fe419cb442ded628bb772ba2e614acfacad'),
}
KUBE_LINTER_VERSION = '0.8.3'
KUBE_LINTER_ASSETS = {
    ('Linux', 'x86_64'): (
        'kube-linter-linux.tar.gz', '1a6d8419b11971372971fdbc22682b684ebfb7cf1c39591662d1b6ca736c41df'),
    ('Windows', 'x86_64'): (
        'kube-linter-windows.tar.gz', '27132f8505d156e3877c6235970f567f47bedf11102f79fd6780d4ab536f6525'),
}
PLUTO_VERSION = '5.24.6'
PLUTO_ASSETS = {
    ('Linux', 'x86_64'): (
        'pluto_5.24.6_linux_amd64.tar.gz', 'e0c9517bb6fd3c7d5062432e538593195c7f73a477736a5f48760f171cc4b78e'),
    ('Windows', 'x86_64'): (
        'pluto_5.24.6_windows_amd64.tar.gz', '31198fd4873be04ec44d55e0973455a57c47126df84869c66bbc3484a7562df2'),
}
KUBE_SCORE_VERSION = '1.20.0'
KUBE_SCORE_ASSETS = {
    ('Linux', 'x86_64'): (
        'kube-score_1.20.0_linux_amd64.tar.gz', 'ff777b4b3f45905b2d22c69e93c57a7a170e61529a79d54e59cb95cca4bc2a55'),
    ('Windows', 'x86_64'): (
        'kube-score_1.20.0_windows_amd64.tar.gz', '21524bac56fc7309bd822af31d52e8c329874adba6135dc68db2a5c55db1a63e'),
}
POLARIS_VERSION = '10.2.7'
TALISMAN_VERSION = '1.37.0'
TALISMAN_ASSETS = {
    ('Linux', 'x86_64'): (
        'talisman_linux_amd64', '8e0ae8bb7b160bf10c4fa1448beb04a32a35e63505b3dddff74a092bccaaa7e4'),
    ('Windows', 'x86_64'): (
        'talisman_windows_amd64.exe', '64b4f61fadd254f0bf32b5411e678564a8f201bd61a811105e286495df644be1'),
}
POLARIS_ASSETS = {
    ('Linux', 'x86_64'): (
        'polaris_10.2.7_linux_amd64.tar.gz', 'ff861fcadb56563dbe7524835384bb4c5813c913ffa3fbe081e4fd1b6037fe81'),
    ('Windows', 'x86_64'): (
        'polaris_10.2.7_windows_amd64.tar.gz', '61b05d1c5c3be48f9e73fda52f7beaddb4d23f9f9aa11e877d6ffd281d95700c'),
}


def release_platform() -> tuple[str, str]:
    machine = platform.machine().lower()
    return platform.system(), 'x86_64' if machine == 'amd64' else machine


def verified_release(repository: str, tag: str, filename: str, checksum: str, *,
                     max_bytes: int = MAX_RELEASE_BYTES) -> bytes:
    url = f'https://github.com/{repository}/releases/download/{tag}/{filename}'
    with open_url(url, timeout=30, allowed_hosts={'github.com'}) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes or hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError('Scanner release checksum or size validation failed')
    return data


def write_executable(directory: Path, filename: str, data: bytes, *,
                     max_bytes: int = MAX_EXECUTABLE_BYTES) -> Path:
    if not data or len(data) > max_bytes:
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
        'checkmake/checkmake', f'v{CHECKMAKE_VERSION}', filename, checksum))


def install_git_secrets(directory: Path) -> Path:
    host = 'raw.githubusercontent.com'
    url = f'https://{host}/awslabs/git-secrets/{GIT_SECRETS_REVISION}/git-secrets'
    try:
        with open_url(url, timeout=12, allowed_hosts={host}) as response:
            data = response.read(48_001)
    except (URLError, TimeoutError, ConnectionError):
        api_host = 'api.github.com'
        blob_url = f'https://{api_host}/repos/awslabs/git-secrets/git/blobs/{GIT_SECRETS_BLOB}'
        with open_url(blob_url, timeout=12, allowed_hosts={api_host}) as response:
            blob = json.loads(response.read(70_001))
        if blob.get('sha') != GIT_SECRETS_BLOB or blob.get('encoding') != 'base64':
            raise ValueError('git-secrets GitHub blob identity differs from the pinned script')
        data = base64.b64decode(''.join(blob['content'].split()), validate=True)
    if len(data) > 48_000 or hashlib.sha256(data).hexdigest() != GIT_SECRETS_DIGEST:
        raise ValueError('git-secrets script checksum or size validation failed')
    return write_executable(directory, 'git-secrets', data)


def install_archived_release(directory: Path, repository: str, tag: str,
                             executable: str, assets: dict[tuple[str, str], tuple[str, str]], *,
                             max_archive_bytes: int = MAX_RELEASE_BYTES,
                             max_executable_bytes: int = MAX_EXECUTABLE_BYTES) -> Path:
    """Read only the executable member from a verified upstream archive."""
    runner = release_platform()
    asset = assets.get(runner)
    if not asset:
        raise RuntimeError('Scanner release is unavailable for this runner architecture')
    filename, checksum = asset
    data = verified_release(repository, tag, filename, checksum, max_bytes=max_archive_bytes)
    binary = executable + '.exe' if runner[0] == 'Windows' else executable
    if filename.endswith('.zip'):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            member, = (entry for entry in archive.infolist() if Path(entry.filename).name == binary
                       and not entry.is_dir())
            with archive.open(member) as stream:
                return write_executable(directory, binary, stream.read(max_executable_bytes + 1),
                                        max_bytes=max_executable_bytes)
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        member, = (entry for entry in archive if Path(entry.name).name == binary and entry.isfile())
        stream = archive.extractfile(member)
        if stream is None:
            raise ValueError('Scanner release executable is missing')
        with stream:
            return write_executable(directory, binary, stream.read(max_executable_bytes + 1),
                                    max_bytes=max_executable_bytes)


def install_conftest(directory: Path) -> Path:
    return install_archived_release(directory, 'open-policy-agent/conftest', f'v{CONFTEST_VERSION}',
                                    'conftest', CONFTEST_ASSETS, max_archive_bytes=25_000_000,
                                    max_executable_bytes=80_000_000)


def install_nosey_parker(directory: Path) -> Path:
    return install_archived_release(directory, 'praetorian-inc/noseyparker', f'v{NOSEY_PARKER_VERSION}',
                                    'noseyparker', NOSEY_PARKER_ASSETS)


def install_poutine(directory: Path) -> Path:
    return install_archived_release(directory, 'boostsecurityio/poutine', f'v{POUTINE_VERSION}',
                                    'poutine', POUTINE_ASSETS)


def install_frizbee(directory: Path) -> Path:
    return install_archived_release(directory, 'stacklok/frizbee', f'v{FRIZBEE_VERSION}',
                                    'frizbee', FRIZBEE_ASSETS)


def install_syft(directory: Path) -> Path:
    return install_archived_release(directory, 'anchore/syft', f'v{SYFT_VERSION}', 'syft', SYFT_ASSETS,
                                    max_archive_bytes=40_000_000, max_executable_bytes=120_000_000)


def install_grype(directory: Path) -> Path:
    return install_archived_release(directory, 'anchore/grype', f'v{GRYPE_VERSION}', 'grype', GRYPE_ASSETS,
                                    max_archive_bytes=40_000_000, max_executable_bytes=120_000_000)


def install_tflint(directory: Path) -> Path:
    return install_archived_release(directory, 'terraform-linters/tflint', f'v{TFLINT_VERSION}',
                                    'tflint', TFLINT_ASSETS)


def install_tfsec(directory: Path) -> Path:
    asset = TFSEC_ASSETS.get(release_platform())
    if not asset:
        raise RuntimeError('tfsec release is unavailable for this runner architecture')
    filename, checksum = asset
    data = verified_release('aquasecurity/tfsec', f'v{TFSEC_VERSION}', filename, checksum, max_bytes=80_000_000)
    return write_executable(directory, filename, data, max_bytes=80_000_000)


def install_kotlin_scanner(directory: Path, channel: str) -> tuple[Path, str]:
    coordinate, artifact, version, digest = KOTLIN_JARS[channel]
    (release_repository, release_tag, release_filename, release_digest,
     release_prefix_bytes, normalized_release_digest) = KOTLIN_GITHUB_RELEASES[channel]
    filename = f'{artifact}-{version}-all.jar'
    limit = 80_000_000
    allowed_content_digests = {digest, normalized_release_digest}
    cache_directory = os.environ.get('SCANNER_BENCHMARK_KOTLIN_CACHE')
    cache = Path(cache_directory) / filename if cache_directory else None
    cached = cache is not None and cache.is_file()
    if cache is not None and cached:
        with cache.open('rb') as stream:
            content = stream.read(limit + 1)
    else:
        content = b''
        unavailable: OSError | None = None
        for repository, host in KOTLIN_MAVEN_REPOSITORIES:
            url = f'{repository}/{coordinate}/{version}/{filename}'
            for attempt in range(2):
                try:
                    with open_url(url, timeout=60, allowed_hosts={host}) as response:
                        candidate = response.read(limit + 1)
                    if len(candidate) <= limit and hashlib.sha256(candidate).hexdigest() == digest:
                        content = candidate
                        break
                except OSError as error:
                    unavailable = error
                    time.sleep(0.5 * (attempt + 1))
            if content:
                break
        if not content:
            try:
                release = verified_release(
                    release_repository,
                    release_tag,
                    release_filename,
                    release_digest,
                    max_bytes=limit + release_prefix_bytes,
                )
                content = release[release_prefix_bytes:]
            except OSError as error:
                unavailable = error
        if not content and unavailable is not None:
            raise unavailable
    if (len(content) > limit
            or hashlib.sha256(content).hexdigest() not in allowed_content_digests):
        raise ValueError('Kotlin scanner archive checksum or size validation failed')
    if cache is not None:
        if not cached:
            cache.write_bytes(content)
        # The benchmark cache outlives each isolated fixture execution. Use the
        # already verified JAR in place instead of duplicating another 70-80 MB
        # into every per-run output directory on space-constrained CI runners.
        return cache, version
    jar = directory / filename
    jar.write_bytes(content)
    return jar, version


def install_pmd(directory: Path) -> Path:
    filename = f'pmd-dist-{PMD_VERSION}-bin.zip'
    bundle = verified_release('pmd/pmd', f'pmd_releases/{PMD_VERSION}', filename, PMD_DIGEST,
                              max_bytes=145_000_000)
    library = directory / 'pmd-library'
    library.mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        jars = {Path(entry.filename).name: entry for entry in archive.infolist()
                if not entry.is_dir() and Path(entry.filename).parent.name == 'lib'
                and entry.filename.endswith('.jar')}
        if (f'pmd-cli-{PMD_VERSION}.jar' not in jars or len(jars) > 180
                or sum(entry.file_size for entry in jars.values()) > 185_000_000):
            raise ValueError('PMD archive does not contain the bounded runtime library')
        for name, entry in jars.items():
            (library / name).write_bytes(archive.read(entry))
    return library


def install_vacuum(directory: Path) -> Path:
    return install_archived_release(directory, 'daveshanley/vacuum', f'v{VACUUM_VERSION}',
                                    'vacuum', VACUUM_ASSETS, max_archive_bytes=26_000_000,
                                    max_executable_bytes=90_000_000)


def install_dotenv_linter(directory: Path) -> Path:
    return install_archived_release(directory, 'dotenv-linter/dotenv-linter',
                                    f'v{DOTENV_VERSION}', 'dotenv-linter', DOTENV_ASSETS)


def install_editorconfig_checker(directory: Path) -> Path:
    return install_archived_release(directory, 'editorconfig-checker/editorconfig-checker',
                                    f'v{EDITORCONFIG_VERSION}', 'editorconfig-checker', EDITORCONFIG_ASSETS)


def install_vale(directory: Path) -> Path:
    return install_archived_release(directory, 'vale-cli/vale', f'v{VALE_VERSION}', 'vale', VALE_ASSETS)


def install_lychee(directory: Path) -> Path:
    return install_archived_release(directory, 'lycheeverse/lychee', f'lychee-v{LYCHEE_VERSION}',
                                    'lychee', LYCHEE_ASSETS)


def install_kube_linter(directory: Path) -> Path:
    return install_archived_release(directory, 'stackrox/kube-linter', f'v{KUBE_LINTER_VERSION}',
                                    'kube-linter', KUBE_LINTER_ASSETS)


def install_pluto(directory: Path) -> Path:
    return install_archived_release(directory, 'FairwindsOps/pluto', f'v{PLUTO_VERSION}',
                                    'pluto', PLUTO_ASSETS)


def install_kube_score(directory: Path) -> Path:
    return install_archived_release(directory, 'zegl/kube-score', f'v{KUBE_SCORE_VERSION}',
                                    'kube-score', KUBE_SCORE_ASSETS)


def install_polaris(directory: Path) -> Path:
    return install_archived_release(directory, 'FairwindsOps/polaris', f'v{POLARIS_VERSION}',
                                    'polaris', POLARIS_ASSETS)


def install_talisman(directory: Path) -> Path:
    asset = TALISMAN_ASSETS.get(release_platform())
    if not asset:
        raise RuntimeError('Talisman release is unavailable for this runner architecture')
    filename, digest = asset
    return write_executable(directory, filename, verified_release(
        'thoughtworks/talisman', f'v{TALISMAN_VERSION}', filename, digest))
