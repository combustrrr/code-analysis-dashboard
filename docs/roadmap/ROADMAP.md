# Code Analysis Dashboard - Roadmap & Architectural Improvements

Status: **Proposed** (section lifecycle labels distinguish current baselines from future work)

Last reviewed: 2026-12-02

This document outlines planned improvements to scale the dashboard, increase security coverage, and mitigate CI/CD resource bottlenecks.

## Current boundary

The service-owned Agentic-Kibana fork and dashboard self-analysis are deployed with GitHub Actions for scanner execution,
Cloudflare Workers for authentication/API delivery, and Cloudflare R2 for temporary
producer artifacts and current report assets. The roadmap below is future work, not a
description of capabilities currently promised to users.

Priority order:

1. Keep the active fork path reliable and truthful; defer upstream Kavach onboarding to
   issue #194 while preserving publication/channel evidence,
   preserve read-only source boundaries, and keep free-tier limits.
2. Add triage and suppression only with durable audit history and explicit policy review.
3. Expand scanner coverage through isolated, contract-tested adapters.
4. Consider DAST/mobile analysis, compliance views, and broader onboarding only after
   quota, authorization, and isolation acceptance is proven.

## 1. Scanner Expansion (Defense-in-Depth) - Planned
To further increase coverage beyond the currently integrated AI agents (Codex, Flounder, Alibaba OCR, VulnAgent) and standard SAST tools, we plan to integrate more scanners from custom and external sources. 

**Targeted Expansion Areas:**
- **Software Composition Analysis (SCA):** Tools like OSV-Scanner or Dependency-Track to deeply map transitive dependency vulnerabilities.
- **Dynamic Analysis (DAST) / API Security:** Incorporating active fuzzing tools (e.g., ZAP, Kiterunner) for live endpoint testing.
- **Mobile Security:** Frameworks like MobSF for Android/iOS target repositories.
- **Custom Source Scanners:** Proprietary or internal scripts and linters tailored to specific codebase architectures.

All new tools will follow the established pipeline: `Workflow Execution -> SARIF/JSON Output -> Python Normalizer -> Unified Dashboard State`.

## 2. Artifact storage - Current baseline, maintenance only

The R2 migration is no longer a future roadmap feature. ADR-0005 accepts R2 for
repository-qualified current report assets and temporary producer artifacts; GitHub
Actions artifacts remain separate execution evidence. The authoritative limits,
retention, compatibility, and credential boundaries live in the
[system overview](../architecture/SYSTEM_OVERVIEW.md),
[data-handling inventory](../architecture/DATA_HANDLING_INVENTORY.md), and
[migration guide](../MIGRATION.md).

Future storage work must start from measured capacity, latency, and cost evidence. Free
tier availability is not guaranteed, and the deprecated original
[R2 RFC](../architecture/R2_ARTIFACT_MIGRATION_RFC.md) is not an operator procedure.


## 3. Triage & False Positive Suppression Engine (OWASP Alignment) - Planned
**The Problem:** Running 15+ scanners produces significant noise. Alert fatigue is the primary reason SAST deployments fail in enterprise environments (per OWASP guidelines).

**The Solution:**
We will implement a hybrid suppression engine to allow developers and security engineers to mute false positives:
- **Developer-Driven:** Support a .securityignore.yml configuration at the root of target repositories to ignore findings by path, rule, or hash.
- **Security-Driven:** Build a UI feature in the dashboard allowing security analysts to mark findings as "False Positive" or "Risk Accepted," suppressing them in all future runs.

## 4. Compliance and SLA Tracking - Planned
To enforce actionable security outcomes, we will track the remediation velocity of vulnerabilities.
- **Implementation:** Configure SLAs (e.g., Critical bugs must be fixed in 48 hours). 
- **Visibility:** Repositories violating SLAs will be flagged (color-coded red/amber) on the dashboard to immediately draw attention to non-compliant projects.

## 5. UI renovation - Deferred

Landing-page and application-shell visual renovation is intentionally postponed. It is
not required for the current correctness, supply-chain, or operational work and must be
delivered independently if resumed. See the
[deferred UI renovation record](DEFERRED_UI_RENOVATION.md) for scope and re-entry gates.
