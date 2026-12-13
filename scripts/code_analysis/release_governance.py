#!/usr/bin/env python3
"""Build and validate deterministic, attestable release candidates."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import tarfile
from collections.abc import Callable, Iterable
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
TAG = re.compile(r"^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
SHA = re.compile(r"^[0-9a-f]{40}$")
SAFE_ASSET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
COMPONENTS = ("ui", "worker", "scanner-contracts")
PREDICATE_TYPE = (
    "https://github.com/combustrrr/code-analysis-dashboard/"
    "attestations/release-manifest/v1"
)


class ReleaseError(ValueError):
    """Raised when release evidence is incomplete or unsafe."""


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, document: Any) -> None:
    path.write_text(
        json.dumps(document, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def validate_identity(tag: str, source_sha: str) -> str:
    match = TAG.fullmatch(tag)
    if not match:
        raise ReleaseError(
            "release tag must be stable SemVer in vMAJOR.MINOR.PATCH form"
        )
    if not SHA.fullmatch(source_sha):
        raise ReleaseError(
            "source SHA must be exactly 40 lowercase hexadecimal characters"
        )
    return tag[1:]


def changelog_notes(tag: str, changelog: Path = ROOT / "CHANGELOG.md") -> str:
    version = TAG.fullmatch(tag)
    if not version:
        raise ReleaseError("invalid release tag")
    heading = re.compile(
        rf"^## \[{re.escape(tag[1:])}\] - ([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})$",
        re.MULTILINE,
    )
    text = changelog.read_text(encoding="utf-8")
    match = heading.search(text)
    if not match:
        raise ReleaseError(f"CHANGELOG.md has no dated [{tag[1:]}] release section")
    try:
        date.fromisoformat(match.group(1))
    except ValueError as exc:
        raise ReleaseError("release changelog date is invalid") from exc
    following = re.search(r"^## \[", text[match.end() :], re.MULTILINE)
    end = match.end() + following.start() if following else len(text)
    body = text[match.end() : end].strip()
    if not body or not re.search(
        r"^### (Added|Changed|Fixed|Security|Removed)$", body, re.MULTILINE
    ):
        raise ReleaseError(
            "release changelog section must contain a non-empty change category"
        )
    return f"# {tag}\n\n{body}\n"


def _files(root: Path, *, include: Callable[[Path], bool] | None = None) -> list[Path]:
    if not root.is_dir():
        raise ReleaseError(
            f"required release input is missing: {root.relative_to(ROOT)}"
        )
    rows = [path for path in root.rglob("*") if path.is_file()]
    if include:
        rows = [path for path in rows if include(path)]
    return sorted(rows, key=lambda path: path.relative_to(root).as_posix())


def _component_files(component: str, ui_dist: Path) -> list[tuple[Path, str]]:
    if component == "ui":
        rows = [
            (path, f"app/{path.relative_to(ui_dist).as_posix()}")
            for path in _files(ui_dist)
        ]
        rows.extend(
            (ROOT / relative, relative)
            for relative in (
                "analysis-ui/package.json",
                "analysis-ui/package-lock.json",
            )
        )
    elif component == "worker":
        worker = ROOT / "analysis-launcher"
        rows = [
            (path, path.relative_to(ROOT).as_posix())
            for path in _files(
                worker,
                include=lambda path: (
                    (path.suffix == ".mjs" and not path.name.endswith(".test.mjs"))
                    or path.name in {"wrangler.jsonc", "README.md"}
                ),
            )
        ]
    elif component == "scanner-contracts":
        rows = []
        for config_name in ("code-analysis", "supply-chain"):
            config = ROOT / "config" / config_name
            rows.extend(
                (path, path.relative_to(ROOT).as_posix()) for path in _files(config)
            )
        rows.extend(
            (path, path.relative_to(ROOT).as_posix())
            for path in sorted((ROOT / ".github" / "workflows").glob("*.yml"))
            if path.name in {"11-source-analysis.yml", "12-scanner-diagnostics.yml"}
            or path.name.startswith("reusable-")
        )
        rows.extend(
            (path, path.relative_to(ROOT).as_posix())
            for path in sorted((ROOT / "scripts" / "code_analysis").glob("*.py"))
            if not path.name.startswith("test_")
            and path.name != "release_governance.py"
        )
    else:
        raise ReleaseError(f"unknown release component: {component}")
    rows.extend((ROOT / relative, relative) for relative in ("LICENSE", "SUPPORT.md"))
    for source, _ in rows:
        if not source.is_file():
            raise ReleaseError(
                f"required release input is missing: {source.relative_to(ROOT)}"
            )
    destinations = [destination for _, destination in rows]
    if len(destinations) != len(set(destinations)):
        raise ReleaseError(f"duplicate paths in {component} release package")
    return sorted(rows, key=lambda row: row[1])


def _metadata(tag: str, source_sha: str, repository: str, component: str) -> bytes:
    document = {
        "schema_version": "1",
        "release": {"id": tag, "version": tag[1:]},
        "component": component,
        "source": {"repository": repository, "sha": source_sha},
        "build_inputs": {
            "archive": "deterministic-tar-gzip-v1",
            "node": "22",
            "python": "3.11",
        },
    }
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _tar_entry(archive: tarfile.TarFile, name: str, content: bytes) -> None:
    pure = PurePosixPath(name)
    if pure.is_absolute() or ".." in pure.parts:
        raise ReleaseError(f"unsafe archive path: {name}")
    info = tarfile.TarInfo(pure.as_posix())
    info.size = len(content)
    info.mtime = 0
    info.mode = 0o644
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    archive.addfile(info, io.BytesIO(content))


def _build_archive(
    destination: Path,
    prefix: str,
    rows: Iterable[tuple[Path, str]],
    metadata: bytes,
    stage: Path,
) -> None:
    stage.mkdir(parents=True, exist_ok=False)
    with (
        destination.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        _tar_entry(archive, f"{prefix}/RELEASE.json", metadata)
        (stage / "RELEASE.json").write_bytes(metadata)
        for source, relative in rows:
            content = source.read_bytes()
            _tar_entry(archive, f"{prefix}/{relative}", content)
            staged = stage / Path(relative)
            staged.parent.mkdir(parents=True, exist_ok=True)
            staged.write_bytes(content)


def build_release(
    tag: str, source_sha: str, repository: str, output: Path, ui_dist: Path
) -> None:
    validate_identity(tag, source_sha)
    validate_revocation_registry(
        _json(ROOT / "config" / "supply-chain" / "revoked-releases.json"),
        release_tag=tag,
    )
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ReleaseError("repository must be in owner/name form")
    if output.exists():
        raise ReleaseError(f"release output already exists: {output}")
    assets = output / "assets"
    stage = output / "stage"
    assets.mkdir(parents=True)
    stage.mkdir()
    for component in COMPONENTS:
        filename = f"code-analysis-dashboard-{component}-{tag}.tar.gz"
        prefix = filename.removesuffix(".tar.gz")
        _build_archive(
            assets / filename,
            prefix,
            _component_files(component, ui_dist),
            _metadata(tag, source_sha, repository, component),
            stage / component,
        )
    (assets / "release-notes.md").write_text(
        changelog_notes(tag), encoding="utf-8", newline="\n"
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compare_release(left: Path, right: Path) -> None:
    left_files = {
        path.relative_to(left).as_posix(): _sha256(path)
        for path in left.rglob("*")
        if path.is_file()
    }
    right_files = {
        path.relative_to(right).as_posix(): _sha256(path)
        for path in right.rglob("*")
        if path.is_file()
    }
    if left_files != right_files:
        raise ReleaseError("release build is not reproducible for identical inputs")


def finalize_release(
    tag: str,
    source_sha: str,
    repository: str,
    assets: Path,
    run_id: str,
    run_attempt: str,
    workflow_ref: str,
) -> None:
    validate_identity(tag, source_sha)
    expected_archives = {
        f"code-analysis-dashboard-{component}-{tag}.tar.gz" for component in COMPONENTS
    }
    archives = {path.name for path in assets.glob("*.tar.gz")}
    if archives != expected_archives:
        raise ReleaseError("release archive set is incomplete or unexpected")
    expected_sboms = {
        f"code-analysis-dashboard-{component}-{tag}.spdx.json"
        for component in COMPONENTS
    }
    sboms = {path.name for path in assets.glob("*.spdx.json")}
    if sboms != expected_sboms:
        raise ReleaseError("release SBOM set is incomplete or unexpected")
    artifacts = []
    for path in sorted(assets.iterdir(), key=lambda item: item.name):
        if not path.is_file() or path.name in {"SHA256SUMS", "release-manifest.json"}:
            continue
        if not SAFE_ASSET.fullmatch(path.name):
            raise ReleaseError(f"unsafe release asset name: {path.name}")
        kind = (
            "archive"
            if path.name.endswith(".tar.gz")
            else "sbom"
            if ".spdx." in path.name
            else "notes"
        )
        artifacts.append(
            {
                "name": path.name,
                "sha256": _sha256(path),
                "bytes": path.stat().st_size,
                "kind": kind,
            }
        )
    manifest = {
        "schema_version": "1",
        "predicate_type": PREDICATE_TYPE,
        "release": {"id": tag, "version": tag[1:], "immutable_assets": True},
        "source": {
            "repository": repository,
            "sha": source_sha,
            "ref": f"refs/tags/{tag}",
        },
        "build": {
            "workflow": workflow_ref,
            "run_id": str(run_id),
            "run_attempt": str(run_attempt),
            "builder": "github-hosted/ubuntu-24.04",
            "inputs": {
                "node": "22",
                "python": "3.11",
                "ui_lockfile": "analysis-ui/package-lock.json",
            },
        },
        "artifacts": artifacts,
    }
    _write_json(assets / "release-manifest.json", manifest)
    checksum_paths = sorted(
        path
        for path in assets.iterdir()
        if path.is_file() and path.name != "SHA256SUMS"
    )
    (assets / "SHA256SUMS").write_text(
        "".join(f"{_sha256(path)}  {path.name}\n" for path in checksum_paths),
        encoding="ascii",
        newline="\n",
    )


def verify_release(tag: str, source_sha: str, repository: str, assets: Path) -> None:
    validate_identity(tag, source_sha)
    manifest = _json(assets / "release-manifest.json")
    if manifest.get("release") != {
        "id": tag,
        "version": tag[1:],
        "immutable_assets": True,
    }:
        raise ReleaseError("release manifest identity does not match")
    if manifest.get("source") != {
        "repository": repository,
        "sha": source_sha,
        "ref": f"refs/tags/{tag}",
    }:
        raise ReleaseError("release manifest source does not match")
    lines = (assets / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    checksums: dict[str, str] = {}
    for line in lines:
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)", line)
        if not match or match.group(2) in checksums:
            raise ReleaseError("SHA256SUMS contains an unsafe or duplicate entry")
        checksums[match.group(2)] = match.group(1)
    actual = {
        path.name
        for path in assets.iterdir()
        if path.is_file() and path.name != "SHA256SUMS"
    }
    if set(checksums) != actual:
        raise ReleaseError("SHA256SUMS does not cover the exact release asset set")
    for name, digest in checksums.items():
        if _sha256(assets / name) != digest:
            raise ReleaseError(f"release asset digest mismatch: {name}")
    listed = {row["name"]: row["sha256"] for row in manifest.get("artifacts", [])}
    for name, digest in listed.items():
        if checksums.get(name) != digest:
            raise ReleaseError(f"manifest digest mismatch: {name}")
    for component in COMPONENTS:
        archive_name = f"code-analysis-dashboard-{component}-{tag}.tar.gz"
        sbom_name = f"code-analysis-dashboard-{component}-{tag}.spdx.json"
        if archive_name not in checksums or sbom_name not in checksums:
            raise ReleaseError(f"release component evidence is incomplete: {component}")
        with tarfile.open(assets / archive_name, "r:gz") as archive:
            members = archive.getmembers()
            if not members or any(
                PurePosixPath(row.name).is_absolute()
                or ".." in PurePosixPath(row.name).parts
                for row in members
            ):
                raise ReleaseError(f"unsafe or empty release archive: {archive_name}")
            metadata_members = [
                row for row in members if row.name.endswith("/RELEASE.json")
            ]
            if len(metadata_members) != 1:
                raise ReleaseError(
                    f"archive release identity is missing: {archive_name}"
                )
            extracted = archive.extractfile(metadata_members[0])
            metadata = json.loads(extracted.read()) if extracted else {}
            if (
                metadata.get("release", {}).get("id") != tag
                or metadata.get("source", {}).get("sha") != source_sha
            ):
                raise ReleaseError(
                    f"archive release identity does not match: {archive_name}"
                )


def correction_evidence(
    revoked_assets: Path, corrected_assets: Path, output: Path | None = None
) -> dict[str, Any]:
    """Prove a corrected patch preserves a complete, verifiable prior release."""
    revoked = _json(revoked_assets / "release-manifest.json")
    corrected = _json(corrected_assets / "release-manifest.json")
    old_tag = revoked.get("release", {}).get("id", "")
    new_tag = corrected.get("release", {}).get("id", "")
    old_sha = revoked.get("source", {}).get("sha", "")
    new_sha = corrected.get("source", {}).get("sha", "")
    repository = revoked.get("source", {}).get("repository", "")
    verify_release(old_tag, old_sha, repository, revoked_assets)
    verify_release(new_tag, new_sha, repository, corrected_assets)
    if corrected.get("source", {}).get("repository") != repository:
        raise ReleaseError("corrected release repository changed")
    old_version = tuple(
        int(value) for value in validate_identity(old_tag, old_sha).split(".")
    )
    new_version = tuple(
        int(value) for value in validate_identity(new_tag, new_sha).split(".")
    )
    if old_version[:2] != new_version[:2] or new_version[2] <= old_version[2]:
        raise ReleaseError("corrected release must use a later patch in the same line")
    if old_sha == new_sha:
        raise ReleaseError("corrected release must identify a new reviewed source SHA")
    scanner_name = f"code-analysis-dashboard-scanner-contracts-{new_tag}.tar.gz"
    with tarfile.open(corrected_assets / scanner_name, "r:gz") as archive:
        registry_members = [
            row
            for row in archive.getmembers()
            if row.name.endswith("/config/supply-chain/revoked-releases.json")
        ]
        if len(registry_members) != 1:
            raise ReleaseError(
                "corrected release must retain exactly one revocation register"
            )
        extracted = archive.extractfile(registry_members[0])
        registry = json.loads(extracted.read()) if extracted else {}
    validate_revocation_registry(registry)
    matching = [
        row
        for row in registry["revoked_releases"]
        if row["release"] == old_tag
        and row["source_sha"] == old_sha
        and row["replacement"] == new_tag
    ]
    if len(matching) != 1:
        raise ReleaseError(
            "corrected release revocation register does not identify the prior release"
        )
    evidence = {
        "schema_version": "1",
        "exercise": "revocation-and-corrected-release",
        "repository": repository,
        "revoked": {
            "release": old_tag,
            "source_sha": old_sha,
            "manifest_sha256": _sha256(revoked_assets / "release-manifest.json"),
            "retained_assets": sorted(
                path.name for path in revoked_assets.iterdir() if path.is_file()
            ),
        },
        "corrected": {
            "release": new_tag,
            "source_sha": new_sha,
            "manifest_sha256": _sha256(corrected_assets / "release-manifest.json"),
        },
        "historical_provenance_preserved": True,
        "revocation_record": matching[0],
    }
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        _write_json(output, evidence)
    return evidence


def validate_revocation_registry(
    document: Any, *, release_tag: str | None = None
) -> None:
    """Validate immutable-release status records and reject a revoked candidate."""
    rows = document.get("revoked_releases") if isinstance(document, dict) else None
    if document.get("schema_version") != "1" or not isinstance(rows, list):
        raise ReleaseError("release revocation register is invalid")
    releases: set[str] = set()
    for row in rows:
        required = {
            "release",
            "source_sha",
            "revoked_at",
            "owner",
            "reason",
            "advisory",
            "replacement",
        }
        if (
            not isinstance(row, dict)
            or set(row) != required
            or any(not isinstance(row[key], str) or not row[key].strip() for key in required)
        ):
            raise ReleaseError(
                "every release revocation requires identity, owner, reason, advisory, and replacement"
            )
        validate_identity(row["release"], row["source_sha"])
        validate_identity(row["replacement"], "0" * 40)
        try:
            datetime.fromisoformat(row["revoked_at"].replace("Z", "+00:00"))
        except ValueError as exc:
            raise ReleaseError(
                f"release revocation has invalid timestamp: {row['release']}"
            ) from exc
        if row["release"] in releases:
            raise ReleaseError(f"duplicate release revocation: {row['release']}")
        releases.add(row["release"])
    if release_tag in releases:
        raise ReleaseError(f"release candidate is recorded as revoked: {release_tag}")


def validate_policy(root: Path = ROOT, today: date | None = None) -> None:
    today = today or datetime.now(timezone.utc).date()
    policy = _json(root / "config" / "supply-chain" / "dependency-policy.json")
    exceptions = _json(root / "config" / "supply-chain" / "dependency-exceptions.json")
    action = _json(root / ".github" / "dependency-review-config.yml")
    severity = policy.get("vulnerability", {}).get("block_at_or_above")
    if severity not in {"low", "moderate", "high", "critical"}:
        raise ReleaseError("dependency vulnerability threshold is invalid")
    denied = policy.get("licenses", {}).get("deny", [])
    if not denied or any(
        not re.fullmatch(r"[A-Za-z0-9.+-]+", value) for value in denied
    ):
        raise ReleaseError("dependency license deny list is invalid")
    active_ghsas: list[str] = []
    active_dependencies: list[str] = []
    active_dependency_licenses: list[str] = []
    rows = exceptions.get("exceptions")
    if exceptions.get("schema_version") != "1" or not isinstance(rows, list):
        raise ReleaseError("dependency exception register is invalid")
    for row in rows:
        required = {"id", "type", "value", "owner", "rationale", "scope", "expires"}
        if (
            not isinstance(row, dict)
            or not required.issubset(row)
            or any(not str(row[key]).strip() for key in required)
        ):
            raise ReleaseError(
                "every dependency exception requires owner, rationale, scope, and expiry"
            )
        try:
            expires = date.fromisoformat(row["expires"])
        except ValueError as exc:
            raise ReleaseError(
                f"dependency exception has invalid expiry: {row.get('id')}"
            ) from exc
        if expires < today:
            raise ReleaseError(f"dependency exception expired: {row['id']}")
        if (expires - today).days > policy.get("exceptions", {}).get("maximum_days", 0):
            raise ReleaseError(
                f"dependency exception exceeds maximum duration: {row['id']}"
            )
        if row["type"] == "ghsa" and re.fullmatch(
            r"GHSA-[23456789cfghjmpqrvwx]{4}-[23456789cfghjmpqrvwx]{4}-[23456789cfghjmpqrvwx]{4}",
            row["value"],
        ):
            active_ghsas.append(row["value"])
        elif row["type"] == "dependency" and row["value"]:
            active_dependencies.append(row["value"])
        elif row["type"] == "dependency_license" and re.fullmatch(
            r"pkg:[a-z0-9.+-]+/[A-Za-z0-9._~-]+@[A-Za-z0-9._+~-]+",
            row["value"],
        ):
            active_dependency_licenses.append(row["value"])
        else:
            raise ReleaseError(
                f"dependency exception type or value is invalid: {row['id']}"
            )
    expected = {
        "fail-on-severity": severity,
        "fail-on-scopes": policy["vulnerability"]["scopes"],
        "deny-licenses": denied,
        "allow-ghsas": sorted(active_ghsas),
        "allow-dependencies-licenses": sorted(active_dependency_licenses),
        "allow-dependencies": sorted(active_dependencies),
        "comment-summary-in-pr": "never",
        "retry-on-snapshot-warnings": True,
        "warn-only": False,
    }
    if action != expected:
        raise ReleaseError(
            "dependency-review config does not match policy and active exceptions"
        )
    baseline = _json(root / "config" / "supply-chain" / "osps-baseline.json")
    if (
        baseline.get("schema_version") != "1"
        or baseline.get("baseline_version") != "2026.08.28"
    ):
        raise ReleaseError("OSPS baseline assessment version is invalid")
    if date.fromisoformat(baseline["review_due"]) < today:
        raise ReleaseError("OSPS baseline assessment review is overdue")
    allowed_statuses = {"met", "partial", "gap", "not_applicable", "unverified"}
    for control in baseline.get("controls", []):
        if control.get("status") not in allowed_statuses or not control.get("evidence"):
            raise ReleaseError(f"OSPS control is incomplete: {control.get('id')}")
        for evidence in control["evidence"]:
            if evidence.startswith("http"):
                continue
            if not (root / evidence).exists():
                raise ReleaseError(f"OSPS evidence path does not exist: {evidence}")
    validate_revocation_registry(
        _json(root / "config" / "supply-chain" / "revoked-releases.json")
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("--tag", required=True)
    validate.add_argument("--source-sha", required=True)
    build = sub.add_parser("build")
    build.add_argument("--tag", required=True)
    build.add_argument("--source-sha", required=True)
    build.add_argument("--repository", required=True)
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--ui-dist", type=Path, required=True)
    compare = sub.add_parser("compare")
    compare.add_argument("--left", type=Path, required=True)
    compare.add_argument("--right", type=Path, required=True)
    finalize = sub.add_parser("finalize")
    for command in (finalize,):
        command.add_argument("--tag", required=True)
        command.add_argument("--source-sha", required=True)
        command.add_argument("--repository", required=True)
        command.add_argument("--assets", type=Path, required=True)
        command.add_argument("--run-id", required=True)
        command.add_argument("--run-attempt", required=True)
        command.add_argument("--workflow-ref", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--tag", required=True)
    verify.add_argument("--source-sha", required=True)
    verify.add_argument("--repository", required=True)
    verify.add_argument("--assets", type=Path, required=True)
    correction = sub.add_parser("correction-evidence")
    correction.add_argument("--revoked-assets", type=Path, required=True)
    correction.add_argument("--corrected-assets", type=Path, required=True)
    sub.add_parser("policy")
    return parser


def main() -> None:
    args = _parser().parse_args()
    if args.command == "validate":
        validate_identity(args.tag, args.source_sha)
        changelog_notes(args.tag)
        validate_revocation_registry(
            _json(ROOT / "config" / "supply-chain" / "revoked-releases.json"),
            release_tag=args.tag,
        )
    elif args.command == "build":
        build_release(
            args.tag, args.source_sha, args.repository, args.output, args.ui_dist
        )
    elif args.command == "compare":
        compare_release(args.left, args.right)
    elif args.command == "finalize":
        finalize_release(
            args.tag,
            args.source_sha,
            args.repository,
            args.assets,
            args.run_id,
            args.run_attempt,
            args.workflow_ref,
        )
    elif args.command == "verify":
        verify_release(args.tag, args.source_sha, args.repository, args.assets)
    elif args.command == "correction-evidence":
        correction_evidence(
            args.revoked_assets,
            args.corrected_assets,
            Path("revocation-correction-evidence.json"),
        )
    elif args.command == "policy":
        validate_policy()


if __name__ == "__main__":
    main()
