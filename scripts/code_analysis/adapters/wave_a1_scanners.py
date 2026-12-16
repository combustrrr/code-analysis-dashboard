"""Checksum-pinned, credentialless adapters for Wave A1 scanners."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from collections.abc import Set as AbstractSet
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.code_analysis.network_access import open_url
from scripts.code_analysis.process_access import required_executable

ROOT = Path(__file__).resolve().parents[3]
PINS = json.loads((ROOT / "config/code-analysis/wave-a1-pins.json").read_text(encoding="utf-8"))
MAX_NATIVE_BYTES = 20_000_000
MAX_FINDINGS = 50_000
MAX_COMMAND_ARGUMENTS = 64
MAX_COMMAND_ARGUMENT_BYTES = 16_384
REVIEWED_EXECUTABLE_NAMES = frozenset({
    "cargo", "cargo-audit", "cargo-audit.exe", "cargo.exe", "docker", "docker.exe",
    "go", "go.exe", "gosec", "gosec.exe", "rustup", "rustup.exe", "staticcheck",
    "staticcheck.exe", "whispers", "whispers.exe",
})
CHANNEL_TO_PIN = {
    "ext-credential-digger": "credential_digger", "ext-whispers": "whispers",
    "ext-clippy": "clippy", "ext-cargo-audit": "cargo_audit",
    "ext-staticcheck": "staticcheck", "ext-gosec": "gosec", "ext-govulncheck": "govulncheck",
}


def _finding(rule: str, file: str, line: int, message: str, severity: str = "MEDIUM",
             category: str = "QUALITY", native_id: str | None = None) -> dict:
    value = {"rule_id": str(rule or "unknown")[:256], "file": str(file).replace("\\", "/")[:4096],
             "start_line": max(0, int(line or 0)), "end_line": max(0, int(line or 0)),
             "message": str(message)[:2000], "severity": severity, "category": category}
    if native_id:
        value["native_result_id"] = str(native_id)[:256]
    return value


def _severity(value: object) -> str:
    text = str(value or "").upper()
    return next((level for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO") if level in text), "MEDIUM")


def normalize_file(value: object, source: Path) -> str:
    """Convert scanner paths to safe checkout-relative POSIX paths."""
    text = str(value or "").replace("\\", "/")
    container_prefix = "/source/"
    if text.startswith(container_prefix):
        text = text[len(container_prefix):]
    else:
        source_text = source.resolve().as_posix().rstrip("/") + "/"
        if text.startswith(source_text):
            text = text[len(source_text):]
    text = text.removeprefix("./")
    parts = Path(text).as_posix().split("/")
    if not text or text.startswith("/") or ":" in text or ".." in parts:
        raise ValueError("scanner returned a path outside the selected source")
    return text


def parse_staticcheck(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        value = json.loads(line)
        loc = value.get("location", {})
        rows.append(_finding(value.get("code", "staticcheck"), loc.get("file", ""), loc.get("line", 0),
                             value.get("message", "Staticcheck diagnostic"), "MEDIUM", "QUALITY"))
    return rows


def parse_gosec(value: dict) -> list[dict]:
    rows = []
    for issue in value.get("Issues", []):
        rows.append(_finding(issue.get("rule_id", "gosec"), issue.get("file", ""), issue.get("line", 0),
                             issue.get("details", "gosec security diagnostic"), _severity(issue.get("severity")),
                             "SECURITY", issue.get("cwe", {}).get("id")))
    return rows


def parse_clippy(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        value = json.loads(line)
        message = value.get("message") if value.get("reason") == "compiler-message" else None
        if not isinstance(message, dict) or message.get("level") not in {"warning", "error"}:
            continue
        spans = [span for span in message.get("spans", []) if span.get("is_primary")]
        if not spans:
            continue
        span = spans[0]
        code = message.get("code") or {}
        rows.append(_finding(code.get("code", "clippy"), span.get("file_name", ""), span.get("line_start", 0),
                             message.get("message", "Clippy diagnostic"),
                             "HIGH" if message.get("level") == "error" else "LOW", "QUALITY"))
    return rows


def parse_cargo_audit(value: dict) -> list[dict]:
    rows = []
    vulnerabilities = value.get("vulnerabilities", {}).get("list", [])
    for item in vulnerabilities:
        advisory, package = item.get("advisory", {}), item.get("package", {})
        message = f"{advisory.get('title', 'Vulnerable Rust dependency')}: {package.get('name', 'package')} {package.get('version', '')}".strip()
        rows.append(_finding(advisory.get("id", "cargo-audit"), "Cargo.lock", 1, message,
                             "HIGH", "DEPENDENCY", advisory.get("id")))
    return rows


def parse_govulncheck(text: str) -> list[dict]:
    advisories: dict[str, dict] = {}
    rows = []
    for line in text.splitlines():
        value = json.loads(line)
        if isinstance(value.get("osv"), dict):
            advisories[str(value["osv"].get("id"))] = value["osv"]
        finding = value.get("finding")
        if not isinstance(finding, dict):
            continue
        traces = finding.get("trace") or []
        position_value = next((row.get("position") for row in traces if isinstance(row, dict) and row.get("position")), {})
        position = position_value if isinstance(position_value, dict) else {}
        osv = str(finding.get("osv", "govulncheck"))
        summary = advisories.get(osv, {}).get("summary") or f"Reachable Go vulnerability {osv}"
        rows.append(_finding(osv, position.get("filename", "go.mod"), position.get("line", 1),
                             summary, "HIGH", "DEPENDENCY", osv))
    return rows


def parse_whispers(text: str) -> list[dict]:
    rows = []
    stripped = text.strip()
    if not stripped:
        raise ValueError("Whispers returned no JSON evidence")
    try:
        document = json.loads(stripped)
        values = document if isinstance(document, list) else [document]
    except json.JSONDecodeError:
        values = [json.loads(line) for line in text.splitlines() if line.strip()]
    for value in values:
        if not isinstance(value, dict):
            raise ValueError("Whispers returned a non-object finding")
        rows.append(_finding("whispers:" + re.sub(r"[^a-z0-9]+", "-", str(value.get("message", "secret")).lower()).strip("-"),
                             value.get("file", ""), value.get("line", 0), "Potential secret detected; value withheld.",
                             _severity(value.get("severity")), "SECRET"))
    return rows


def parse_credential_digger(value: list[dict]) -> list[dict]:
    return [_finding(row.get("rule_id", "credential-digger"), row.get("file", ""), row.get("line", 0),
                     "Potential secret detected; value withheld.", "HIGH", "SECRET") for row in value]


def _asset_key() -> str:
    system = platform.system().lower()
    machine = "x86_64" if platform.machine().lower() in {"amd64", "x86_64"} else platform.machine().lower()
    return f"{system}_{machine}"


def _download(url: str, digest: str, limit: int = 80_000_000, hosts: set[str] | None = None) -> bytes:
    with open_url(url, timeout=60, allowed_hosts=hosts or {"github.com"}) as response:
        data = response.read(limit + 1)
    if len(data) > limit or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Pinned scanner artifact failed its size or SHA-256 check")
    return data


def _release_binary(name: str, repository: str, executable: str, directory: Path) -> Path:
    pin, key = PINS[name], _asset_key()
    asset = pin.get(key)
    if not asset:
        raise RuntimeError(f"{name} has no pinned asset for {key}")
    url = f"https://github.com/{repository}/releases/download/{pin['tag']}/{asset['asset']}"
    data = _download(url, asset["sha256"])
    binary = executable + (".exe" if platform.system() == "Windows" else "")
    if asset["asset"].endswith(".zip"):
        archive = zipfile.ZipFile(io.BytesIO(data))
        member, = (row for row in archive.infolist() if Path(row.filename).name == binary and not row.is_dir())
        payload = archive.read(member)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            member, = (row for row in archive if Path(row.name).name == binary and row.isfile())
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("Pinned scanner archive is missing its executable")
            payload = stream.read(120_000_001)
    if not payload or len(payload) > 120_000_000:
        raise ValueError("Pinned scanner executable exceeds its bound")
    path = directory / binary
    path.write_bytes(payload)
    path.chmod(0o700)
    return path


def _reviewed_command(command: list[str] | tuple[str, ...], cwd: Path) -> tuple[tuple[str, ...], Path]:
    """Fail closed unless a bounded argv targets a reviewed absolute executable."""
    work = cwd.resolve(strict=True)
    if not work.is_dir() or not command or len(command) > MAX_COMMAND_ARGUMENTS:
        raise ValueError("scanner command or working directory is outside the reviewed bounds")
    argv = tuple(command)
    if any(not isinstance(value, str) or not value or "\x00" in value or "\r" in value or "\n" in value
           or len(value.encode("utf-8")) > MAX_COMMAND_ARGUMENT_BYTES for value in argv):
        raise ValueError("scanner command contains an invalid argument")
    executable = Path(argv[0])
    if not executable.is_absolute():
        raise ValueError("scanner executable must be an absolute reviewed path")
    try:
        resolved = executable.resolve(strict=True)
    except OSError as error:
        raise ValueError("scanner executable does not exist") from error
    name = resolved.name.lower()
    if (not executable.is_absolute() or not resolved.is_file()
            or (name not in REVIEWED_EXECUTABLE_NAMES and not re.fullmatch(r"python(?:\d+(?:\.\d+)*)?(?:\.exe)?", name))):
        raise ValueError("scanner executable is not in the reviewed allowlist")
    return (str(resolved), *argv[1:]), work


def _run(command: list[str] | tuple[str, ...], cwd: Path,
         allowed: AbstractSet[int] = frozenset({0})) -> subprocess.CompletedProcess[str]:
    argv, work = _reviewed_command(command, cwd)
    completed = subprocess.run(  # NOSONAR -- argv is shell-free, bounded, absolute, and allowlisted above.
        argv, cwd=work, text=True, capture_output=True, timeout=900, check=False, shell=False,
        env={**os.environ, "GOTOOLCHAIN": "local", "GOSUMDB": "sum.golang.org"},
    )
    if completed.returncode not in allowed or len(completed.stdout.encode()) + len(completed.stderr.encode()) > MAX_NATIVE_BYTES:
        raise RuntimeError(f"scanner exited with bounded status {completed.returncode}")
    return completed


def _scan(channel: str, source: Path, work: Path) -> tuple[list[dict], str]:
    pin = PINS[CHANNEL_TO_PIN[channel]]
    if channel == "ext-staticcheck":
        exe = _release_binary("staticcheck", "dominikh/go-tools", "staticcheck", work)
        return parse_staticcheck(_run([str(exe), "-f", "json", "./..."], source, {0, 1}).stdout), pin["version"]
    if channel == "ext-gosec":
        exe = _release_binary("gosec", "securego/gosec", "gosec", work)
        native = work / "gosec.json"
        _run([str(exe), "-no-fail", "-fmt=json", f"-out={native}", "./..."], source)
        return parse_gosec(json.loads(native.read_text(encoding="utf-8"))), pin["version"]
    if channel == "ext-govulncheck":
        go = required_executable("go")
        completed = _run([go, "run", pin["module"], "-json", "./..."], source, {0, 3})
        module_cache = Path(_run([go, "env", "GOMODCACHE"], source).stdout.strip())
        ziphash = module_cache / "cache/download/golang.org/x/vuln/@v/v1.1.4.ziphash"
        if ziphash.read_text(encoding="utf-8").strip() != pin["module_sum"]:
            raise ValueError("govulncheck module checksum differs from the reviewed Go sum")
        return parse_govulncheck(completed.stdout), pin["version"]
    if channel == "ext-cargo-audit":
        exe = _release_binary("cargo_audit", "rustsec/rustsec", "cargo-audit", work)
        completed = _run([str(exe), "audit", "--json"], source, {0, 1})
        return parse_cargo_audit(json.loads(completed.stdout)), pin["version"]
    if channel == "ext-clippy":
        rustup = required_executable("rustup")
        manifest = _download(f"https://static.rust-lang.org/dist/channel-rust-{pin['version']}.toml",
                             pin["channel_manifest_sha256"], 2_000_000, {"static.rust-lang.org"})
        if not manifest.startswith(b"manifest-version"):
            raise ValueError("Pinned Rust channel manifest is malformed")
        _run([rustup, "toolchain", "install", pin["version"], "--profile", "minimal", "--component", "clippy"], work)
        cargo = required_executable("cargo")
        completed = _run([cargo, f"+{pin['version']}", "clippy", "--message-format=json", "--all-targets", "--locked", "--", "-D", "warnings"], source, {0, 101})
        return parse_clippy(completed.stdout), pin["version"]
    if channel == "ext-whispers":
        data = _download(pin["wheel_url"], pin["sha256"], 1_000_000, {"files.pythonhosted.org"})
        wheel = work / "whispers-2.4.0-py3-none-any.whl"
        wheel.write_bytes(data)
        venv = work / "venv"
        _run([sys.executable, "-m", "venv", str(venv)], work)
        python = venv / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
        deps = ["beautifulsoup4==4.12.3", "crossplane==0.5.8", "jellyfish==1.1.0", "jproperties==2.1.1",
                "jsonschema==4.23.0", "luhn==0.2.0", "lxml==5.3.0", "PyYAML==6.0.2", "six==1.16.0", "wrapt==1.16.0"]
        _run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "--no-input", *deps], work)
        _run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--no-deps", str(wheel)], work)
        # The reviewed wheel's console-script shim is not emitted consistently by
        # pip across isolated runners. Execute the wheel's pinned module with the
        # venv interpreter instead of depending on that generated shim.
        completed = _run([str(python), "-I", "-m", "whispers.main", str(source)], work)
        return parse_whispers(completed.stdout), pin["version"]
    if channel == "ext-credential-digger":
        docker = required_executable("docker")
        image = pin["image"]
        _run([docker, "pull", image], work)
        runner = work / "credential_digger_runner.py"
        runner.write_text("""import json\nfrom credentialdigger.client_sqlite import SqliteClient\nc=SqliteClient('/out/findings.db'); c.add_rules_from_file('/rules/credential-digger-rules.yml'); c.scan_path('/source', models=[])\nrows=[]\nfor d in c.get_discoveries('/source'):\n rows.append({'file':str(d.get('file_name','')),'line':int(d.get('line_number',0) or 0),'rule_id':str(d.get('rule_id','credential-digger'))})\nopen('/out/native.json','w').write(json.dumps(rows))\n""", encoding="utf-8")
        rules = ROOT / "config/code-analysis/credential-digger-rules.yml"
        _run([docker, "run", "--rm", "--network", "none", "--read-only",
              "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m",
              "--cap-drop=ALL", "--security-opt=no-new-privileges",
              "-v", f"{source.resolve()}:/source:ro", "-v", f"{rules.parent.resolve()}:/rules:ro", "-v", f"{work.resolve()}:/out",
              "-v", f"{runner.resolve()}:/runner.py:ro", image, "python", "/runner.py"], work)
        return parse_credential_digger(json.loads((work / "native.json").read_text(encoding="utf-8"))), pin["version"]
    raise ValueError("Unknown Wave A1 channel")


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
        raise ValueError("Wave A1 paths must identify an existing request, source, and output directory")
    request = json.loads(request_path.read_text(encoding="utf-8"))
    target, channel = request["target"], request["channel"]
    result = {"source_repository": target["source_repository"], "source_sha": target["head_sha"],
              "status": "OPERATIONAL_FAILURE", "reason": "Pinned scanner could not complete.",
              "findings": [], "native_artifacts": []}
    if channel not in CHANNEL_TO_PIN:
        raise ValueError("Unsupported Wave A1 channel")
    required = "language:rust" if channel in {"ext-clippy", "ext-cargo-audit"} else "language:go" if channel in {"ext-staticcheck", "ext-gosec", "ext-govulncheck"} else None
    suffix = ".rs" if required == "language:rust" else ".go" if required == "language:go" else None
    if suffix and not any(path.is_file() for path in source.rglob(f"*{suffix}")):
        result.update(status="NOT_APPLICABLE", reason=f"No {'Rust' if suffix == '.rs' else 'Go'} source was found.")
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
        result.update(status="COMPLETED", reason="Pinned credentialless scanner completed; sanitized native evidence retained.",
                      findings=findings, native_artifacts=["native.json"], scanner_version=version)
    except subprocess.TimeoutExpired:
        result["reason"] = "Pinned scanner exceeded its bounded execution time."
    except json.JSONDecodeError:
        result["reason"] = "Pinned scanner returned malformed JSON evidence."
    except OSError:
        result["reason"] = "Pinned scanner could not access its reviewed runtime or evidence file."
    except ValueError:
        result["reason"] = "Pinned scanner returned evidence outside the reviewed contract."
    except (RuntimeError, subprocess.SubprocessError):
        result["reason"] = "Pinned scanner returned a non-success runtime status."
    output.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
