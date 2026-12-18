"""Build the bounded, publication-time project overview document."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import PurePosixPath

from scripts.code_analysis.finding_trust import effective_state, evaluation_time, trust_for_read
from scripts.code_analysis.status_contract import is_complete


def _count_entries(values, *, limit: int | None = None):
    rows = [{"label": str(label), "count": count}
            for label, count in Counter(values).most_common() if label]
    return rows[:limit] if limit else rows


def _directory(path: str) -> str:
    if not path:
        return "Unlocated"
    parent = str(PurePosixPath(path).parent)
    return "(root)" if parent == "." else parent


def build_project_overview(report: dict, findings: list[dict]) -> dict:
    """Derive a compact overview exclusively from normalized public evidence."""
    findings = [{**row, "evidence": trust_for_read(row)} for row in findings]
    channels = [row for row in report.get("channels", []) if isinstance(row, dict)]
    incomplete = [str(row.get("name") or row.get("channel") or "Unknown scanner")
                  for row in channels if not is_complete(row.get("status"))]
    severity = [str(row.get("severity") or "UNKNOWN") for row in findings]
    categories = [str(row.get("category") or "Uncategorized") for row in findings]
    scanners = [str(value) for row in findings for value in set(row.get("scanners") or [])]
    rules = [str(value) for row in findings
             for value in (row.get("rules") or ["Rule unavailable"])]
    directories = [_directory(str(row.get("file") or "")) for row in findings]
    overlap = ["3+ scanners" if len(set(row.get("scanners") or [])) >= 3
               else f"{max(1, len(set(row.get('scanners') or [])))} scanner"
               for row in findings]
    located = sum(bool(row.get("file") and row.get("line")) for row in findings)
    evaluated_at = str(report.get("report_generation_timestamp") or report.get("generated_at") or "")
    as_of = evaluation_time(report)
    states = [effective_state(row["evidence"], now=as_of) for row in findings]
    classifications = [str((row.get("evidence") or {}).get("source_classification") or "unknown")
                       for row in findings]

    severity_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
    priority = sorted(findings, key=lambda row: (
        severity_rank.get(str(row.get("severity") or "UNKNOWN").upper(), 9),
        str(row.get("file") or ""), int(row.get("line") or 0), str(row.get("id") or ""),
    ))[:8]
    priority_findings = [{**{key: row.get(key) for key in (
        "id", "severity", "category", "message", "file", "line", "scanners", "rules", "evidence",
    )}, "evidence_evaluated_at": evaluated_at} for row in priority]

    clusters: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in findings:
        directory = _directory(str(row.get("file") or ""))
        for rule in row.get("rules") or ["Rule unavailable"]:
            clusters[(str(rule), directory)].append(row)
    investigation_clusters = []
    for (rule, directory), rows in sorted(clusters.items(), key=lambda item: (-len(item[1]), item[0])):
        if len(rows) < 2:
            continue
        investigation_clusters.append({
            "rule": rule,
            "directory": directory,
            "finding_count": len(rows),
            "file_count": len({str(row.get("file") or "") for row in rows}),
            "finding_ids": [str(row.get("id") or "") for row in rows[:20]],
        })
        if len(investigation_clusters) == 8:
            break

    return {
        "schema_version": "project-overview-v2",
        "analyzed_sha": report.get("analyzed_sha"),
        "generated_at": report.get("report_generation_timestamp") or report.get("generated_at"),
        "findings": {
            "total": len(findings),
            "observations": int(report.get("observation_count") or 0),
            "critical": severity.count("CRITICAL"),
            "high": severity.count("HIGH"),
            "located": located,
            "observed": states.count("observed"),
            "reproduced": states.count("reproduced"),
            "confirmed": states.count("confirmed"),
            "disputed": states.count("disputed"),
            "false_positive": states.count("false_positive"),
            "accepted_risk": states.count("accepted_risk"),
            "incomplete": states.count("incomplete"),
            "fixed": states.count("fixed"),
            "regressed": states.count("regressed"),
            "gate_candidates": sum(bool((row.get("evidence") or {}).get("gate_candidate"))
                                   for row in findings),
        },
        "coverage": {
            "completed": sum(is_complete(row.get("status")) for row in channels),
            "total": len(channels),
            "publication_gate_satisfied": bool(report.get("publication_gate", {}).get("satisfied")),
            "incomplete_channels": incomplete,
        },
        "distributions": {
            "severity": _count_entries(severity),
            "category": _count_entries(categories, limit=12),
            "scanner": _count_entries(scanners, limit=12),
            "rule": _count_entries(rules, limit=12),
            "directory": _count_entries(directories, limit=12),
            "scanner_overlap": _count_entries(overlap),
            "evidence_state": _count_entries(states),
            "source_classification": _count_entries(classifications),
        },
        "priority_findings": priority_findings,
        "investigation_clusters": investigation_clusters,
    }
