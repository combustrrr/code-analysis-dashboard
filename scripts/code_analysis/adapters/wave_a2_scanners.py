"""Checksum-pinned, credentialless adapters for Wave A2 scanners."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from collections.abc import Mapping, Set as AbstractSet
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from xml.etree.ElementTree import ParseError
from xml.sax.saxutils import quoteattr

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.code_analysis.network_access import open_url
from scripts.code_analysis.process_access import required_executable

ROOT = Path(__file__).resolve().parents[3]
PINS = json.loads((ROOT / "config/code-analysis/wave-a2-pins.json").read_text(encoding="utf-8"))
MAX_NATIVE_BYTES = 20_000_000
MAX_DOWNLOAD_BYTES = 100_000_000
MAX_EXTRACTED_BYTES = 200_000_000
MAX_FINDINGS = 50_000
MAX_COMMAND_ARGUMENTS = 64
MAX_COMMAND_ARGUMENT_BYTES = 16_384
REVIEWED_EXECUTABLE_NAMES = frozenset({
    "bundle-audit", "bundle-audit.exe", "cppcheck", "cppcheck.exe", "gem", "gem.cmd",
    "make", "make.exe", "php", "php.exe", "rubocop", "rubocop.exe",
})
CHANNEL_TO_PIN = {
    "ext-phpstan": "phpstan",
    "ext-psalm": "psalm",
    "ext-composer-audit": "composer_audit",
    "ext-rubocop": "rubocop",
    "ext-bundler-audit": "bundler_audit",
    "ext-cppcheck": "cppcheck",
}
LANGUAGE_CHANNELS = {
    "language:php": {"ext-phpstan", "ext-psalm", "ext-composer-audit"},
    "language:ruby": {"ext-rubocop", "ext-bundler-audit"},
    "language:c-cpp": {"ext-cppcheck"},
}


def _line(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return 0
    try:
        return min(2_147_483_647, max(0, int(value)))
    except ValueError:
        return 0


def _finding(rule: object, file: object, start: object, end: object, message: object,
             severity: str, category: str, native_id: object | None = None) -> dict:
    start_line = _line(start)
    end_line = max(start_line, _line(end))
    value = {
        "rule_id": str(rule or "unknown")[:256],
        "file": str(file or "").replace("\\", "/")[:4096],
        "start_line": start_line,
        "end_line": end_line,
        "message": str(message or "Scanner diagnostic")[:2000],
        "severity": severity,
        "category": category,
    }
    if native_id:
        value["native_result_id"] = str(native_id)[:256]
    return value


def _severity(value: object, *, default: str = "MEDIUM") -> str:
    text = str(value or "").upper()
    aliases = {"ERROR": "HIGH", "WARNING": "MEDIUM", "CONVENTION": "LOW",
               "REFACTOR": "LOW", "STYLE": "LOW", "PERFORMANCE": "LOW",
               "PORTABILITY": "LOW", "INFORMATION": "INFO"}
    for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"):
        if level in text:
            return level
    return aliases.get(text, default)


def normalize_file(value: object, source: Path) -> str:
    """Convert scanner paths to safe checkout-relative POSIX paths."""
    text = str(value or "").replace("\\", "/")
    source_text = source.resolve().as_posix().rstrip("/") + "/"
    if text.startswith(source_text):
        text = text[len(source_text):]
    text = text.removeprefix("./")
    parts = PurePosixPath(text).parts
    if not text or text.startswith("/") or re.match(r"^[A-Za-z]:", text) or ".." in parts:
        raise ValueError("scanner returned a path outside the selected source")
    return PurePosixPath(text).as_posix()


def parse_phpstan(value: Mapping[str, object]) -> list[dict]:
    rows = []
    files = value.get("files", {})
    if not isinstance(files, Mapping):
        raise TypeError("PHPStan files must be an object")
    for file, detail in files.items():
        if not isinstance(detail, Mapping) or not isinstance(detail.get("messages", []), list):
            raise TypeError("PHPStan file diagnostics must be an array")
        for message in detail["messages"]:
            if not isinstance(message, Mapping):
                raise TypeError("PHPStan diagnostic must be an object")
            rows.append(_finding(message.get("identifier", "phpstan"), file,
                                 message.get("line", 0), message.get("line", 0),
                                 message.get("message", "PHPStan diagnostic"), "MEDIUM", "QUALITY"))
    return rows


def parse_psalm(value: object) -> list[dict]:
    if not isinstance(value, list):
        raise TypeError("Psalm output must be an array")
    rows = []
    for message in value:
        if not isinstance(message, Mapping):
            raise TypeError("Psalm diagnostic must be an object")
        rows.append(_finding(message.get("type", "psalm"), message.get("file_name", ""),
                             message.get("line_from", 0), message.get("line_to", 0),
                             message.get("message", "Psalm diagnostic"),
                             "LOW" if str(message.get("severity", "error")).lower() == "info" else "MEDIUM",
                             "QUALITY", message.get("shortcode")))
    return rows


def parse_composer_audit(value: Mapping[str, object]) -> list[dict]:
    rows = []
    advisories = value.get("advisories", {})
    if not isinstance(advisories, Mapping):
        raise TypeError("Composer advisories must be an object")
    for package, package_advisories in advisories.items():
        if not isinstance(package_advisories, list):
            raise TypeError("Composer package advisories must be an array")
        for advisory in package_advisories:
            if not isinstance(advisory, Mapping):
                raise TypeError("Composer advisory must be an object")
            identifier = advisory.get("advisoryId") or advisory.get("cve") or "composer-advisory"
            rows.append(_finding(identifier, "composer.lock", 1, 1,
                                 f"{advisory.get('title', 'Vulnerable Composer dependency')}: {package}",
                                 "HIGH", "DEPENDENCY", identifier))
    return rows


def parse_rubocop(value: Mapping[str, object]) -> list[dict]:
    rows = []
    files = value.get("files", [])
    if not isinstance(files, list):
        raise TypeError("RuboCop files must be an array")
    for file in files:
        if not isinstance(file, Mapping) or not isinstance(file.get("offenses", []), list):
            raise TypeError("RuboCop file diagnostics must be an array")
        for offense in file["offenses"]:
            if not isinstance(offense, Mapping):
                raise TypeError("RuboCop diagnostic must be an object")
            location = offense.get("location", {})
            if not isinstance(location, Mapping):
                raise TypeError("RuboCop location must be an object")
            cop = offense.get("cop_name", "RuboCop")
            rows.append(_finding(cop, file.get("path", ""), location.get("start_line", 0),
                                 location.get("last_line", location.get("start_line", 0)),
                                 offense.get("message", "RuboCop diagnostic"),
                                 _severity(offense.get("severity"), default="LOW"), "QUALITY", cop))
    return rows


def parse_bundler_audit(value: Mapping[str, object]) -> list[dict]:
    rows = []
    results = value.get("results", [])
    if not isinstance(results, list):
        raise TypeError("bundler-audit results must be an array")
    for result in results:
        if not isinstance(result, Mapping):
            raise TypeError("bundler-audit result must be an object")
        if result.get("type") == "unpatched_gem":
            advisory, gem = result.get("advisory", {}), result.get("gem", {})
            if not isinstance(advisory, Mapping) or not isinstance(gem, Mapping):
                raise TypeError("bundler-audit advisory must contain gem metadata")
            identifier = advisory.get("id") or advisory.get("cve") or advisory.get("ghsa") or "bundler-audit"
            rows.append(_finding(identifier, "Gemfile.lock", 1, 1,
                                 f"{advisory.get('title', 'Vulnerable Ruby dependency')}: {gem.get('name', 'gem')} {gem.get('version', '')}".strip(),
                                 _severity(advisory.get("criticality"), default="HIGH"),
                                 "DEPENDENCY", identifier))
        elif result.get("type") == "insecure_source":
            rows.append(_finding("bundler-audit:insecure-source", "Gemfile.lock", 1, 1,
                                 "Gemfile.lock resolves an insecure package source.",
                                 "HIGH", "DEPENDENCY"))
    return rows


def parse_cppcheck(text: str) -> list[dict]:
    root = ET.fromstring(text)
    rows = []
    for error in root.findall("./errors/error"):
        locations = error.findall("location")
        location = locations[0] if locations else None
        if location is None:
            continue
        identifier = error.get("id", "cppcheck")
        rows.append(_finding(identifier, location.get("file", ""), location.get("line", 0),
                             location.get("line", 0), error.get("msg", "cppcheck diagnostic"),
                             _severity(error.get("severity")), "SECURITY", error.get("cwe") or identifier))
    return rows


def _download(url: str, digest: str, limit: int = MAX_DOWNLOAD_BYTES) -> bytes:
    host = urlsplit(url).hostname
    if host not in {"github.com", "rubygems.org"}:
        raise ValueError("Pinned scanner artifact host is not reviewed")
    with open_url(url, timeout=60, allowed_hosts={host}) as response:
        data = response.read(limit + 1)
    if len(data) > limit or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Pinned scanner artifact failed its size or SHA-256 check")
    return data


def _regular_root_file(source: Path, name: str) -> bool:
    path = source / name
    return path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(source.resolve())


def _extract_tar(data: bytes, directory: Path) -> Path:
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive.getmembers():
            parts = PurePosixPath(member.name).parts
            if not parts or member.name.startswith("/") or ".." in parts or member.issym() or member.islnk():
                raise ValueError("Pinned scanner archive contains an unsafe member")
            destination = directory.joinpath(*parts)
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile() or member.size < 0:
                raise ValueError("Pinned scanner archive contains an unsupported member")
            total += member.size
            if total > MAX_EXTRACTED_BYTES:
                raise ValueError("Pinned scanner archive exceeds its extraction bound")
            source = archive.extractfile(member)
            if source is None:
                raise ValueError("Pinned scanner archive member is unreadable")
            payload = source.read(member.size + 1)
            if len(payload) != member.size:
                raise ValueError("Pinned scanner archive member size differs")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
            destination.chmod(member.mode & 0o777)
    roots = [path for path in directory.iterdir() if path.is_dir()]
    if len(roots) != 1:
        raise ValueError("Pinned scanner archive must contain one root directory")
    return roots[0]


def _reviewed_command(command: list[str] | tuple[str, ...], cwd: Path) -> tuple[tuple[str, ...], Path]:
    work = cwd.resolve(strict=True)
    if not work.is_dir() or not command or len(command) > MAX_COMMAND_ARGUMENTS:
        raise ValueError("scanner command or working directory is outside the reviewed bounds")
    argv = tuple(command)
    if any(not isinstance(value, str) or not value or "\x00" in value or "\r" in value or "\n" in value
           or len(value.encode("utf-8")) > MAX_COMMAND_ARGUMENT_BYTES for value in argv):
        raise ValueError("scanner command contains an invalid argument")
    executable = Path(argv[0])
    try:
        resolved = executable.resolve(strict=True)
    except OSError as error:
        raise ValueError("scanner executable does not exist") from error
    if not executable.is_absolute() or not resolved.is_file() or resolved.name.lower() not in REVIEWED_EXECUTABLE_NAMES:
        raise ValueError("scanner executable is not in the reviewed allowlist")
    return (str(resolved), *argv[1:]), work


def _run(command: list[str] | tuple[str, ...], cwd: Path,
         allowed: AbstractSet[int] = frozenset({0}), *, timeout: int = 900,
         environment: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    argv, work = _reviewed_command(command, cwd)
    extra = dict(environment or {})
    if set(extra) - {"GEM_HOME", "GEM_PATH"} or any(not isinstance(value, str) for value in extra.values()):
        raise ValueError("scanner environment contains an unreviewed override")
    completed = subprocess.run(  # NOSONAR -- argv is shell-free, bounded, absolute, and allowlisted above.
        argv, cwd=work, text=True, capture_output=True, timeout=timeout, check=False, shell=False,
        env={**os.environ, **extra},
    )
    size = len(completed.stdout.encode()) + len(completed.stderr.encode())
    if completed.returncode not in allowed or size > MAX_NATIVE_BYTES:
        raise RuntimeError(f"scanner exited with bounded status {completed.returncode}")
    return completed


def _phar(name: str, work: Path) -> Path:
    pin = PINS[name]
    path = work / f"{name}.phar"
    path.write_bytes(_download(pin["url"], pin["sha256"]))
    path.chmod(0o700)
    return path


def _install_gems(name: str, work: Path) -> tuple[Path, dict[str, str]]:
    pin = PINS[name]
    cache, home, binaries = work / f"{name}-gems", work / f"{name}-home", work / f"{name}-bin"
    cache.mkdir()
    home.mkdir()
    binaries.mkdir()
    gem = required_executable("gem")
    system_path = _run([gem, "env", "gempath"], work).stdout.strip()
    environment = {"GEM_HOME": str(home), "GEM_PATH": os.pathsep.join((str(home), system_path))}
    paths = []
    for item in pin["gems"]:
        path = cache / f"{item['name']}-{item['version']}.gem"
        path.write_bytes(_download(item["url"], item["sha256"], 10_000_000))
        paths.append(str(path))
    _run([gem, "install", "--local", "--ignore-dependencies", "--no-document",
          "--install-dir", str(home), "--bindir", str(binaries), *paths], work,
         timeout=1200, environment=environment)
    executable = binaries / ("rubocop" if name == "rubocop" else "bundle-audit")
    return executable, environment


def _scan(channel: str, source: Path, work: Path) -> tuple[list[dict], str]:
    pin = PINS[CHANNEL_TO_PIN[channel]]
    if channel == "ext-phpstan":
        php, phar = required_executable("php"), _phar("phpstan", work)
        config = work / "phpstan.neon"
        config.write_text("parameters:\n  level: 5\n", encoding="utf-8")
        completed = _run([php, str(phar), "analyse", "--configuration", str(config),
                          "--error-format=json", "--no-progress", "--no-ansi", "."], source, {0, 1})
        return parse_phpstan(json.loads(completed.stdout)), pin["version"]
    if channel == "ext-psalm":
        php, phar = required_executable("php"), _phar("psalm", work)
        config = work / "psalm.xml"
        config.write_text(
            "<?xml version=\"1.0\"?><psalm errorLevel=\"3\" resolveFromConfigFile=\"true\" "
            "xmlns=\"https://getpsalm.org/schema/config\"><projectFiles><directory name="
            f"{quoteattr(str(source))}/><ignoreFiles><directory name={quoteattr(str(source / 'vendor'))}/></ignoreFiles>"
            "</projectFiles></psalm>", encoding="utf-8")
        completed = _run([php, str(phar), "--config", str(config), "--output-format=json",
                          "--no-progress", "--no-cache", "--threads=1", "--show-info=true"], source, {0, 1, 2})
        return parse_psalm(json.loads(completed.stdout)), pin["version"]
    if channel == "ext-composer-audit":
        php, phar = required_executable("php"), _phar("composer_audit", work)
        completed = _run([php, str(phar), "audit", "--format=json", "--locked",
                          "--no-plugins", "--no-scripts", "--no-interaction", "--no-ansi"],
                         source, {0, 1})
        return parse_composer_audit(json.loads(completed.stdout)), pin["version"]
    if channel == "ext-rubocop":
        executable, environment = _install_gems("rubocop", work)
        config = work / "rubocop.yml"
        config.write_text("AllCops:\n  NewCops: enable\n  SuggestExtensions: false\n", encoding="utf-8")
        completed = _run([str(executable), "--config", str(config), "--format", "json",
                          "--force-exclusion", "--cache", "false", "."], source, {0, 1}, environment=environment)
        return parse_rubocop(json.loads(completed.stdout)), pin["version"]
    if channel == "ext-bundler-audit":
        executable, environment = _install_gems("bundler_audit", work)
        database = _extract_tar(_download(pin["advisory_db"]["url"], pin["advisory_db"]["sha256"],
                                          5_000_000), work / "advisory-db")
        completed = _run([str(executable), "check", "--database", str(database), "--format", "json"],
                          source, {0, 1}, environment=environment)
        return parse_bundler_audit(json.loads(completed.stdout)), pin["version"]
    if channel == "ext-cppcheck":
        code = _extract_tar(_download(pin["url"], pin["sha256"], 10_000_000), work / "cppcheck-source")
        make = required_executable("make")
        _run([make, "-j2", "MATCHCOMPILER=yes"], code, timeout=1200)
        executable = code / ("cppcheck.exe" if os.name == "nt" else "cppcheck")
        completed = _run([str(executable), "--xml", "--xml-version=2",
                          "--enable=warning,style,performance,portability", "--inconclusive", "."], source)
        return parse_cppcheck(completed.stderr), pin["version"]
    raise ValueError("Unknown Wave A2 channel")


def _applicability(channel: str, source: Path) -> str | None:
    if channel in LANGUAGE_CHANNELS["language:php"] and not any(
            path.is_file() and not path.is_symlink() for path in source.rglob("*.php")):
        return "No PHP source (.php) was found."
    if channel in LANGUAGE_CHANNELS["language:ruby"] and not any(
            path.is_file() and not path.is_symlink() for path in source.rglob("*.rb")):
        return "No Ruby source (.rb) was found."
    if channel in LANGUAGE_CHANNELS["language:c-cpp"] and not any(
            path.is_file() and not path.is_symlink()
            for suffix in ("*.c", "*.h", "*.cc", "*.cpp", "*.cxx", "*.hpp") for path in source.rglob(suffix)):
        return "No C or C++ source/header file was found."
    if channel == "ext-composer-audit" and not _regular_root_file(source, "composer.lock"):
        return "No composer.lock was found."
    if channel == "ext-bundler-audit" and not _regular_root_file(source, "Gemfile.lock"):
        return "No Gemfile.lock was found."
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    request_path = args.request.resolve(strict=True)
    source = args.source.resolve(strict=True)
    output = args.output.resolve()
    if not request_path.is_file() or not source.is_dir() or not output.parent.is_dir():
        raise ValueError("Wave A2 paths must identify an existing request, source, and output directory")
    request = json.loads(request_path.read_text(encoding="utf-8"))
    target, channel = request["target"], request["channel"]
    result = {"source_repository": target["source_repository"], "source_sha": target["head_sha"],
              "status": "OPERATIONAL_FAILURE", "reason": "Pinned scanner could not complete.",
              "findings": [], "native_artifacts": []}
    if channel not in CHANNEL_TO_PIN:
        raise ValueError("Unsupported Wave A2 channel")
    reason = _applicability(channel, source)
    if reason:
        result.update(status="NOT_APPLICABLE", reason=reason)
        output.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")
        return
    try:
        findings, version = _scan(channel, source, output.parent)
        if len(findings) > MAX_FINDINGS:
            raise ValueError("scanner findings exceed the bounded result limit")
        for row in findings:
            row["file"] = normalize_file(row.get("file"), source)
            row.update(tool_version=version, ruleset_version=version)
        native = output.parent / "native.json"
        native.write_text(json.dumps(findings, sort_keys=True), encoding="utf-8")
        if native.stat().st_size > MAX_NATIVE_BYTES:
            raise ValueError("sanitized native evidence exceeds its byte bound")
        result.update(status="COMPLETED",
                      reason="Pinned credentialless scanner completed; sanitized native evidence retained.",
                      findings=findings, native_artifacts=["native.json"], scanner_version=version)
    except (AttributeError, DefusedXmlException, json.JSONDecodeError, KeyError, OSError, ParseError,
            RuntimeError, subprocess.SubprocessError, TypeError, ValueError):
        pass
    output.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
