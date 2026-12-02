"""Evaluate scheduled dependency maintenance separately from launcher success.

The health snapshot is intentionally repository operational evidence, not scanner
evidence. It reads GitHub metadata only, never executes analyzed source, and never
receives vendor or publication credentials.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, cast

from scripts.code_analysis import github_service as github
from scripts.code_analysis.executable_surface import relevant, runtime_status, validate as validate_workflow_definition

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POLICY = ROOT / "config" / "code-analysis" / "maintenance-policy.json"
DEFAULT_OUTPUT = Path("maintenance-health.json")
ALERT_MARKER = "<!-- maintenance-health:v1 -->"
FAILED_CONCLUSIONS = {
    "action_required", "cancelled", "failure", "startup_failure", "stale", "timed_out",
}


def _object(value: object, context: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise TypeError(f"{context} must be an object")
    return cast(dict[str, Any], value)


def _objects(value: object, context: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise TypeError(f"{context} must be a list")
    return [_object(row, f"{context} row") for row in value]


def instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("maintenance timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def hours(delta: timedelta) -> float:
    return round(delta.total_seconds() / 3600, 2)


def expected_at_or_before(moment: datetime, schedule: dict[str, Any]) -> datetime:
    candidate = moment.astimezone(timezone.utc).replace(
        hour=int(schedule["hour_utc"]), minute=int(schedule["minute_utc"]),
        second=0, microsecond=0,
    )
    kind = schedule.get("kind")
    if kind == "daily":
        return candidate - timedelta(days=1) if candidate > moment else candidate
    if kind == "weekly":
        weekday = int(schedule["weekday_utc"])
        candidate -= timedelta(days=(candidate.weekday() - weekday) % 7)
        return candidate - timedelta(days=7) if candidate > moment else candidate
    raise ValueError(f"unsupported maintenance schedule kind: {kind!r}")


def _latest(rows: list[dict[str, Any]], field: str = "created_at") -> dict[str, Any] | None:
    usable = [row for row in rows if isinstance(row.get(field), str)]
    return max(usable, key=lambda row: instant(cast(str, row[field]))) if usable else None


def cadence(lane: dict[str, Any], runs: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
    ordered = sorted(
        (row for row in runs if isinstance(row.get("created_at"), str)),
        key=lambda row: instant(cast(str, row["created_at"])), reverse=True,
    )
    problems: list[str] = []
    latest = ordered[0] if ordered else None
    expected = expected_at_or_before(now, _object(lane["schedule"], "lane schedule"))
    delay_limit = timedelta(hours=float(lane["max_start_delay_hours"]))
    if latest is None:
        problems.append("no scheduled invocation is retained")
        return {"status": "missing", "expected_at": iso(expected), "problems": problems,
                "last_run": None, "start_delay_hours": None, "largest_gap_hours": None}

    created = instant(cast(str, latest["created_at"]))
    age = now - created
    scheduled_for_run = expected_at_or_before(created, _object(lane["schedule"], "lane schedule"))
    start_delay = created - scheduled_for_run
    stale = age > timedelta(hours=float(lane["freshness_hours"]))
    if stale:
        problems.append(f"last scheduled invocation is {hours(age)} hours old")
    missing_expected = now > expected + delay_limit and created < expected
    if missing_expected:
        problems.append(f"expected invocation at {iso(expected)} is missing")
    started_late = start_delay > delay_limit
    if started_late:
        problems.append(f"latest invocation started {hours(start_delay)} hours after schedule")
    conclusion = latest.get("conclusion")
    run_status = latest.get("status")
    running = run_status in {"queued", "in_progress", "pending", "requested", "waiting"}
    if run_status != "completed" and not running:
        problems.append(f"latest launcher is {run_status}/{conclusion or 'pending'}")
    elif run_status == "completed" and conclusion != "success":
        problems.append(f"latest launcher is completed/{conclusion or 'pending'}")

    gaps = [
        instant(cast(str, newer["created_at"])) - instant(cast(str, older["created_at"]))
        for newer, older in zip(ordered, ordered[1:])
    ]
    largest_gap = max(gaps, default=timedelta(0))
    gap_limit = lane.get("max_gap_hours")
    if gap_limit is not None and largest_gap > timedelta(hours=float(gap_limit)):
        problems.append(f"observed invocation gap reached {hours(largest_gap)} hours")
    if run_status != "completed":
        status = "running" if run_status in {"queued", "in_progress", "pending", "requested", "waiting"} else "failed"
    elif conclusion != "success":
        status = "failed"
    elif stale or missing_expected:
        status = "missing"
    elif started_late or (gap_limit is not None and largest_gap > timedelta(hours=float(gap_limit))):
        status = "delayed"
    else:
        status = "healthy"
    return {
        "status": status,
        "expected_at": iso(expected),
        "problems": problems,
        "last_run": {
            "id": latest.get("id"), "status": latest.get("status"),
            "conclusion": conclusion, "created_at": latest.get("created_at"),
            "updated_at": latest.get("updated_at"), "html_url": latest.get("html_url"),
            "evidence_kind": latest.get("evidence_kind", "workflow_run"),
        },
        "start_delay_hours": hours(start_delay),
        "largest_gap_hours": hours(largest_gap) if gaps else None,
    }


def candidate_cadence(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Represent native Dependabot candidate creation as observable schedule evidence.

    GitHub does not expose native version-update jobs as Actions workflow runs. A
    candidate created on the configured cycle is therefore the positive evidence;
    an absent candidate remains explicit instead of inventing launcher success.
    """
    return [
        {
            "id": pull.get("number"),
            "status": "completed",
            "conclusion": "success",
            "created_at": pull.get("created_at"),
            "updated_at": pull.get("updated_at"),
            "html_url": pull.get("html_url"),
            "evidence_kind": "candidate",
        }
        for pull in candidates
        if isinstance(pull.get("created_at"), str)
    ]


def current_candidate(candidates: list[dict[str, Any]],
                      cadence_result: dict[str, Any]) -> dict[str, Any] | None:
    """Keep open debt visible; correlate closed candidates to the latest cycle."""
    open_candidates = [pull for pull in candidates if pull.get("state") == "open"]
    if open_candidates:
        return _latest(open_candidates, "updated_at")
    last_run = cadence_result.get("last_run")
    if not isinstance(last_run, dict) or not isinstance(last_run.get("created_at"), str):
        return None
    cycle_start = instant(cast(str, last_run["created_at"])) - timedelta(hours=1)
    current = [
        pull for pull in candidates
        if isinstance(pull.get("updated_at"), str)
        and instant(cast(str, pull["updated_at"])) >= cycle_start
    ]
    return _latest(current, "updated_at")


def candidate_state(lane: dict[str, Any], pull: dict[str, Any] | None,
                    now: datetime) -> dict[str, Any]:
    if pull is None:
        return {"status": "no_op", "problems": [], "pull_request": None,
                "required_checks": {}}
    required = [str(name) for name in lane.get("required_checks", [])]
    observed: dict[str, str] = {}
    for check in _objects(pull.get("check_runs", []), "check runs"):
        name = check.get("name")
        if not isinstance(name, str) or name not in required:
            continue
        observed[name] = str(check.get("conclusion") or check.get("status") or "pending")
    missing = [name for name in required if name not in observed]
    failed = sorted(name for name, state in observed.items() if state in FAILED_CONCLUSIONS)
    pending = sorted(name for name, state in observed.items()
                     if state not in FAILED_CONCLUSIONS and state not in {"success", "neutral", "skipped"})
    created = instant(cast(str, pull["created_at"]))
    age = now - created
    merged = pull.get("merged_at")
    state = pull.get("state")
    problems: list[str] = []
    if merged:
        status = "merged"
    elif state == "closed":
        status = "superseded"
    elif failed:
        status = "validation_failed"
    elif missing or pending:
        status = "blocked"
    else:
        status = "candidate_opened"

    if status in {"validation_failed", "blocked"} and age > timedelta(hours=float(lane["triage_hours"])):
        problems.append(
            f"candidate has awaited successful required checks for {hours(age)} hours"
        )
    if state == "open" and age > timedelta(hours=float(lane["candidate_max_age_hours"])):
        problems.append(f"candidate has remained open for {hours(age)} hours")
    if status == "validation_failed":
        problems.append("required validation checks failed")
    if status == "superseded":
        problems.append("candidate closed without merge or immutable adoption")
    return {
        "status": status,
        "problems": problems,
        "required_checks": {"observed": observed, "missing": missing,
                            "failed": failed, "pending": pending},
        "pull_request": {
            "number": pull.get("number"), "state": state, "created_at": pull.get("created_at"),
            "updated_at": pull.get("updated_at"), "merged_at": merged,
            "head_sha": _object(pull.get("head", {}), "pull head").get("sha"),
            "head_ref": _object(pull.get("head", {}), "pull head").get("ref"),
            "html_url": pull.get("html_url"), "age_hours": hours(age),
        },
    }


def tooling_pending(root: Path = ROOT) -> tuple[bool, str]:
    projects = json.loads((root / ".github" / "code-analysis" / "projects.json").read_text(encoding="utf-8"))
    pin = projects.get("tooling_sha")
    if not isinstance(pin, str) or len(pin) != 40:
        raise ValueError("configured tooling SHA is not immutable")
    definition = validate_workflow_definition(projects.get("workflow_definition"))
    git = "git"
    subprocess.run([git, "cat-file", "-e", f"{pin}^{{commit}}"], cwd=root, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    changed = set(subprocess.check_output([git, "diff", "--name-only", pin, "HEAD"],
                                         cwd=root, text=True).splitlines())
    definition_changed = subprocess.check_output(
        [git, "diff", "--name-only", definition["sha"], "HEAD"], cwd=root, text=True,
    ).splitlines()
    changed.update(definition_changed)
    status, _reason, _observed = runtime_status(root, definition, subprocess.check_output(
        [git, "rev-parse", "HEAD"], cwd=root, text=True,
    ).strip())
    pending = sorted(path for path in changed if relevant(path))
    if status != "valid":
        pending.append("<workflow-definition-identity>")
    return bool(pending), pin


def evaluate(policy: dict[str, Any], runs: dict[str, list[dict[str, Any]]],
             pulls: list[dict[str, Any]], now: datetime, *,
             pending_tooling: bool = False, tooling_sha: str | None = None,
             repository: str = "") -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for lane in _objects(policy.get("lanes"), "maintenance lanes"):
        lane_id = str(lane["id"])
        prefix = str(lane["candidate_prefix"])
        candidates = [pull for pull in pulls
                      if str(_object(pull.get("head", {}), "pull head").get("ref", "")).startswith(prefix)]
        lane_runs = (candidate_cadence(candidates)
                     if lane.get("cadence_source") == "candidate"
                     else runs.get(lane_id, []))
        cadence_result = cadence(lane, lane_runs, now)
        pull = current_candidate(candidates, cadence_result)
        outcome = candidate_state(lane, pull, now)
        if lane_id == "tooling-rollout" and pull is None:
            outcome["status"] = "pending_candidate" if pending_tooling else "adopted"
            outcome["tooling_sha"] = tooling_sha
            if pending_tooling:
                outcome["problems"].append("validated tooling changes are not represented by a rollout PR")
        elif lane_id == "tooling-rollout" and outcome["status"] == "merged":
            head_ref = str(_object(outcome["pull_request"], "tooling pull request").get("head_ref", ""))
            promoted_sha = head_ref.removeprefix(str(lane["candidate_prefix"]))
            outcome["candidate_status"] = "merged"
            outcome["tooling_sha"] = tooling_sha
            if promoted_sha == tooling_sha:
                outcome["status"] = "adopted"
            else:
                outcome["problems"].append(
                    "merged rollout candidate does not match the configured immutable tooling SHA"
                )
        problems = [*cadence_result["problems"], *outcome["problems"]]
        if problems:
            lane_status = "needs_attention"
        elif outcome["status"] == "blocked" or cadence_result["status"] == "running":
            lane_status = "in_progress"
        else:
            lane_status = "healthy"
        results.append({
            "id": lane_id, "name": lane["name"], "cadence": cadence_result,
            "outcome": outcome, "status": lane_status,
            "problems": problems,
        })
    unhealthy = [row["id"] for row in results if row["status"] == "needs_attention"]
    in_progress = [row["id"] for row in results if row["status"] == "in_progress"]
    status = "needs_attention" if unhealthy else "in_progress" if in_progress else "healthy"
    return {
        "schema_version": "maintenance-health-v1",
        "generated_at": iso(now),
        "repository": repository,
        "status": status,
        "unhealthy_lanes": unhealthy,
        "in_progress_lanes": in_progress,
        "lanes": results,
    }


def _api_list(path: str, context: str) -> list[dict[str, Any]]:
    return _objects(github.api(path), context)


def _workflow_runs(repo: str, lane: dict[str, Any]) -> list[dict[str, Any]]:
    if lane.get("cadence_source") == "candidate":
        return []
    event = lane["event"]
    workflow = lane.get("workflow")
    if workflow:
        response = github.api_object(
            f"repos/{repo}/actions/workflows/{workflow}/runs?event={event}&per_page=20"
        )
        return _objects(response.get("workflow_runs"), f"{lane['id']} workflow runs")
    response = github.api_object(f"repos/{repo}/actions/runs?event={event}&per_page=100")
    name = lane.get("workflow_name")
    return [row for row in _objects(response.get("workflow_runs"), "repository workflow runs")
            if row.get("name") == name]


def _pulls(repo: str) -> list[dict[str, Any]]:
    rows = _api_list(
        f"repos/{repo}/pulls?state=all&sort=updated&direction=desc&per_page=100",
        "maintenance pull requests",
    )
    prefixes = ("scanner-updates/", "tooling-rollout/", "dependabot/")
    relevant_rows: list[dict[str, Any]] = []
    retained_closed: set[str] = set()
    for row in rows:
        ref = str(_object(row.get("head", {}), "pull head").get("ref", ""))
        prefix = next((item for item in prefixes if ref.startswith(item)), None)
        if prefix is None:
            continue
        if row.get("state") == "open" or prefix not in retained_closed:
            relevant_rows.append(row)
            if row.get("state") != "open":
                retained_closed.add(prefix)

    selected: list[dict[str, Any]] = []
    for row in relevant_rows:
        detail = github.api_object(f"repos/{repo}/pulls/{row['number']}")
        sha = _object(detail.get("head", {}), "pull head").get("sha")
        if not isinstance(sha, str) or not sha:
            raise ValueError(f"maintenance pull request {row['number']} has no head SHA")
        checks = github.api_object(f"repos/{repo}/commits/{sha}/check-runs?per_page=100")
        detail["check_runs"] = _objects(checks.get("check_runs"), "pull check runs")
        selected.append(detail)
    return selected


def live_snapshot(policy: dict[str, Any], repo: str, now: datetime) -> dict[str, Any]:
    pulls = _pulls(repo)
    lane_runs = {str(lane["id"]): _workflow_runs(repo, lane)
                 for lane in _objects(policy.get("lanes"), "maintenance lanes")}
    pending, pin = tooling_pending()
    return evaluate(policy, lane_runs, pulls, now, pending_tooling=pending,
                    tooling_sha=pin, repository=repo)


def summary(snapshot: dict[str, Any]) -> str:
    lines = [
        "## Scheduled maintenance health",
        "",
        f"Overall: **{str(snapshot['status']).replace('_', ' ')}**",
        "",
        "| Lane | Cadence | Outcome | Last cadence evidence |",
        "| --- | --- | --- | --- |",
    ]
    for lane in _objects(snapshot.get("lanes"), "snapshot lanes"):
        cadence_result = _object(lane["cadence"], "cadence")
        outcome = _object(lane["outcome"], "outcome")
        last_run = cadence_result.get("last_run")
        last = "none"
        if last_run:
            evidence = _object(last_run, "last run")
            last = f"{evidence.get('created_at')} ({evidence.get('evidence_kind', 'workflow_run')})"
        lines.append(
            f"| {lane['name']} | {cadence_result['status']} | {outcome['status']} | {last} |"
        )
    problems = [f"- **{lane['name']}:** {problem}"
                for lane in _objects(snapshot.get("lanes"), "snapshot lanes")
                for problem in lane.get("problems", [])]
    lines.extend(["", "### Actionable findings", "", *(problems or ["- None."])])
    return "\n".join(lines) + "\n"


def alert_body(snapshot: dict[str, Any]) -> str:
    return (
        ALERT_MARKER + "\n\n" + summary(snapshot) + "\n"
        "This issue is maintained by `maintenance-health.yml`. Launcher completion, candidate "
        "validation, merge, and tooling adoption are intentionally separate states. Resolve the "
        "underlying failed check or missing cadence; do not bypass branch protection.\n"
    )


def publish_alert(policy: dict[str, Any], snapshot: dict[str, Any], repo: str) -> None:
    alert = _object(policy.get("alert"), "maintenance alert policy")
    title = str(alert["title"])
    issues = _api_list(
        f"repos/{repo}/issues?state=all&labels=dependencies&per_page=100",
        "maintenance alert issues",
    )
    matches = [
        row for row in issues
        if row.get("title") == title
        and "pull_request" not in row
        and ALERT_MARKER in str(row.get("body", ""))
    ]
    current = matches[0] if matches else None
    if snapshot.get("status") != "needs_attention":
        if current and current.get("state") == "open":
            github.api(f"repos/{repo}/issues/{current['number']}",
                       {"state": "closed", "state_reason": "completed"}, "PATCH")
        return
    payload = {"title": title, "body": alert_body(snapshot), "labels": alert["labels"]}
    if current:
        payload["state"] = "open"
        github.api(f"repos/{repo}/issues/{current['number']}", payload, "PATCH")
    else:
        github.api(f"repos/{repo}/issues", payload)


def load_policy(path: Path) -> dict[str, Any]:
    policy = _object(json.loads(path.read_text(encoding="utf-8")), "maintenance policy")
    if policy.get("schema_version") != "maintenance-policy-v1":
        raise ValueError("unsupported maintenance policy")
    _objects(policy.get("lanes"), "maintenance lanes")
    return policy


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("evaluate", "publish", "assert"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    args = parser.parse_args()
    policy = load_policy(DEFAULT_POLICY)
    if args.command == "evaluate":
        if not args.repository:
            raise SystemExit("--repository or GITHUB_REPOSITORY is required")
        snapshot = live_snapshot(policy, args.repository, datetime.now(timezone.utc))
        args.output.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
        rendered = summary(snapshot)
        print(rendered, end="")
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_path:
            with Path(summary_path).open("a", encoding="utf-8") as handle:
                handle.write(rendered)
        return
    snapshot = _object(json.loads(args.output.read_text(encoding="utf-8")), "health snapshot")
    if args.command == "publish":
        if not args.repository:
            raise SystemExit("--repository or GITHUB_REPOSITORY is required")
        publish_alert(policy, snapshot, args.repository)
    elif snapshot.get("status") == "needs_attention":
        raise SystemExit("scheduled dependency maintenance requires attention")


if __name__ == "__main__":
    main()
