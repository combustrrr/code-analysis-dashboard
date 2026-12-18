import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Alert, Button, Modal, Select, Tag } from "../ui";
import type { useLaunchAuth } from "../useLaunchAuth";
import {
  channelEvidenceReason,
  channelFindingCount,
  isCompleteChannelStatus,
} from "../analysisPresentation";
import {
  channelStatusCategory,
  channelStatusLabel,
} from "../channelStatusContract";
import {
  classifyPortfolio,
  deriveRepoSetup,
  type GovernanceStatus,
  type RepoProfile,
  type ScannerBucket,
  type ScannerPortfolio,
} from "../scannerPortfolio";

type Auth = ReturnType<typeof useLaunchAuth>;
type Channel = {
  channel: string;
  name: string;
  class: string;
  status: string;
  evidence_state?: string;
  evidence_source?: string;
  external_tools?: { name: string; version: string }[];
  findings: number | null;
  reason: string;
  workflow: string;
  ai_execution?: {
    execution_status: string;
    dlp_status?: string;
    budget_status?: string;
    provider_status?: string;
    finding_status?: string;
    model?: string;
    prompt_tokens?: number;
    completion_tokens?: number;
    estimated_usd?: string;
    actual_usd?: string;
    pricing_revision?: string;
    attempts?: number;
    redaction_count?: number;
    denial_reason?: string;
  };
};
type Report = {
  channels: Channel[];
  repo_profile?: RepoProfile;
  scanner_portfolio?: ScannerPortfolio;
  analysis_plan?: {
    policy?: {
      evaluation_date: string;
      source: { path: string; state: string; digest: string | null };
      decisions: {
        scanner_id: string;
        channel: string;
        decision: string;
        reason: string;
        org_locked: boolean;
        expires_at: string | null;
        options: Record<string, unknown> | null;
      }[];
    };
  };
};
export type CoverageFilters = {
  domain?: string;
  engine?: "deterministic" | "ai";
};
export function valuesForScope<T>(
  state: { scope: string; values: Record<string, T> },
  scope: string,
) {
  return state.scope === scope ? state.values : {};
}
const buckets: {
  key: ScannerBucket;
  title: string;
  description: string;
  open: boolean;
}[] = [
  {
    key: "active",
    title: "Active & Enabled",
    description:
      "Applicable scanners enabled automatically or through completed reviewed setup; execution outcome is shown separately.",
    open: true,
  },
  {
    key: "ready",
    title: "Ready to Unlock",
    description:
      "Applicable scanners waiting for an isolated key, repository configuration, or an approved service connection; configured controls remain here until reviewed run evidence is complete.",
    open: true,
  },
  {
    key: "not_applicable",
    title: "Not Applicable",
    description:
      "Catalog tools skipped from this immutable repository profile, with the exact reason retained for audit.",
    open: false,
  },
  {
    key: "roadmap",
    title: "Platform Roadmap",
    description:
      "Catalog tools whose reviewed platform adapter is not yet available.",
    open: false,
  },
];
const engineLabel = (value: string) =>
  value === "deterministic"
    ? "Deterministic"
    : value === "hybrid"
      ? "Hybrid"
      : "AI agent";
const evidenceLabels: Record<string, string> = {
  complete: "Complete",
  measured_zero: "Measured zero",
  partial: "Partial read",
  truncated: "Truncated",
  permission_denied: "Permission denied",
  rate_limited: "Rate limited",
  unavailable: "Unavailable",
  invalid: "Invalid evidence",
  operational_failure: "Operational failure",
  unknown: "Unknown",
};
const INITIAL_VISIBLE_CARDS = 12;
function ChannelEvidence({ channels }: { channels: Channel[] }) {
  const [selectedGroup, setSelectedGroup] = useState("");
  const [showAll, setShowAll] = useState(false);
  const groups = [
    {
      key: "complete",
      title: "Completed",
      rows: channels.filter((row) => isCompleteChannelStatus(row.status)),
    },
    {
      key: "attention",
      title: "Needs attention",
      rows: channels.filter((row) =>
        ["partial", "failed", "unknown"].includes(
          channelStatusCategory(row.status),
        ),
      ),
    },
    {
      key: "deferred",
      title: "Deferred or not applicable",
      rows: channels.filter(
        (row) => channelStatusCategory(row.status) === "not_run",
      ),
    },
    {
      key: "unavailable",
      title: "Unavailable",
      rows: channels.filter(
        (row) => channelStatusCategory(row.status) === "unavailable",
      ),
    },
  ].filter((group) => group.rows.length);
  const selected = groups.find((group) => group.key === selectedGroup);
  const visibleRows = selected
    ? showAll
      ? selected.rows
      : selected.rows.slice(0, INITIAL_VISIBLE_CARDS)
    : [];
  return (
    <section className="channel-evidence-inventory">
      <header>
        <span className="eyebrow">EXECUTION EVIDENCE</span>
        <h2>Analysis channels</h2>
        <p>
          {channels.length} report channels record execution outcomes. They are
          separate from catalog tools because one channel can execute or
          aggregate more than one tool. Open one outcome group at a time.
        </p>
      </header>
      <div className="channel-evidence-group-picker" role="group" aria-label="Execution channel outcome groups">
        {groups.map((group) => (
          <Button
            key={group.key}
            className={selectedGroup === group.key ? "channel-evidence-selected" : undefined}
            aria-expanded={selectedGroup === group.key}
            onClick={() => {
              setSelectedGroup((current) => current === group.key ? "" : group.key);
              setShowAll(false);
            }}
          >
            {group.title} ({group.rows.length})
          </Button>
        ))}
      </div>
      {selected && (
        <section className="coverage-group">
          <div className="coverage-group-heading">
            <h3>{selected.title}</h3>
            <span>{selected.rows.length}</span>
          </div>
          <div className="coverage-card-grid">
            {visibleRows.map((channel) => {
              const evidenceState = channel.channel.startsWith(
                "workflow-annotations",
              )
                ? channel.evidence_state || "unknown"
                : undefined;
              return (
                <article className="coverage-card" key={channel.channel}>
                  <div>
                    <strong>{channel.name}</strong>
                    <Tag className={`status-tag status-${channel.status}`}>
                      {channelStatusLabel(channel.status)}
                    </Tag>
                  </div>
                  <dl>
                    <div>
                      <dt>Class</dt>
                      <dd>{channel.class}</dd>
                    </div>
                    {channel.evidence_source === "EXTERNAL_SARIF" && (
                      <div>
                        <dt>Engine</dt>
                        <dd><Tag color="cyan">External SARIF</Tag></dd>
                      </div>
                    )}
                    <div>
                      <dt>Findings</dt>
                      <dd>
                        {channelFindingCount(channel.status, channel.findings)}
                      </dd>
                    </div>
                    {evidenceState && (
                      <div className="coverage-evidence-state">
                        <dt>Annotation evidence</dt>
                        <dd>
                          <Tag
                            className={`evidence-state evidence-${evidenceState}`}
                          >
                            {evidenceLabels[evidenceState] ||
                              evidenceState.replaceAll("_", " ")}
                          </Tag>
                        </dd>
                      </div>
                    )}
                  </dl>
                  {channel.external_tools?.length ? (
                    <p className="external-sarif-tools">
                      Customer-CI tools: {channel.external_tools.map((tool) => `${tool.name} ${tool.version}`).join(", ")}
                    </p>
                  ) : null}
                  <details>
                    <summary>Workflow and evidence limits</summary>
                    <p>
                      {channelEvidenceReason(channel.status, channel.reason)}
                    </p>
                    <code>{channel.workflow || channel.channel}</code>
                  </details>
                </article>
              );
            })}
          </div>
          {selected.rows.length > INITIAL_VISIBLE_CARDS && (
            <Button onClick={() => setShowAll((current) => !current)}>
              {showAll
                ? "Show fewer channels"
                : `Show all ${selected.rows.length} channels`}
            </Button>
          )}
        </section>
      )}
    </section>
  );
}

export default function CoverageTab({
  report,
  auth,
  projectId,
  canConfigure,
  filters,
  onFilters,
}: {
  report: Report;
  auth: Auth;
  projectId: string;
  canConfigure: boolean;
  filters: CoverageFilters;
  onFilters: (filters: CoverageFilters) => void;
}) {
  const governanceScope =
      auth.session && projectId
        ? `${projectId}\u0000${auth.session.token}`
        : "",
    [governanceState, setGovernanceState] = useState<{
      scope: string;
      values: Record<string, GovernanceStatus | undefined>;
    }>({ scope: "", values: {} }),
    [governanceErrorState, setGovernanceErrorState] = useState<{
      scope: string;
      values: Record<string, string>;
    }>({ scope: "", values: {} });
  const governance = valuesForScope(governanceState, governanceScope),
    governanceErrors = valuesForScope(
      governanceErrorState,
      governanceScope,
    );
  const [manageId, setManageId] = useState(""),
    [setupId, setSetupId] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  const [openBuckets, setOpenBuckets] = useState<Set<ScannerBucket>>(
      () => new Set(buckets.filter((bucket) => bucket.open).map((bucket) => bucket.key)),
    ),
    [expandedBuckets, setExpandedBuckets] = useState<Set<ScannerBucket>>(
      () => new Set(),
    );
  const governanceScopeRef = useRef(governanceScope);
  governanceScopeRef.current = governanceScope;
  const preliminary = useMemo(
    () =>
      report.scanner_portfolio && report.repo_profile
        ? classifyPortfolio(
            report.scanner_portfolio,
            report.repo_profile,
            report.channels,
            {},
            report.analysis_plan?.policy?.decisions || [],
          )
        : [],
    [report],
  );
  const governedIds = useMemo(
    () =>
      preliminary
        .filter(
          (tool) =>
            tool.state === "active" &&
            tool.setup_mode === "auth_or_byok_required",
        )
        .map((tool) => tool.tool_id),
    [preliminary],
  );
  useEffect(() => {
    setManageId("");
    setSetupId("");
    setNotice("");
    setBusy(false);
  }, [governanceScope]);
  useEffect(() => {
    let active = true;
    setGovernanceState({ scope: governanceScope, values: {} });
    setGovernanceErrorState({ scope: governanceScope, values: {} });
    if (!governanceScope || !governedIds.length)
      return () => {
        active = false;
      };
    void Promise.all(
      governedIds.map(async (scannerId) => {
        try {
          const value = await auth.api<GovernanceStatus>(
            `project-ai-governance?${new URLSearchParams({ project_id: projectId, scanner_id: scannerId })}`,
          );
          if (active)
            setGovernanceState((current) =>
              current.scope === governanceScope
                ? {
                    ...current,
                    values: { ...current.values, [scannerId]: value },
                  }
                : current,
            );
        } catch (reason) {
          if (active)
            setGovernanceErrorState((current) =>
              current.scope === governanceScope
                ? {
                    ...current,
                    values: {
                      ...current.values,
                      [scannerId]:
                        reason instanceof Error
                          ? reason.message
                          : "Governance status unavailable.",
                    },
                  }
                : current,
            );
        }
      }),
    );
    return () => {
      active = false;
    };
  }, [governanceScope, governedIds.join(",")]);
  const tools = useMemo(
    () =>
      report.scanner_portfolio && report.repo_profile
        ? classifyPortfolio(
            report.scanner_portfolio,
            report.repo_profile,
            report.channels,
            governance,
            report.analysis_plan?.policy?.decisions || [],
          )
        : [],
    [report, governance],
  );
  const domains = useMemo(
    () =>
      [...new Set(tools.map((tool) => tool.domain_group))].sort((left, right) =>
        left.localeCompare(right),
      ),
    [tools],
  );
  const visible = tools.filter(
    (tool) =>
      (!filters.domain || tool.domain_group === filters.domain) &&
      (!filters.engine ||
        (filters.engine === "deterministic"
          ? tool.engine_type === "deterministic"
          : tool.engine_type !== "deterministic")),
  );
  const managed = tools.find((tool) => tool.tool_id === manageId),
    setup = tools.find((tool) => tool.tool_id === setupId),
    setupGuide =
      setup && report.repo_profile
        ? deriveRepoSetup(report.repo_profile, setup)
        : undefined;
  const mutate = async (
    operation: "set" | "rotate" | "revoke",
    event?: FormEvent<HTMLFormElement>,
  ) => {
    if (!managed) return;
    event?.preventDefault();
    const form = event?.currentTarget;
    let credential = form
      ? String(new FormData(form).get("credential") || "")
      : "";
    form?.reset();
    setBusy(true);
    setNotice("");
    try {
      const value = await auth.api<GovernanceStatus>("project-ai-governance", {
        project_id: projectId,
        scanner_id: managed.tool_id,
        operation,
        ...(operation === "revoke" ? {} : { credential }),
      });
      if (governanceScopeRef.current !== governanceScope) return;
      setGovernanceState((current) =>
        current.scope === governanceScope
          ? {
              ...current,
              values: { ...current.values, [managed.tool_id]: value },
            }
          : current,
      );
      setNotice(
        operation === "revoke"
          ? "The provider key was revoked."
          : operation === "rotate"
            ? "The provider key was rotated."
            : "The provider key was stored in this scanner's isolated slot.",
      );
    } catch (reason) {
      if (governanceScopeRef.current !== governanceScope) return;
      setNotice(
        reason instanceof Error
          ? reason.message
          : "The key operation could not be confirmed. Check the key status before trying again.",
      );
    } finally {
      credential = "";
      if (governanceScopeRef.current === governanceScope) setBusy(false);
    }
  };
  if (!report.scanner_portfolio || !report.repo_profile)
    return (
      <section className="workspace-tab workspace-tab-coverage report-workspace coverage-workspace">
        <Alert
          type="warning"
          showIcon
          title="Scanner inventory is unavailable for this older report"
          description="Run a new analysis to include the catalog and repository profile used to determine scanner applicability."
        />
        <ChannelEvidence channels={report.channels} />
      </section>
    );
  return (
    <section className="workspace-tab workspace-tab-coverage report-workspace coverage-workspace scanner-inventory">
      <header className="report-workspace-heading">
        <div>
          <span className="eyebrow">SCANNER COVERAGE</span>
          <h2>Scanner catalog</h2>
          <p>
            {report.scanner_portfolio.proposal_count + report.scanner_portfolio.platform_count}{" "}
            catalog entries describe tools and platform adapters. This report
            has {report.channels.length} execution channels, and one channel may
            cover several tools. Applicability is based on the catalog and the
            repository profile saved with this report.
          </p>
        </div>
      </header>
      <Alert
        showIcon
        type="info"
        title="How to read this coverage"
        description="Scanner coverage does not guarantee that the code is secure, compliant, or free of defects. AI findings are advisory. Active tools are applicable and selected automatically or already configured. Each card shows whether its latest run completed or needs attention."
      />
      {report.analysis_plan?.policy && (
        <section
          className="policy-override-summary"
          aria-label="Scanner policy overrides"
        >
          <span className="eyebrow">POLICY RESOLUTION</span>
          <h3>Repository overrides and organization guardrails</h3>
          <p>
            {report.analysis_plan.policy.source.state === "valid"
              ? `.code-analysis.yml was evaluated on ${report.analysis_plan.policy.evaluation_date}.`
              : `No .code-analysis.yml was present on ${report.analysis_plan.policy.evaluation_date}.`}
          </p>
          <div className="scanner-tool-tags">
            <Tag>
              {
                report.analysis_plan.policy.decisions.filter(
                  (row) => row.decision === "repo_disabled",
                ).length
              }{" "}
              disabled
            </Tag>
            <Tag>
              {
                report.analysis_plan.policy.decisions.filter(
                  (row) => row.decision === "repo_force_enabled",
                ).length
              }{" "}
              force-enabled
            </Tag>
            <Tag color="gold">
              {
                report.analysis_plan.policy.decisions.filter(
                  (row) => row.org_locked,
                ).length
              }{" "}
              org locked
            </Tag>
            <Tag>
              {
                report.analysis_plan.policy.decisions.filter(
                  (row) => row.decision === "suppression_expired",
                ).length
              }{" "}
              expired
            </Tag>
          </div>
        </section>
      )}
      <div
        className="scanner-inventory-filters"
        aria-label="Scanner inventory filters"
      >
        <label>
          <span>Target domain</span>
          <Select
            aria-label="Target domain"
            value={filters.domain || ""}
            onChange={(value) =>
              onFilters({ ...filters, domain: value || undefined })
            }
            options={[
              { value: "", label: "All domains" },
              ...domains.map((value) => ({ value, label: value })),
            ]}
          />
        </label>
        <label>
          <span>Engine</span>
          <Select
            aria-label="Engine type"
            value={filters.engine || ""}
            onChange={(value) =>
              onFilters({
                ...filters,
                engine: (value || undefined) as CoverageFilters["engine"],
              })
            }
            options={[
              { value: "", label: "All engines" },
              { value: "deterministic", label: "Deterministic" },
              { value: "ai", label: "AI / Hybrid" },
            ]}
          />
        </label>
        <span role="status">
          {visible.length} of {tools.length} tools shown
        </span>
      </div>
      {buckets.map((bucket) => {
        const rows = visible.filter((tool) => tool.bucket === bucket.key);
        const isOpen = openBuckets.has(bucket.key);
        const expanded = expandedBuckets.has(bucket.key);
        const visibleRows = expanded
          ? rows
          : rows.slice(0, INITIAL_VISIBLE_CARDS);
        return (
          <details
            className={`scanner-bucket scanner-bucket-${bucket.key}`}
            open={isOpen}
            onToggle={(event) => {
              const nextOpen = event.currentTarget.open;
              setOpenBuckets((current) => {
                const next = new Set(current);
                if (nextOpen) next.add(bucket.key);
                else next.delete(bucket.key);
                return next;
              });
            }}
            key={bucket.key}
          >
            <summary>
              <span>
                <strong>{bucket.title}</strong>
                <small>{bucket.description}</small>
              </span>
              <b>{rows.length}</b>
            </summary>
            {isOpen && <div className="scanner-bucket-body">
              {rows.length ? (
                <>
                <div className="coverage-card-grid">
                  {visibleRows.map((tool) => {
                    const channel =
                        tool.channel &&
                        report.channels.find(
                          (row) => row.channel === tool.channel,
                        ),
                      gov = governance[tool.tool_id],
                      policy = report.analysis_plan?.policy?.decisions.find(
                        (row) => row.scanner_id === tool.tool_id,
                      );
                    return (
                      <article
                        className="coverage-card scanner-tool-card"
                        key={tool.tool_id}
                      >
                        <header>
                          <div>
                            <strong>{tool.tool}</strong>
                            <small>
                              <code>{tool.tool_id}</code>
                            </small>
                          </div>
                          {channel && (
                            <Tag
                              className={`status-tag status-${channel.status}`}
                            >
                              {channelStatusLabel(channel.status)}
                            </Tag>
                          )}
                        </header>
                        <div className="scanner-tool-tags">
                          <Tag>{tool.domain_group}</Tag>
                          <Tag>{engineLabel(tool.engine_type)}</Tag>
                          <Tag>{tool.setup_mode.replaceAll("_", " ")}</Tag>
                          {policy?.org_locked && (
                            <Tag color="gold">Org locked</Tag>
                          )}
                          {policy && policy.decision !== "auto_detected" && (
                            <Tag color="purple">
                              {policy.decision.replaceAll("_", " ")}
                            </Tag>
                          )}
                        </div>
                        <p>{tool.reason}</p>
                        {policy && policy.decision !== "auto_detected" && (
                          <p className="scanner-policy-reason">
                            <strong>Policy:</strong> {policy.reason}
                            {policy.expires_at && (
                              <> Expires {policy.expires_at}.</>
                            )}
                          </p>
                        )}
                        <dl>
                          <div>
                            <dt>Scope</dt>
                            <dd>{tool.project_scope.replaceAll("_", " ")}</dd>
                          </div>
                          <div>
                            <dt>License</dt>
                            <dd>{tool.license_spdx || "NOASSERTION"}</dd>
                          </div>
                          <div>
                            <dt>Usage tier</dt>
                            <dd>{tool.usage_tier.replaceAll("_", " ")}</dd>
                          </div>
                          <div>
                            <dt>Upstream</dt>
                            <dd>
                              {tool.upstream_url ? (
                                <a href={tool.upstream_url} target="_blank" rel="noreferrer" title={tool.attribution_notice}>
                                  View project and attribution
                                </a>
                              ) : "Unavailable"}
                            </dd>
                          </div>
                          {channel && (
                            <>
                              <div>
                                <dt>Findings</dt>
                                <dd>
                                  {channelFindingCount(
                                    channel.status,
                                    channel.findings,
                                  )}
                                </dd>
                              </div>
                              <div>
                                <dt>Evidence</dt>
                                <dd>
                                  {channelEvidenceReason(
                                    channel.status,
                                    channel.reason,
                                  )}
                                </dd>
                              </div>
                            </>
                          )}
                          {gov && (
                            <>
                              <div>
                                <dt>Key</dt>
                                <dd>
                                  {gov.vault.status === "active"
                                    ? gov.vault.masked
                                    : "Not configured"}
                                </dd>
                              </div>
                              <div>
                                <dt>Budget</dt>
                                <dd>
                                  {gov.budget.enforcement_status} ·{" "}
                                  {gov.budget.provider_status}
                                </dd>
                              </div>
                            </>
                          )}
                        </dl>
                        {governanceErrors[tool.tool_id] && (
                          <p className="scanner-inline-warning">
                            {governanceErrors[tool.tool_id]}
                          </p>
                        )}
                        {(tool.bucket === "ready" || tool.bucket === "active") &&
                          tool.setup_mode === "auth_or_byok_required" && (
                            <Button
                              disabled={!canConfigure}
                              onClick={() => {
                                setManageId(tool.tool_id);
                                setNotice("");
                              }}
                            >
                              Manage provider key
                            </Button>
                          )}
                        {tool.bucket === "ready" &&
                          tool.setup_mode === "repo_config_required" && (
                            <Button onClick={() => setSetupId(tool.tool_id)}>
                              Open setup guide
                            </Button>
                          )}
                      </article>
                    );
                  })}
                </div>
                {rows.length > INITIAL_VISIBLE_CARDS && (
                  <Button
                    onClick={() => setExpandedBuckets((current) => {
                      const next = new Set(current);
                      if (expanded) next.delete(bucket.key);
                      else next.add(bucket.key);
                      return next;
                    })}
                  >
                    {expanded ? "Show fewer tools" : `Show all ${rows.length} tools`}
                  </Button>
                )}
                </>
              ) : (
                <p className="scanner-bucket-empty">
                  No tools match the current filters.
                </p>
              )}
            </div>}
          </details>
        );
      })}
      <ChannelEvidence channels={report.channels} />
      <Modal
        open={Boolean(managed)}
        title={
          managed ? `${managed.tool} · isolated provider-key slot` : "AI key setup"
        }
        onCancel={busy ? undefined : () => setManageId("")}
        footer={null}
        destroyOnHidden
      >
        <div className="byok-wizard">
          <Alert
            type="warning"
            showIcon
            title="How your provider key is handled"
            description="The key is stored in the credential vault and is available only to the server-side governed AI broker for this scanner. It is never returned to or stored in the browser, and it is never exposed to source-executing jobs."
          />
          {notice && <p role="status">{notice}</p>}
          {managed && governance[managed.tool_id] && (
            <dl>
              <div>
                <dt>Status</dt>
                <dd>{governance[managed.tool_id]!.vault.status}</dd>
              </div>
              <div>
                <dt>Masked key</dt>
                <dd>
                  {governance[managed.tool_id]!.vault.masked ||
                    "Not configured"}
                </dd>
              </div>
              <div>
                <dt>Fingerprint</dt>
                <dd>
                  <code>
                    {governance[managed.tool_id]!.vault.fingerprint ||
                      "Unavailable"}
                  </code>
                </dd>
              </div>
              <div>
                <dt>Per scan cap</dt>
                <dd>
                  $
                  {governance[managed.tool_id]!.budget.caps.max_scan_cost_usd ||
                    "blocked"}{" "}
                  ·{" "}
                  {governance[managed.tool_id]!.budget.caps.max_scan_tokens ||
                    "blocked"}{" "}
                  tokens
                </dd>
              </div>
              <div>
                <dt>Pricing</dt>
                <dd>
                  {governance[managed.tool_id]!.budget.pricing_status} ·{" "}
                  {governance[managed.tool_id]!.budget.pricing_revision}
                </dd>
              </div>
            </dl>
          )}
          <form
            onSubmit={(event) =>
              void mutate(
                governance[managed?.tool_id || ""]?.vault.status === "active"
                  ? "rotate"
                  : "set",
                event,
              )
            }
          >
            <label htmlFor="scanner-provider-key">Provider key</label>
            <input
              id="scanner-provider-key"
              name="credential"
              type="password"
              autoComplete="new-password"
              minLength={8}
              maxLength={8192}
              required
            />
            <small>
              This field is cleared after submission. The service returns only
              masked key details.
            </small>
            <button
              className="ant-btn ant-btn-primary"
              type="submit"
              disabled={busy}
            >
              {busy
                ? "Saving…"
                : governance[managed?.tool_id || ""]?.vault.status === "active"
                  ? "Rotate key"
                  : "Set key"}
            </button>
          </form>
          {governance[managed?.tool_id || ""]?.vault.status === "active" && (
            <Button
              danger
              disabled={busy}
              onClick={() => void mutate("revoke")}
            >
              Revoke key
            </Button>
          )}
          {!canConfigure && (
            <Alert
              type="info"
              showIcon
              title="Repository admin access required"
            />
          )}
        </div>
      </Modal>
      <Modal
        open={Boolean(setup && setupGuide)}
        title={
          setup ? `${setup.tool} · repository setup guide` : "Scanner setup"
        }
        onCancel={() => setSetupId("")}
        footer={<Button onClick={() => setSetupId("")}>Close</Button>}
      >
        <div className="repo-setup-wizard">
          {setupGuide && (
            <>
              <Alert
                type="info"
                showIcon
                title="Suggested from the repository profile"
                description={setupGuide.notice}
              />
              <dl>
                <div>
                  <dt>Start command</dt>
                  <dd>
                    <code>{setupGuide.start_command}</code>
                  </dd>
                </div>
                <div>
                  <dt>Loopback target</dt>
                  <dd>
                    <code>{setupGuide.target_url}</code>
                  </dd>
                </div>
                <div>
                  <dt>Port</dt>
                  <dd>{setupGuide.loopback_port}</dd>
                </div>
                <div>
                  <dt>Evidence basis</dt>
                  <dd>
                    {setupGuide.evidence_basis.join(", ") ||
                      "Repository profile only"}
                  </dd>
                </div>
              </dl>
              <Button
                onClick={() =>
                  void navigator.clipboard?.writeText(
                    JSON.stringify(setupGuide, null, 2),
                  )
                }
              >
                Copy setup details
              </Button>
            </>
          )}
        </div>
      </Modal>
    </section>
  );
}
