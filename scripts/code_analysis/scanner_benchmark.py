"""Offline-corpus evaluation for credentialless scanner portfolio engines."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

import psutil

from scripts.code_analysis.adapters.csp_policy import CSP_EVALUATOR_VERSION
from scripts.code_analysis.adapters.portfolio_scanners import (
    JSX_A11Y_VERSION, KICS_IMAGE, KICS_VERSION, NPM_AUX_PINS, NPM_PINS, PINS, PIP_AUX_PINS, SCANCODE_VERSION,
    import_linter, kics, tach,
)
from scripts.code_analysis.adapters.release_scanners import (
    CHECKMAKE_VERSION, CONFTEST_VERSION, DETEKT_VERSION, DOTENV_VERSION, KTLINT_VERSION, EDITORCONFIG_VERSION, FRIZBEE_VERSION,
    GIT_SECRETS_REVISION, GRYPE_VERSION, KUBE_LINTER_VERSION,
    KUBE_SCORE_VERSION, LYCHEE_VERSION, NOSEY_PARKER_VERSION, PMD_VERSION,
    PLUTO_VERSION, POLARIS_VERSION, POUTINE_VERSION, SYFT_VERSION, TALISMAN_VERSION, TFLINT_VERSION,
    TFSEC_VERSION, VACUUM_VERSION, VALE_VERSION,
)
from scripts.code_analysis.scanner_catalog import contract_by_channel, identity
from scripts.code_analysis.adapters.frontend_pa11y import VERSION as PA11Y_VERSION

ROOT = Path(__file__).resolve().parents[2]
OTHER_PINS = {"ext-retirejs": "6.1.2", "ext-checkmake": CHECKMAKE_VERSION,
              "ext-dotenv-linter": DOTENV_VERSION,
              "ext-editorconfig-checker": EDITORCONFIG_VERSION, "ext-vale": VALE_VERSION,
              "ext-lychee": LYCHEE_VERSION, "ext-kube-linter": KUBE_LINTER_VERSION,
              "ext-pluto": PLUTO_VERSION, "ext-eslint-jsx-a11y": JSX_A11Y_VERSION,
              "ext-kube-score": KUBE_SCORE_VERSION, "ext-polaris": POLARIS_VERSION,
              "ext-talisman": TALISMAN_VERSION, "ext-git-secrets": GIT_SECRETS_REVISION,
              "ext-conftest": CONFTEST_VERSION, "ext-nosey-parker": NOSEY_PARKER_VERSION,
              "ext-poutine": POUTINE_VERSION, "ext-vacuum": VACUUM_VERSION,
              "ext-frizbee": FRIZBEE_VERSION, "ext-kics": KICS_VERSION, "ext-syft": SYFT_VERSION,
              "ext-tflint": TFLINT_VERSION, "ext-tfsec": TFSEC_VERSION, "ext-grype": GRYPE_VERSION,
              "ext-pmd": PMD_VERSION, "ext-scancode": SCANCODE_VERSION, "ext-pa11y": PA11Y_VERSION,
              "ext-csp-evaluator": CSP_EVALUATOR_VERSION,
              "ext-detekt": DETEKT_VERSION, "ext-ktlint": KTLINT_VERSION}
CHANNELS = (*PINS, *NPM_PINS, *OTHER_PINS)
INVENTORY_BENCHMARKS = {
    "ext-syft": ("component-inventory", {("npm", "syft-seeded", "1.0.0"), ("npm", "left-pad", "1.3.0")}),
    "ext-scancode": ("package-license-inventory", {("license", "LICENSE", "MIT"),
                                                  ("package", "npm", "scancode-seeded", "1.0.0")}),
}
CACHE_ENV = {
    'ext-grype': 'SCANNER_BENCHMARK_GRYPE_CACHE',
    'ext-scancode': 'SCANNER_BENCHMARK_SCANCODE_CACHE',
    'ext-ktlint': 'SCANNER_BENCHMARK_KOTLIN_CACHE',
    'ext-detekt': 'SCANNER_BENCHMARK_KOTLIN_CACHE',
}


def materialize_generic_fixtures(channel: str, source: Path) -> None:
    if channel not in {'ext-pmd', 'ext-scancode', 'ext-csp-evaluator', 'ext-detekt', 'ext-ktlint'}:
        return
    for fixture in source.rglob('*.fixture'):
        fixture.rename(fixture.with_suffix(''))
SEEDED_RULES = {
    "ext-tflint": "terraform_unused_declarations",
    "ext-pmd": "UseEqualsToCompareStrings",
    "ext-detekt": "detekt.empty-blocks.EmptyFunctionBlock",
    "ext-ktlint": "standard:op-spacing",
    "ext-pa11y": "WCAG2AA.Principle1.Guideline1_1.1_1_1.H37",
    "ext-csp-evaluator": "301",
}


class IncompleteFixtureError(RuntimeError):
    """A scanner returned an explicit, safe reason without completing a fixture."""


def canonical(findings: list[dict]) -> list[tuple]:
    """Return stable finding identities without timestamps or process metadata."""
    return sorted((row.get("rule_id"), row.get("file"), row.get("start_line"),
                   row.get("native_result_id"), row.get("message")) for row in findings)


def execute(channel: str, source: Path, *, shared_cache: str | None = None) -> tuple[dict, dict]:
    """Execute one already-installed adapter and retain bounded resource metrics."""
    with tempfile.TemporaryDirectory(prefix="scanner-evaluation-") as directory:
        root = Path(directory)
        isolated_source = root / "source"
        shutil.copytree(source, isolated_source)
        if channel == "ext-pip-audit":
            fixture = next(isolated_source.glob("requirements-*.fixture"))
            fixture.rename(isolated_source / "requirements.txt")
        if channel == "ext-npm-audit":
            for filename in ("package.json", "package-lock.json"):
                (isolated_source / f"{filename}.fixture").rename(isolated_source / filename)
        if channel in {"ext-lockfile-lint", "ext-syft", "ext-grype"}:
            lock = isolated_source / "package-lock.json.fixture"
            if channel == "ext-lockfile-lint" or lock.is_file():
                lock.rename(lock.with_suffix(""))
        for fixture in isolated_source.rglob("*.yaml.fixture"):
            fixture.rename(fixture.with_suffix(""))
        if channel in {"ext-tflint", "ext-tfsec"}:
            for fixture in isolated_source.rglob("*.tf.fixture"):
                fixture.rename(fixture.with_suffix(""))
        materialize_generic_fixtures(channel, isolated_source)
        if channel == "ext-kics":
            fixture = isolated_source / "main.tf.fixture"
            fixture.rename(isolated_source / "main.tf")
        if channel in {"ext-actionlint", "ext-poutine", "ext-frizbee"}:
            workflow_root = isolated_source / ".github" / "workflows"
            workflow_root.mkdir(parents=True, exist_ok=True)
            fixture = next(isolated_source.glob("workflow-*.fixture"))
            fixture.rename(workflow_root / "evaluation.yml")
        if channel in {"ext-gitlint", "ext-talisman", "ext-git-secrets", "ext-nosey-parker"}:
            git = ["git", "-c", f"core.hooksPath={root / 'no-hooks'}",
                   "-c", "commit.gpgSign=false", "-c", "user.name=Scanner fixture",
                   "-c", "user.email=scanner@example.invalid"]
            subprocess.run([*git, "init", "--quiet", "--template="], cwd=isolated_source,
                           capture_output=True, check=True)
            if channel == "ext-talisman":
                fixture = isolated_source / "credentials.pem.fixture"
                if fixture.is_file():
                    fixture.rename(isolated_source / "credentials.pem")
            if channel == "ext-nosey-parker":
                fixture = isolated_source / "pem.txt.fixture"
                if fixture.is_file():
                    payload = fixture.read_text(encoding="ascii").strip()
                    label = "PRIVATE KEY"
                    (isolated_source / "synthetic.txt").write_text(
                        f"-----BEGIN {label}-----\n{payload}\n-----END {label}-----\n",
                        encoding="ascii")
                    fixture.unlink()
            if channel != "ext-gitlint":
                subprocess.run([*git, "add", "--", "."], cwd=isolated_source,
                               capture_output=True, check=True)
            message = (["-F", "commit-message.fixture"] if channel == "ext-gitlint"
                       else ["-m", "Secret scanner fixture"])
            subprocess.run([*git, "commit", "--quiet", "--allow-empty", "--cleanup=verbatim", *message],
                           cwd=isolated_source,
                           capture_output=True, check=True)
        request = root / "request.json"
        output = root / "channel.json"
        request.write_text(json.dumps({"channel": channel, "target": {
            "source_repository": "offline/evaluation", "head_sha": "a" * 40,
        }}), encoding="utf-8")
        env = {**os.environ, "PORTFOLIO_SCANNER_SKIP_INSTALL": "1"}
        if shared_cache is not None:
            env[CACHE_ENV[channel]] = shared_cache
        started = time.perf_counter()
        runner = ('scripts.code_analysis.pa11y_fixture' if channel == 'ext-pa11y'
                  else 'scripts.code_analysis.adapters.portfolio_scanners')
        cwd = ROOT
        if channel == 'ext-pa11y':
            cwd = root
            env['PYTHONPATH'] = str(ROOT)
        process = subprocess.Popen([
            sys.executable, "-m", runner,
            "--request", str(request), "--output", str(output), "--source", str(isolated_source),
        ], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        observed = psutil.Process(process.pid)
        peak_rss = 0
        cpu_seconds = 0.0
        while process.poll() is None:
            try:
                family = [observed, *observed.children(recursive=True)]
                peak_rss = max(peak_rss, sum(item.memory_info().rss for item in family))
                cpu_seconds = max(cpu_seconds, sum(sum(item.cpu_times()[:2]) for item in family))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            time.sleep(0.02)
        stdout, stderr = process.communicate()
        if process.returncode:
            raise RuntimeError(f"{channel} evaluation failed: {(stderr or stdout)[-500:]}")
        result = json.loads(output.read_text(encoding="utf-8"))
        if result.get("status") != "COMPLETED":
            raise IncompleteFixtureError(str(result.get("reason") or "Adapter did not complete."))
        native = root / "native.json"
        if channel == "ext-syft":
            result["components"] = json.loads(native.read_text(encoding="utf-8"))["components"]
            result["inventory_keys"] = sorted({tuple(item[key] for key in ("type", "name", "version"))
                                               for item in result["components"]})
            result["inventory_records"] = result["components"]
        elif channel == "ext-scancode":
            inventory = json.loads(native.read_text(encoding="utf-8"))
            result["inventory_keys"] = sorted({
                ("license", item["file"], item["expression"]) for item in inventory["licenses"]
            } | {
                ("package", item["type"], item["name"], item["version"]) for item in inventory["packages"]
            })
            result["inventory_records"] = inventory
        metrics = {
            "duration_seconds": round(time.perf_counter() - started, 4),
            "cpu_seconds": round(cpu_seconds, 4),
            "peak_rss_bytes": peak_rss,
            "result_bytes": output.stat().st_size,
            "native_bytes": native.stat().st_size,
        }
        return result, metrics


def install() -> None:
    subprocess.run(["docker", "pull", KICS_IMAGE], cwd=ROOT, check=True, timeout=300)
    with tempfile.TemporaryDirectory(prefix="kics-evaluation-smoke-") as directory:
        root = Path(directory)
        fixture = root / "main.tf"
        seeded = ROOT / "tests/scanner_benchmark/seeded/ext-kics/main.tf.fixture"
        shutil.copyfile(seeded, fixture)
        findings = kics(["docker"], root, root / "native.json", [fixture], fixture_diagnostics=True)
        if not findings:
            raise ValueError("KICS missed the seeded infrastructure findings")
    packages = [value[0] for value in PINS.values()]
    packages.extend(package for values in PIP_AUX_PINS.values() for package in values)
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                    "--no-input", *packages], cwd=ROOT, check=True)
    # Prime the exact npm package without scanning source. Its package cache is
    # then reused by both reproducibility runs.
    npx = shutil.which("npx")
    if not npx:
        raise RuntimeError("npx is required for Retire.js evaluation")
    npm_packages = [("retire", "6.1.2"),
                    *(pin for channel, pin in NPM_PINS.items() if channel not in NPM_AUX_PINS)]
    for package, version in npm_packages:
        command = [npx, "--yes", f"{package}@{version}"]
        if package == "@taplo/cli":
            # The packaged CLI exits 1 after printing --version. Prime it with
            # a clean offline lint and require a successful tool invocation.
            subprocess.run([*command, "lint", "--no-auto-config", "--no-schema", "-"],
                           input="test = true\n", text=True, cwd=ROOT, check=True)
        else:
            subprocess.run([*command, "--version"], cwd=ROOT,
                           check=True, stdout=subprocess.DEVNULL)
    for channel, auxiliaries in NPM_AUX_PINS.items():
        package, version = NPM_PINS[channel]
        command = [npx, "--yes", "--package", f"{package}@{version}"]
        for auxiliary, auxiliary_version in auxiliaries:
            command.extend(("--package", f"{auxiliary}@{auxiliary_version}"))
        binary = "markdownlint-cli2" if channel == "ext-markdownlint" else package
        completed = subprocess.run([*command, "--", binary, "--help"], cwd=ROOT,
                                   check=False, stdout=subprocess.DEVNULL)
        # markdownlint-cli2 documents --help as a successful no-scan command but
        # intentionally exits 2 after printing usage. Accept only those two
        # documented prime outcomes; scanner execution remains fail closed.
        if completed.returncode not in {0, 2}:
            raise subprocess.CalledProcessError(completed.returncode, completed.args)


def evaluate(corpus: Path) -> dict:
    contracts = contract_by_channel()
    rows = []
    all_keys: dict[tuple, set[str]] = {}
    for channel in CHANNELS:
        seeded = corpus / "seeded" / channel
        held_out = corpus / "held-out" / channel
        fixture = "seeded"
        try:
            with (tempfile.TemporaryDirectory(prefix=f"{channel}-evaluation-") if channel in CACHE_ENV
                  else nullcontext()) as shared_cache:
                options = {"shared_cache": shared_cache} if shared_cache else {}
                first, first_metrics = execute(channel, seeded, **options)
                fixture = "seeded-repeat"
                repeated, repeated_metrics = execute(channel, seeded, **options)
                fixture = "held-out"
                clean, clean_metrics = execute(channel, held_out, **options)
        except (OSError, RuntimeError, StopIteration, ValueError, subprocess.SubprocessError) as error:
            failure = {
                "channel": channel, "execution_status": "OPERATIONAL_FAILURE", "failed_fixture": fixture,
                "error_type": type(error).__name__, "credentials": contracts[channel]["credentials"],
                "promotion_eligible": False,
            }
            if isinstance(error, IncompleteFixtureError):
                failure["reason"] = str(error)[:300]
            rows.append(failure)
            continue
        if channel in INVENTORY_BENCHMARKS:
            measurement, expected = INVENTORY_BENCHMARKS[channel]
            measured = set(first["inventory_keys"])
            true_positives = len(measured & expected)
            false_positives = len(measured - expected) + len(clean["inventory_keys"])
            reproducible = first["inventory_records"] == repeated["inventory_records"]
            rows.append({
                "channel": channel, "tool_version": OTHER_PINS[channel], "measurement": measurement,
                "seeded_expected": len(expected), "seeded_detected": len(measured),
                "true_positives": true_positives, "false_negatives": len(expected - measured),
                "false_positives": false_positives, "held_out_rules": [],
                "precision": true_positives / max(1, true_positives + false_positives),
                "recall": true_positives / len(expected), "reproducible": reproducible,
                "runs": [first_metrics, repeated_metrics, clean_metrics],
                "network_policy": contracts[channel]["network"], "credentials": contracts[channel]["credentials"],
                "license": contracts[channel]["license"], "cost": contracts[channel]["cost"],
                "promotion_eligible": measured == expected and false_positives == 0 and reproducible
                                      and contracts[channel]["credentials"] == "none",
            })
            continue
        first_keys = canonical(first.get("findings", []))
        repeat_keys = canonical(repeated.get("findings", []))
        clean_keys = canonical(clean.get("findings", []))
        for key in first_keys:
            all_keys.setdefault(key, set()).add(channel)
        row = {
            "channel": channel,
            "tool_version": (PINS[channel][2] if channel in PINS else
                             NPM_PINS[channel][1] if channel in NPM_PINS else OTHER_PINS[channel]),
            "seeded_expected": 1, "seeded_detected": len(first_keys),
            "true_positives": min(1, len(first_keys)),
            "false_negatives": max(0, 1 - len(first_keys)),
            "false_positives": len(clean_keys),
            "held_out_rules": sorted({str(key[0]) for key in clean_keys}),
            "precision": round(1 / (1 + len(clean_keys)), 4) if first_keys else 0.0,
            "recall": 1.0 if first_keys else 0.0,
            "reproducible": first_keys == repeat_keys,
            "runs": [first_metrics, repeated_metrics, clean_metrics],
            "network_policy": contracts[channel]["network"],
            "credentials": contracts[channel]["credentials"],
            "license": contracts[channel]["license"],
            "cost": contracts[channel]["cost"],
        }
        row["promotion_eligible"] = (row["recall"] == 1 and row["false_positives"] == 0
                                     and row["reproducible"] and row["credentials"] == "none")
        expected_rule = SEEDED_RULES.get(channel)
        if expected_rule and not any(key[0] == expected_rule for key in first_keys):
            row.update(missing_rule=expected_rule, true_positives=0, false_negatives=1,
                       precision=0.0, recall=0.0, promotion_eligible=False)
        rows.append(row)
    for row in rows:
        if "seeded_detected" not in row or row.get("measurement"):
            continue
        own = {key for key, channels in all_keys.items() if channels == {row["channel"]}}
        row["unique_seeded_findings"] = len(own)
    return {
        "schema_version": "scanner-evaluation-v1",
        "catalog": identity(),
        "corpus": "offline-seeded-and-held-out-v1",
        "thresholds": {"recall": 1.0, "false_positives": 0, "reproducible": True,
                       "credentials": "none"},
        "channels": rows,
        "summary": {"evaluated": len(rows),
                    "promotion_eligible": sum(row["promotion_eligible"] for row in rows)},
        "limitations": [
            "The bounded corpus validates adapter behavior; it is not a population estimate for arbitrary repositories.",
            "Network destinations are governed by the job contract; this harness records policy and does not packet-capture traffic.",
            "Resource values are host-specific and are used for regression comparison, not universal capacity promises.",
        ],
    }


def verify_repository_architecture() -> list[dict]:
    checks = (
        ("ext-tach", tach, ROOT / "tach.toml"),
        ("ext-import-linter", import_linter, ROOT / ".importlinter"),
    )
    results = []
    with tempfile.TemporaryDirectory(prefix="repository-architecture-") as directory:
        for channel, scan, policy in checks:
            if not policy.is_file():
                raise ValueError(f"{channel} is missing the dashboard's reviewed source policy")
            native = Path(directory) / f"{channel}.json"
            findings = scan([], ROOT, native, policy)
            results.append({"channel": channel, "policy": policy.name, "findings": len(findings)})
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=ROOT / "tests/scanner_benchmark")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    if args.install:
        install()
    result = evaluate(args.corpus)
    result["repository_architecture"] = verify_repository_architecture()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if any(row["findings"] for row in result["repository_architecture"]):
        raise SystemExit("the dashboard violates its checked-in Python architecture policy")
    if result["summary"]["promotion_eligible"] != result["summary"]["evaluated"]:
        failures = [
            {key: row[key] for key in ("channel", "seeded_detected", "false_positives", "held_out_rules",
                                       "reproducible", "credentials", "promotion_eligible", "execution_status",
                                       "failed_fixture", "error_type", "reason", "missing_rule") if key in row}
            for row in result["channels"] if not row["promotion_eligible"]
        ]
        print(json.dumps({"failed_scanner_evaluations": failures}, sort_keys=True), file=sys.stderr)
        raise SystemExit("one or more scanner portfolio engines missed promotion thresholds")


if __name__ == "__main__":
    main()
