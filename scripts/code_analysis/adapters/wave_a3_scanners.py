"""Checksum-pinned, credentialless adapters for Wave A3 scanners."""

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
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.code_analysis.capabilities import contains_yaml_key
from scripts.code_analysis.network_access import open_url
from scripts.code_analysis.process_access import required_executable

ROOT = Path(__file__).resolve().parents[3]
PINS = json.loads(
    (ROOT / "config/code-analysis/wave-a3-pins.json").read_text(encoding="utf-8")
)
MAX_DOWNLOAD_BYTES = 180_000_000
MAX_EXTRACTED_BYTES = 400_000_000
MAX_NATIVE_BYTES = 20_000_000
MAX_FINDINGS = 50_000
MAX_ARGUMENTS = 128
MAX_ARGUMENT_BYTES = 16_384
CHANNEL_TO_PIN = {
    "ext-agentic-radar": "agentic_radar",
    "ext-ansible-lint": "ansible_lint",
    "ext-cfn-nag": "cfn_nag",
    "ext-dockle": "dockle",
    "ext-kubeaudit": "kubeaudit",
    "ext-kubent": "kubent",
    "ext-kubescape": "kubescape",
    "ext-terrascan": "terrascan",
    "ext-modelscan": "modelscan",
    "ext-cosign-verify": "cosign",
    "ext-slsa-verifier": "slsa_verifier",
}
CAPABILITY_REASONS = {
    "ext-agentic-radar": "No supported CrewAI, LangGraph, n8n, OpenAI Agents, or AutoGen workflow was found.",
    "ext-ansible-lint": "No Ansible playbook, role, or ansible.cfg was found.",
    "ext-cfn-nag": "No AWS CloudFormation template was found.",
    "ext-dockle": "No immutable shipping-image descriptor was found.",
    "ext-kubeaudit": "No Kubernetes manifest was found.",
    "ext-kubent": "No Kubernetes manifest was found.",
    "ext-kubescape": "No Kubernetes manifest was found.",
    "ext-terrascan": "No supported infrastructure-as-code file was found.",
    "ext-modelscan": "No supported machine-learning model artifact was found.",
    "ext-cosign-verify": "No immutable signed-container descriptor was found.",
    "ext-slsa-verifier": "No SLSA provenance target descriptor was found.",
}
CAPABILITIES = {
    "ext-agentic-radar": "surface:agentic-workflow",
    "ext-ansible-lint": "artifact:ansible",
    "ext-cfn-nag": "artifact:cloudformation",
    "ext-dockle": "artifact:shipping-image",
    "ext-kubeaudit": "surface:kubernetes",
    "ext-kubent": "surface:kubernetes",
    "ext-kubescape": "surface:kubernetes",
    "ext-terrascan": "surface:iac",
    "ext-modelscan": "artifact:ml-model",
    "ext-cosign-verify": "artifact:signed-container",
    "ext-slsa-verifier": "artifact:provenance",
}
REVIEWED_EXECUTABLES = frozenset(
    {
        "agentic-radar",
        "ansible-lint",
        "cfn_nag_scan",
        "cosign",
        "dockle",
        "gem",
        "kubeaudit",
        "kubent",
        "kubescape",
        "modelscan",
        "pip",
        "python",
        "python3",
        "slsa-verifier",
        "terrascan",
    }
)
MODEL_SUFFIXES = {
    ".bin",
    ".ckpt",
    ".h5",
    ".joblib",
    ".keras",
    ".npy",
    ".npz",
    ".onnx",
    ".pkl",
    ".pickle",
    ".pt",
    ".pth",
    ".safetensors",
}


def _line(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return 0
    try:
        return min(2_147_483_647, max(0, int(value)))
    except ValueError:
        return 0


def _severity(value: object, default: str = "MEDIUM") -> str:
    text = str(value or "").upper()
    aliases = {
        "ERROR": "HIGH",
        "WARNING": "MEDIUM",
        "WARN": "MEDIUM",
        "DANGER": "HIGH",
        "FATAL": "CRITICAL",
        "NOTICE": "LOW",
    }
    return next(
        (
            level
            for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")
            if level in text
        ),
        aliases.get(text, default),
    )


def _finding(
    rule: object,
    file: object,
    line: object,
    message: object,
    severity: str = "MEDIUM",
    category: str = "SECURITY",
    native_id: object | None = None,
) -> dict:
    row = {
        "rule_id": str(rule or "unknown")[:256],
        "file": str(file or "")[:4096],
        "start_line": _line(line),
        "end_line": _line(line),
        "message": str(message or "Scanner diagnostic")[:2000],
        "severity": severity,
        "category": category,
    }
    if native_id:
        row["native_result_id"] = str(native_id)[:256]
    return row


def normalize_file(value: object, source: Path) -> str:
    text = str(value or "").replace("\\", "/")
    prefix = source.resolve().as_posix().rstrip("/") + "/"
    text = text.removeprefix(prefix)
    text = text.removeprefix("./")
    parts = PurePosixPath(text).parts
    if (
        not text
        or text.startswith("/")
        or re.match(r"^[A-Za-z]:", text)
        or ".." in parts
    ):
        raise ValueError("scanner returned a path outside the selected source")
    return PurePosixPath(text).as_posix()


def _rows(value: object, key: str) -> list[Mapping[str, object]]:
    if isinstance(value, Mapping):
        value = value.get(key, [])
    if not isinstance(value, list) or any(
        not isinstance(row, Mapping) for row in value
    ):
        raise TypeError(f"{key} must be an array of objects")
    return list(value)


def parse_agentic_radar(value: Mapping[str, object]) -> list[dict]:
    rows = []
    for kind in ("agents", "tools", "mcp_servers"):
        for item in _rows(value, kind):
            name = item.get("name") or item.get("id") or kind[:-1]
            rows.append(
                _finding(
                    f"agentic-radar:{kind[:-1]}",
                    item.get("file", "agent-workflow"),
                    item.get("line", 1),
                    f"Detected {kind[:-1]} architecture node: {name}.",
                    "INFO",
                    "ARCHITECTURE",
                    item.get("id") or name,
                )
            )
    return rows


def parse_ansible_lint(value: object) -> list[dict]:
    rows = []
    for item in _rows(value, "violations"):
        location = item.get("location", {})
        if not isinstance(location, Mapping):
            raise TypeError("ansible-lint location must be an object")
        rows.append(
            _finding(
                item.get("check_name") or item.get("tag"),
                location.get("path"),
                location.get("line", 0),
                item.get("message") or item.get("description"),
                _severity(item.get("severity"), "MEDIUM"),
                "IAC",
            )
        )
    return rows


def parse_cfn_nag(value: object) -> list[dict]:
    if not isinstance(value, list):
        raise TypeError("cfn-nag output must be an array")
    rows = []
    for document in value:
        if not isinstance(document, Mapping):
            raise TypeError("cfn-nag document must be an object")
        for violation in _rows(document, "violations"):
            rows.append(
                _finding(
                    violation.get("id"),
                    document.get("filename"),
                    violation.get("line_number", 0),
                    violation.get("message"),
                    _severity(violation.get("type"), "MEDIUM"),
                    "IAC",
                )
            )
    return rows


def parse_dockle(value: Mapping[str, object]) -> list[dict]:
    rows = []
    for detail in _rows(value, "details"):
        alerts = detail.get("alerts", [])
        if not isinstance(alerts, list):
            raise TypeError("Dockle alerts must be an array")
        message = "; ".join(str(alert) for alert in alerts[:20]) or str(
            detail.get("title", "Image finding")
        )
        rows.append(
            _finding(
                detail.get("code"),
                ".code-analysis/shipping-images.json",
                1,
                message,
                _severity(detail.get("level")),
                "CONTAINER",
            )
        )
    return rows


def parse_kubeaudit(value: object) -> list[dict]:
    rows = []
    for item in _rows(value, "events"):
        resource = "/".join(
            str(item.get(key, ""))
            for key in ("ResourceNamespace", "ResourceKind", "ResourceName")
        ).strip("/")
        rows.append(
            _finding(
                item.get("AuditResultName"),
                item.get("file", "kubernetes-manifest"),
                item.get("line", 0),
                f"{resource}: {item.get('msg', 'Kubernetes audit finding')}",
                _severity(item.get("Level")),
                "IAC",
            )
        )
    return rows


def parse_kubent(value: object) -> list[dict]:
    rows = []
    for item in _rows(value, "deprecated"):
        identifier = item.get("ruleSet") or item.get("apiVersion") or "deprecated-api"
        message = (
            f"{item.get('kind', 'resource')} {item.get('namespace', '')}/{item.get('name', '')} "
            f"uses {item.get('apiVersion', 'a deprecated API')}; replace with "
            f"{item.get('replaceWith', 'a supported API')}."
        )
        rows.append(
            _finding(
                identifier,
                item.get("file", "kubernetes-manifest"),
                item.get("line", 0),
                message,
                "MEDIUM",
                "IAC",
            )
        )
    return rows


def parse_kubescape(value: Mapping[str, object]) -> list[dict]:
    rows = []
    for item in _rows(value, "controls"):
        if str(item.get("status", "failed")).lower() in {"passed", "success"}:
            continue
        rows.append(
            _finding(
                item.get("controlID") or item.get("id"),
                item.get("file", "kubernetes-manifest"),
                item.get("line", 0),
                item.get("name") or item.get("description"),
                _severity(item.get("severity")),
                "IAC",
            )
        )
    return rows


def parse_terrascan(value: Mapping[str, object]) -> list[dict]:
    results = value.get("results", {})
    if not isinstance(results, Mapping):
        raise TypeError("Terrascan results must be an object")
    rows = []
    for item in _rows(results, "violations"):
        rows.append(
            _finding(
                item.get("rule_id"),
                item.get("file"),
                item.get("line", 0),
                item.get("description") or item.get("rule_name"),
                _severity(item.get("severity")),
                "IAC",
                item.get("resource_name"),
            )
        )
    return rows


def parse_modelscan(value: Mapping[str, object]) -> list[dict]:
    rows = []
    for item in _rows(value, "issues"):
        rows.append(
            _finding(
                item.get("module") or item.get("operator") or "modelscan",
                item.get("source") or item.get("file"),
                item.get("line", 0),
                item.get("description") or item.get("message"),
                _severity(item.get("severity"), "HIGH"),
                "ML_MODEL",
            )
        )
    return rows


def parse_verification(value: object, scanner: str, descriptor: str) -> list[dict]:
    rows = []
    for item in _rows(value, "results"):
        if item.get("verified") is True:
            continue
        rows.append(
            _finding(
                f"{scanner}:verification-failed",
                descriptor,
                1,
                item.get("reason")
                or f"{scanner} could not verify the declared artifact.",
                "HIGH",
                "SUPPLY_CHAIN",
                item.get("subject"),
            )
        )
    return rows


def _download(url: str, digest: str, limit: int = MAX_DOWNLOAD_BYTES) -> bytes:
    host = urlsplit(url).hostname
    if host not in {"github.com", "rubygems.org"}:
        raise ValueError("pinned scanner artifact host is not reviewed")
    with open_url(url, timeout=90, allowed_hosts={host}) as response:
        data = response.read(limit + 1)
    if len(data) > limit or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("pinned scanner artifact failed its size or SHA-256 check")
    return data


def _extract(data: bytes, directory: Path) -> Path:
    total = 0
    directory.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive.getmembers():
            parts = PurePosixPath(member.name).parts
            if (
                not parts
                or member.name.startswith("/")
                or ".." in parts
                or member.issym()
                or member.islnk()
            ):
                raise ValueError("pinned scanner archive contains an unsafe member")
            destination = directory.joinpath(*parts)
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile() or member.size < 0:
                raise ValueError(
                    "pinned scanner archive contains an unsupported member"
                )
            total += member.size
            if total > MAX_EXTRACTED_BYTES:
                raise ValueError("pinned scanner archive exceeds its extraction bound")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("pinned scanner archive member is unreadable")
            payload = stream.read(member.size + 1)
            if len(payload) != member.size:
                raise ValueError("pinned scanner archive member size differs")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
            destination.chmod(member.mode & 0o777)
    return directory


def _reviewed_command(
    command: list[str] | tuple[str, ...], cwd: Path
) -> tuple[tuple[str, ...], Path]:
    work = cwd.resolve(strict=True)
    if not work.is_dir() or not command or len(command) > MAX_ARGUMENTS:
        raise ValueError("scanner command is outside reviewed bounds")
    argv = tuple(command)
    if any(
        not isinstance(value, str)
        or not value
        or "\x00" in value
        or "\r" in value
        or "\n" in value
        or len(value.encode()) > MAX_ARGUMENT_BYTES
        for value in argv
    ):
        raise ValueError("scanner command contains an invalid argument")
    executable = Path(argv[0])
    try:
        resolved = executable.resolve(strict=True)
    except OSError as error:
        raise ValueError("scanner executable does not exist") from error
    name = resolved.name.lower().removesuffix(".exe")
    if (
        not executable.is_absolute()
        or not resolved.is_file()
        or name not in REVIEWED_EXECUTABLES
    ):
        raise ValueError("scanner executable is not in the reviewed allowlist")
    return (str(resolved), *argv[1:]), work


def _run(
    command: list[str] | tuple[str, ...],
    cwd: Path,
    allowed: AbstractSet[int] = frozenset({0}),
    timeout: int = 1200,
    environment: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    argv, work = _reviewed_command(command, cwd)
    extra = dict(environment or {})
    if set(extra) - {"GEM_HOME", "GEM_PATH", "PATH"} or any(
        not isinstance(v, str) for v in extra.values()
    ):
        raise ValueError("scanner environment contains an unreviewed override")
    completed = subprocess.run(
        argv,
        cwd=work,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
        shell=False,
        env={**os.environ, **extra},
    )
    if (
        completed.returncode not in allowed
        or len(completed.stdout.encode()) + len(completed.stderr.encode())
        > MAX_NATIVE_BYTES
    ):
        raise RuntimeError(f"scanner exited with bounded status {completed.returncode}")
    return completed


def _binary(name: str, work: Path, executable_name: str | None = None) -> Path:
    pin = PINS[name]
    data = _download(pin["url"], pin["sha256"])
    if str(pin["url"]).endswith(".tar.gz"):
        root = _extract(data, work / f"{name}-release")
        candidates = [
            path
            for path in root.rglob("*")
            if path.is_file()
            and path.name.lower().removesuffix(".exe")
            == (executable_name or name).replace("_", "-")
        ]
        if len(candidates) != 1:
            raise ValueError(
                "pinned scanner archive did not contain one reviewed executable"
            )
        path = candidates[0]
    else:
        path = work / (executable_name or name.replace("_", "-"))
        path.write_bytes(data)
    path.chmod(0o700)
    return path


def _python_tools(work: Path) -> Path:
    prefix = work / "python-tools"
    python = Path(sys.executable).resolve()
    lock = ROOT / PINS["python_lock"]
    _run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-input",
            "--require-hashes",
            "--only-binary=:all:",
            "--prefix",
            str(prefix),
            "-r",
            str(lock),
        ],
        work,
    )
    return prefix / ("Scripts" if os.name == "nt" else "bin")


def _cfn_nag(work: Path) -> tuple[Path, dict[str, str]]:
    cache, home, binaries = work / "cfn-gems", work / "cfn-home", work / "cfn-bin"
    cache.mkdir()
    home.mkdir()
    binaries.mkdir()
    gem = required_executable("gem")
    system = _run([gem, "env", "gempath"], work).stdout.strip()
    environment = {
        "GEM_HOME": str(home),
        "GEM_PATH": os.pathsep.join((str(home), system)),
    }
    paths = []
    for item in PINS["cfn_nag"]["gems"]:
        path = cache / f"{item['name']}-{item['version']}.gem"
        path.write_bytes(_download(item["url"], item["sha256"], 20_000_000))
        paths.append(str(path))
    _run(
        [
            gem,
            "install",
            "--local",
            "--ignore-dependencies",
            "--no-document",
            "--install-dir",
            str(home),
            "--bindir",
            str(binaries),
            *paths,
        ],
        work,
        timeout=1200,
        environment=environment,
    )
    return binaries / "cfn_nag_scan", environment


def _files(source: Path, predicate) -> list[Path]:
    return sorted(
        (
            path
            for path in source.rglob("*")
            if path.is_file()
            and not path.is_symlink()
            and path.resolve().is_relative_to(source)
            and predicate(path)
        ),
        key=lambda p: p.as_posix(),
    )[:5000]


def _descriptor(source: Path, name: str) -> list[Mapping[str, object]]:
    path = source / ".code-analysis" / name
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 1_000_000:
        return []
    value = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(value, list)
        or len(value) > 100
        or any(not isinstance(row, Mapping) for row in value)
    ):
        raise ValueError("artifact descriptor must be a bounded array of objects")
    return list(value)


def _agent_frameworks(source: Path) -> list[str]:
    text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")[:1_000_000].lower()
        for path in _files(
            source,
            lambda p: (
                p.name
                in {
                    "pyproject.toml",
                    "requirements.txt",
                    "package.json",
                    "package-lock.json",
                }
            ),
        )
    )
    mapping = {
        "crewai": "crewai",
        "langgraph": "langgraph",
        "n8n": "n8n",
        "openai-agents": "openai-agents",
        "openai_agents": "openai-agents",
        "autogen": "autogen",
    }
    return sorted({framework for token, framework in mapping.items() if token in text})


def _kubernetes(path: Path) -> bool:
    if path.suffix.lower() not in {".yaml", ".yml", ".json"}:
        return False
    text = path.read_text(encoding="utf-8", errors="replace")[:1_000_000]
    return bool(re.search(r"(?m)^\s*(apiVersion|kind):\s*", text))


def _cloudformation(path: Path) -> bool:
    if path.suffix.lower() not in {".yaml", ".yml", ".json", ".template"}:
        return False
    text = path.read_text(encoding="utf-8", errors="replace")[:1_000_000]
    return "AWSTemplateFormatVersion" in text or bool(
        re.search(r"(?m)^\s*Type:\s*AWS::", text)
    )


def _ansible(path: Path) -> bool:
    relative = path.as_posix().lower()
    if path.name == "ansible.cfg" or any(
        part in relative for part in ("/roles/", "/playbooks/")
    ):
        return True
    if path.suffix.lower() not in {".yaml", ".yml"}:
        return False
    text = path.read_text(encoding="utf-8", errors="replace")[:1_000_000]
    return contains_yaml_key(text, {"hosts", "tasks", "roles"}, list_item=True)


def _applicable(channel: str, source: Path) -> bool:
    if channel == "ext-agentic-radar":
        return bool(_agent_frameworks(source))
    if channel == "ext-ansible-lint":
        return bool(_files(source, _ansible))
    if channel == "ext-cfn-nag":
        return bool(_files(source, _cloudformation))
    if channel == "ext-dockle":
        return bool(_descriptor(source, "shipping-images.json"))
    if channel in {"ext-kubeaudit", "ext-kubent", "ext-kubescape"}:
        return bool(_files(source, _kubernetes))
    if channel == "ext-terrascan":
        return bool(
            _files(
                source,
                lambda p: (
                    p.suffix.lower() == ".tf"
                    or p.name.endswith(".tf.json")
                    or p.name in {"serverless.yml", "serverless.yaml"}
                ),
            )
        )
    if channel == "ext-modelscan":
        return bool(_files(source, lambda p: p.suffix.lower() in MODEL_SUFFIXES))
    if channel == "ext-cosign-verify":
        return bool(_descriptor(source, "signed-containers.json"))
    if channel == "ext-slsa-verifier":
        return bool(_descriptor(source, "slsa-targets.json"))
    return False


def _scan(channel: str, source: Path, work: Path) -> tuple[list[dict], str, object]:
    pin = PINS[CHANNEL_TO_PIN[channel]]
    bins = (
        _python_tools(work)
        if channel in {"ext-agentic-radar", "ext-ansible-lint", "ext-modelscan"}
        else None
    )
    if channel == "ext-agentic-radar":
        assert bins is not None
        graphs = []
        for framework in _agent_frameworks(source):
            native = work / f"agentic-{framework}.json"
            executable = bins / "agentic-radar"
            _run(
                [
                    str(executable),
                    "scan",
                    framework,
                    "--input-dir",
                    str(source),
                    "--output-file",
                    str(native),
                    "--export-graph-json",
                ],
                source,
            )
            graphs.append(json.loads(native.read_text(encoding="utf-8")))
        combined = {
            key: [row for graph in graphs for row in graph.get(key, [])]
            for key in ("agents", "tools", "mcp_servers")
        }
        return parse_agentic_radar(combined), pin["version"], combined
    if channel == "ext-ansible-lint":
        assert bins is not None
        executable = bins / "ansible-lint"
        paths = [str(path.relative_to(source)) for path in _files(source, _ansible)]
        completed = _run(
            [str(executable), "--offline", "--format", "json", "--nocolor", *paths],
            source,
            {0, 2},
        )
        native = json.loads(completed.stdout or "[]")
        return parse_ansible_lint(native), pin["version"], native
    if channel == "ext-cfn-nag":
        executable, environment = _cfn_nag(work)
        completed = _run(
            [str(executable), "--input-path", str(source), "--output-format", "json"],
            source,
            {0},
            environment=environment,
        )
        native = json.loads(completed.stdout)
        return parse_cfn_nag(native), pin["version"], native
    if channel == "ext-dockle":
        executable = _binary("dockle", work)
        results = []
        for row in _descriptor(source, "shipping-images.json"):
            image = str(row.get("image", ""))
            if not re.fullmatch(r"[A-Za-z0-9._/:@-]+@sha256:[a-f0-9]{64}", image):
                raise ValueError("shipping image must be immutable")
            completed = _run(
                [str(executable), "--format", "json", "--exit-code", "0", image], source
            )
            results.extend(json.loads(completed.stdout).get("details", []))
        native = {"details": results}
        return parse_dockle(native), pin["version"], native
    if channel == "ext-kubeaudit":
        executable = _binary("kubeaudit", work)
        events = []
        for path in _files(source, _kubernetes):
            completed = _run(
                [str(executable), "all", "-f", str(path), "-o", "json"], source, {0, 2}
            )
            events.extend(
                json.loads(line)
                for line in completed.stdout.splitlines()
                if line.strip()
            )
        native = {"events": events}
        return parse_kubeaudit(native), pin["version"], native
    if channel == "ext-kubent":
        executable = _binary("kubent", work)
        deprecated = []
        for path in _files(source, _kubernetes):
            completed = _run(
                [str(executable), "--input-file", str(path), "--output", "json"],
                source,
                {0},
            )
            value = json.loads(completed.stdout or "[]")
            deprecated.extend(
                value if isinstance(value, list) else value.get("deprecated", [])
            )
        native = {"deprecated": deprecated}
        return parse_kubent(native), pin["version"], native
    if channel == "ext-kubescape":
        executable = _binary("kubescape", work)
        native_path = work / "kubescape.json"
        _run(
            [
                str(executable),
                "scan",
                "framework",
                "nsa",
                str(source),
                "--format",
                "json",
                "--output",
                str(native_path),
                "--offline",
            ],
            source,
            {0, 1},
        )
        native = json.loads(native_path.read_text(encoding="utf-8"))
        return parse_kubescape(native), pin["version"], native
    if channel == "ext-terrascan":
        executable = _binary("terrascan", work)
        completed = _run(
            [str(executable), "scan", "-d", str(source), "-o", "json"],
            source,
            {0, 3, 4},
        )
        native = json.loads(completed.stdout)
        return parse_terrascan(native), pin["version"], native
    if channel == "ext-modelscan":
        assert bins is not None
        executable = bins / "modelscan"
        native_path = work / "modelscan.json"
        _run(
            [
                str(executable),
                "scan",
                "--path",
                str(source),
                "--reporting-format",
                "json",
                "--output-file",
                str(native_path),
            ],
            source,
            {0, 1},
        )
        native = json.loads(native_path.read_text(encoding="utf-8"))
        return parse_modelscan(native), pin["version"], native
    if channel == "ext-cosign-verify":
        executable = _binary("cosign", work)
        results = []
        for row in _descriptor(source, "signed-containers.json"):
            image, identity, issuer = map(
                str,
                (
                    row.get("image", ""),
                    row.get("certificate_identity", ""),
                    row.get("certificate_oidc_issuer", ""),
                ),
            )
            if (
                not re.fullmatch(r"[A-Za-z0-9._/:@-]+@sha256:[a-f0-9]{64}", image)
                or not identity
                or not issuer
            ):
                raise ValueError("cosign descriptor is incomplete or mutable")
            completed = _run(
                [
                    str(executable),
                    "verify",
                    "--certificate-identity",
                    identity,
                    "--certificate-oidc-issuer",
                    issuer,
                    "--output",
                    "json",
                    image,
                ],
                source,
                {0, 1},
            )
            results.append(
                {
                    "verified": completed.returncode == 0,
                    "subject": image,
                    "reason": completed.stderr[-1000:] if completed.returncode else "",
                }
            )
        native = {"results": results}
        return (
            parse_verification(
                native, "cosign", ".code-analysis/signed-containers.json"
            ),
            pin["version"],
            native,
        )
    if channel == "ext-slsa-verifier":
        executable = _binary("slsa_verifier", work, "slsa-verifier")
        results = []
        for row in _descriptor(source, "slsa-targets.json"):
            artifact = (source / str(row.get("artifact", ""))).resolve()
            provenance = (source / str(row.get("provenance", ""))).resolve()
            source_uri = str(row.get("source_uri", ""))
            if (
                not artifact.is_file()
                or not provenance.is_file()
                or not artifact.is_relative_to(source)
                or not provenance.is_relative_to(source)
                or not source_uri.startswith("github.com/")
            ):
                raise ValueError("SLSA descriptor does not bind safe local artifacts")
            completed = _run(
                [
                    str(executable),
                    "verify-artifact",
                    str(artifact),
                    "--provenance-path",
                    str(provenance),
                    "--source-uri",
                    source_uri,
                ],
                source,
                {0, 1},
            )
            results.append(
                {
                    "verified": completed.returncode == 0,
                    "subject": artifact.relative_to(source).as_posix(),
                    "reason": completed.stderr[-1000:] if completed.returncode else "",
                }
            )
        native = {"results": results}
        return (
            parse_verification(
                native, "slsa-verifier", ".code-analysis/slsa-targets.json"
            ),
            pin["version"],
            native,
        )
    raise ValueError("unknown Wave A3 channel")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    request_path, source, output = (
        args.request.resolve(strict=True),
        args.source.resolve(strict=True),
        args.output.resolve(),
    )
    if not request_path.is_file() or not source.is_dir() or not output.parent.is_dir():
        raise ValueError(
            "Wave A3 paths must identify an existing request, source, and output directory"
        )
    request = json.loads(request_path.read_text(encoding="utf-8"))
    target, channel = request["target"], request["channel"]
    result = {
        "source_repository": target["source_repository"],
        "source_sha": target["head_sha"],
        "status": "OPERATIONAL_FAILURE",
        "reason": "Pinned scanner could not complete.",
        "findings": [],
        "native_artifacts": [],
    }
    if channel not in CHANNEL_TO_PIN:
        raise ValueError("unsupported Wave A3 channel")
    if not _applicable(channel, source):
        result.update(status="NOT_APPLICABLE", reason=CAPABILITY_REASONS[channel])
        output.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")
        return
    try:
        findings, version, _native_value = _scan(channel, source, output.parent)
        if len(findings) > MAX_FINDINGS:
            raise ValueError("scanner findings exceed the bounded result limit")
        for row in findings:
            row["file"] = normalize_file(row.get("file"), source)
            row.update(tool_version=version, ruleset_version=version)
        native = output.parent / "native.json"
        # Retain only the normalized, bounded projection. Native scanner payloads can
        # contain source snippets, environment details, or registry responses.
        native.write_text(json.dumps(findings, sort_keys=True), encoding="utf-8")
        if native.stat().st_size > MAX_NATIVE_BYTES:
            raise ValueError("sanitized native evidence exceeds its byte bound")
        result.update(
            status="COMPLETED",
            reason="Pinned credentialless scanner completed; sanitized native evidence retained.",
            findings=findings,
            native_artifacts=["native.json"],
            scanner_version=version,
        )
    except (
        AttributeError,
        json.JSONDecodeError,
        KeyError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        TypeError,
        ValueError,
    ):
        pass
    output.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
