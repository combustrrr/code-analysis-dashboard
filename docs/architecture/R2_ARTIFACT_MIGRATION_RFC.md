# Deprecated RFC: Cloudflare R2 Artifact Migration

Status: **Deprecated**

Last reviewed: 2026-12-02

Superseded by: [ADR-0005](../decisions/0005-r2-current-report-storage.md), the
[system overview](SYSTEM_OVERVIEW.md), and the operational
[migration boundary](../MIGRATION.md).

This page preserves the original temporary-artifact-broker proposal. It is not a
runbook and must not be used to provision credentials, buckets, or workflows. The
deployed service stores current report assets and temporary producer artifacts in R2
under the accepted repository-qualified storage contract; GitHub Actions artifacts
remain separate execution evidence. The secret names and direct AWS CLI design below
were proposal inputs, not the authoritative deployed contract.

## 1. Problem Statement
At the time of this proposal, the Code Analysis Dashboard orchestrated many parallel
security scanners (SAST, AI agents, SCA, and related channels).
Each scanner produces distinct reporting evidence (e.g., `.sarif` files, `.json` logs, and SQLite databases). 

The proposal assumed orchestration relied on GitHub Actions' native artifact system
(`actions/upload-artifact` and `actions/download-artifact`). It identified three
potential bottlenecks:
1. **Storage Limits:** GitHub's free tier caps artifact storage at 500MB per private repository. 15+ scanners easily exceed this limit, causing pipeline failures.
2. **Execution Latency:** GitHub compresses artifacts into `.zip` files during upload and decompresses them during download. This I/O overhead wastes billable execution minutes.
3. **Pagination Overhead:** The orchestrator (`source_identity.py`) must paginate through the GitHub REST API to locate and download dozens of separate artifact ZIPs, which is prone to rate-limiting and network latency.

## 2. Proposed Architecture (Hybrid Artifact Storage)
The proposal recommended migrating the temporary artifact brokering layer to
**Cloudflare R2** while keeping CI/CD orchestration on GitHub Actions.

Cloudflare R2 provides a generous 10GB free tier, zero egress fees, and full AWS S3 API compatibility. 

### 2.1 Workflow Generation Changes (`generate_source_workflow.py`)
Instead of emitting `actions/upload-artifact` steps, the workflow generator will inject native AWS CLI commands into the parallel runner jobs.

**Old Flow:**
```yaml
- uses: actions/upload-artifact@v4
  with:
    name: scanner-output
    path: results.sarif
```

**New Flow (R2 Broker):**
```yaml
- name: Upload scanner-output to Cloudflare R2
  env:
    AWS_ACCESS_KEY_ID: ${{ secrets.R2_ACCESS_KEY }}
    AWS_SECRET_ACCESS_KEY: ${{ secrets.R2_SECRET_KEY }}
    AWS_DEFAULT_REGION: auto
    AWS_ENDPOINT_URL: https://${{ secrets.R2_ACCOUNT_ID }}.r2.cloudflarestorage.com
  run: |
    aws s3 cp /tmp/r2-upload/ s3://${{ secrets.R2_BUCKET_NAME }}/${{ github.run_id }}/${{ github.run_attempt }}/scanner-output/ \
      --recursive --exclude "*" --include "*.sarif" --include "*.json"
```

### 2.2 Orchestrator Assembly Changes (`source_identity.py`)
The aggregator job no longer needs to query the GitHub REST API for artifact metadata. Because the R2 bucket structure is strictly partitioned by `${{ github.run_id }}/${{ github.run_attempt }}/`, the aggregator can perform a single, high-speed directory sync.

**New Sync Logic:**
```python
subprocess.run([
    "aws", "s3", "sync", 
    f"s3://{bucket}/{run}/{attempt}/", 
    ".hosted/artifacts/",
    "--endpoint-url", f"https://{account}.r2.cloudflarestorage.com"
])
```

## 3. Data Lifecycle & Cost Management
The proposal used the following lifecycle assumptions. Free-tier availability and price
are external constraints, not guarantees:
- **Ephemeral Storage:** R2 is *only* used for temporary brokering between the parallel jobs and the aggregator job (a lifespan of ~5 minutes).
- **Lifecycle Rule:** An automated Bucket Lifecycle Rule must be configured in the Cloudflare Dashboard to permanently delete all objects in this bucket older than 1 day.
- **Historical permanent-state proposal:** The proposal placed the final aggregated
  state in a dashboard hosting bucket/KV. That design was not adopted as written; use
  ADR-0005 and the system overview for current storage.

## 4. Security & Authentication
The proposal named the following credentials. Do not provision them from this deprecated
page; use the current secret manifest and secret-management runbook:
- `R2_ACCESS_KEY`: A scoped Cloudflare API token with Object Read/Write access.
- `R2_SECRET_KEY`: The accompanying secret key.
- `R2_ACCOUNT_ID`: The Cloudflare Account ID.
- `R2_BUCKET_NAME`: The target bucket name (e.g., `code-analysis-artifacts`).
