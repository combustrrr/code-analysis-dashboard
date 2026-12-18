import { useEffect, useMemo, useRef, useState } from "react";
import {
  Alert,
  Button,
  Checkbox,
  Collapse,
  Descriptions,
  Input,
  Radio,
  Select,
  Space,
  Steps,
  Tag,
  Typography,
} from "./ui";
import { ControlOutlined, ThunderboltOutlined } from "./icons";
import { useLaunchAuth } from "./useLaunchAuth";
import type { ProjectRunRequest } from "./ProjectRunTracker";
import { FastPathRunAction } from "./FastPathRunAction";
import {
  classifyPortfolio,
  type ScannerBucket,
  type ScannerPortfolio,
} from "./scannerPortfolio";

type Auth = ReturnType<typeof useLaunchAuth>;
type Selection = { kind: "branch" | "pr" | "commit"; ref: string };
type PolicyOptions = {
  paths?: string[];
  exclude_paths?: string[];
  severity_threshold?: string;
};
type Channel = {
  id: string;
  layer: "baseline" | "extension";
  required_capabilities?: string[];
  mode: "configured" | "portable" | "vendor";
  group: string;
  status: string;
  reason: string;
  default_selected: boolean;
  selectable: boolean;
  org_locked?: boolean;
  policy_decision?: string;
  policy_expires_at?: string | null;
  policy_options?: PolicyOptions | null;
};
type Inventory = {
  repository: string;
  inventory_warning?: string | null;
  branches: { name: string; sha?: string }[];
  prs: {
    number: number;
    title: string;
    draft: boolean;
    available: boolean;
    head_branch: string;
    head_sha: string;
    head_repository: string | null;
    base_sha: string;
    base_branch: string;
  }[];
};
type RepoProfile = {
  digest: string;
  inventory: {
    file_count: number;
    total_bytes: number;
    classified_language_bytes: number;
    unclassified_bytes: number;
    excluded_bytes: number;
  };
  languages: { name: string; bytes: number; byte_ratio_ppm: number }[];
  package_managers: { name: string; manifests: string[] }[];
  frameworks: { name: string; evidence: string[] }[];
  infrastructure: Record<string, string[]>;
  ci: { provider: string; configs: string[] }[];
  tooling: { tool: string; configs: string[] }[];
  capabilities: string[];
  capability_evidence: Record<string, string[]>;
  limitations: string[];
};
type AnalysisPlan = {
  digest: string;
  policy?: {
    evaluation_date: string;
    source: { path: string; state: "absent" | "valid"; digest: string | null };
    organization: { mandatory_channels: string[] };
    decisions: {
      scanner_id: string;
      channel: string;
      decision: string;
      reason: string;
      org_locked: boolean;
      expires_at: string | null;
      options?: Record<string, unknown> | null;
    }[];
  };
  phase_2a: {
    lanes: {
      id: string;
      status: string;
      selected: boolean;
      reason: string | null;
    }[];
  };
  phase_2b: {
    lanes: {
      id: string;
      status: string;
      selected: boolean;
      reason: string | null;
    }[];
  };
};
type Preview = {
  preview_token: string;
  source_repository: string;
  selection: Selection;
  target_sha: string;
  pr_context: {
    head_repository: string;
    head_branch: string;
    head_sha: string;
    base_repository: string;
    base_branch: string;
    base_sha: string;
  } | null;
  tooling_sha: string;
  repo_profile: RepoProfile;
  scanner_portfolio: ScannerPortfolio;
  analysis_plan: AnalysisPlan;
  channels: Channel[];
  cached_channels: string[];
};
const short = (value?: string) => (value ? value.slice(0, 12) : "Unavailable");
const list = (values: string[]) =>
  values.length ? values.join(", ") : "None detected";

export function ProjectLauncher({
  auth,
  repository,
  targetRepository,
  project,
  preferredBranch,
  canLaunch = true,
  active = false,
  close,
  onSubmitted,
}: {
  auth: Auth;
  repository: string;
  targetRepository?: string;
  project: string;
  preferredBranch?: string;
  canLaunch?: boolean;
  active?: boolean;
  close: () => void;
  onSubmitted: (request: ProjectRunRequest) => void;
}) {
  const [mode, setMode] = useState<"fast" | "configure">();
  const [inventory, setInventory] = useState<Inventory>();
  const [readiness, setReadiness] = useState<Channel[]>([]);
  const [kind, setKind] = useState<Selection["kind"]>("commit");
  const [ref, setRef] = useState("");
  const [fallback, setFallback] = useState(false);
  const [channels, setChannels] = useState<string[]>([]);
  const [preview, setPreview] = useState<Preview>();
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [vendorConfirmed, setVendorConfirmed] = useState(false);
  const [error, setError] = useState("");
  const key = useRef("");
  useEffect(() => {
    const returnToReport = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || busy || event.defaultPrevented) return;
      const target = event.target;
      if (
        target instanceof Element &&
        target.closest(
          'input:not([type]), input[type="text"], input[type="search"], input[list], select, textarea, [role="combobox"], [role="listbox"], [aria-expanded="true"], .ant-select-dropdown',
        )
      )
        return;
      close();
    };
    window.addEventListener("keydown", returnToReport);
    return () => window.removeEventListener("keydown", returnToReport);
  }, [busy, close]);
  useEffect(() => {
    if (!auth.session) return;
    let active = true;
    Promise.all([
      auth.api<Inventory>(`project-targets?project_id=${project}`),
      auth.api<{ channels: Channel[] }>(
        `project-readiness?project_id=${project}`,
      ),
    ])
      .then(([targets, ready]) => {
        if (active) {
          setInventory(targets);
          setReadiness(ready.channels);
          setChannels(
            ready.channels
              .filter((c) => c.default_selected && c.selectable)
              .map((c) => c.id),
          );
        }
      })
      .catch((reason) => {
        if (active)
          setError(reason instanceof Error ? reason.message : String(reason));
      });
    return () => {
      active = false;
    };
  }, [auth.session?.token, project]);
  useEffect(() => {
    if (kind !== "pr")
      setChannels((current) =>
        current.filter((id) => id !== "coderabbit-ai-advisory"),
      );
  }, [kind]);
  const choices =
    preview?.channels ||
    readiness.map((channel) =>
      channel.id === "coderabbit-ai-advisory" && kind !== "pr"
        ? {
            ...channel,
            status: "NOT_APPLICABLE",
            reason: "CodeRabbit review evidence requires an open pull request.",
            default_selected: false,
            selectable: false,
          }
        : channel,
    );
  const grouped = useMemo(() => {
    const groups = new Map<string, { label: string; members: Channel[] }>();
    choices.forEach((channel) => {
      const category = !channel.selectable
        ? "Available but not applicable"
        : channel.layer === "baseline"
          ? "Common baseline"
          : "Applicable extensions";
      const producer = channel.group?.trim() || `${channel.mode} scanners`;
      const key = `${category}:${producer}`;
      const current = groups.get(key) || {
        label: `${category} / ${producer}`,
        members: [],
      };
      current.members.push(channel);
      groups.set(key, current);
    });
    return [...groups.entries()];
  }, [choices]);
  const portfolioBuckets = useMemo(() => {
    const order: ScannerBucket[] = [
        "active",
        "ready",
        "not_applicable",
        "roadmap",
      ],
      rows = preview
        ? classifyPortfolio(
            preview.scanner_portfolio,
            preview.repo_profile,
            preview.channels,
            {},
            preview.analysis_plan.policy?.decisions || [],
          )
        : [];
    return order.map((key) => ({
      key,
      rows: rows.filter((tool) => tool.bucket === key),
    }));
  }, [preview]);
  const selection = ref
    ? ({ kind, ref: kind === "commit" ? ref.toLowerCase() : ref } as Selection)
    : undefined;
  const validRevision =
    !!selection && (kind !== "commit" || /^[a-f0-9]{40}$/i.test(ref));
  const validChannels =
    channels.length > 0 &&
    channels.every((id) => choices.some((c) => c.id === id && c.selectable)) &&
    choices
      .filter((c) => c.org_locked && c.selectable)
      .every((c) => channels.includes(c.id));
  const selectedVendor = choices.filter(
    (channel) => channel.mode === "vendor" && channels.includes(channel.id),
  );
  const allAvailable = choices
    .filter((channel) => channel.selectable)
    .map((channel) => channel.id);
  const unavailableCount = choices.length - allAvailable.length;
  const blocked = !canLaunch || active || !auth.session;
  const toggleChannel = (channel: Channel, checked: boolean) =>
    setChannels((current) => {
      const next = new Set(current);
      checked || channel.org_locked
        ? next.add(channel.id)
        : next.delete(channel.id);
      setVendorConfirmed(false);
      return [...next];
    });
  const toggleGroup = (members: Channel[], checked: boolean) =>
    setChannels((current) => {
      const next = new Set(current);
      members
        .filter((member) => member.selectable)
        .forEach((member) =>
          checked || member.org_locked
            ? next.add(member.id)
            : next.delete(member.id),
        );
      setVendorConfirmed(false);
      return [...next];
    });
  const chooseFallback = (next: "branch" | "pr") => {
    setFallback(true);
    setKind(next);
    setRef(
      next === "branch"
        ? preferredBranch || inventory?.branches[0]?.name || ""
        : "",
    );
    setPreview(undefined);
  };
  const resolve = async () => {
    if (blocked || !selection) return;
    setBusy(true);
    setError("");
    try {
      const result = await auth.api<Preview>("project-preview", {
        project_id: project,
        selection,
      });
      const available = result.channels
        .filter((channel) => channel.default_selected && channel.selectable)
        .map((channel) => channel.id);
      if (!available.length)
        throw new Error("No scanner channel is applicable to this revision.");
      setChannels(available);
      setPreview(result);
      setVendorConfirmed(false);
      if (!key.current) key.current = crypto.randomUUID();
      setStep(1);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "The exact revision could not be resolved.",
      );
    } finally {
      setBusy(false);
    }
  };
  const accepted = (request: ProjectRunRequest) => {
    onSubmitted(request);
    close();
  };
  const confirm = async () => {
    if (blocked || !preview || (selectedVendor.length && !vendorConfirmed))
      return;
    setBusy(true);
    setError("");
    try {
      const receipt = await auth.api<{
        run_id: number | null;
        request_id: string;
        target_sha?: string;
        requested_channels?: string[];
      }>("project-launch", {
        project_id: project,
        preview_token: preview.preview_token,
        requested_channels: channels,
        idempotency_key: key.current,
        run_again: false,
      });
      accepted({
        ...receipt,
        repository,
        source_repository: preview.source_repository,
        project,
        kind: preview.selection.kind,
        ref: preview.selection.ref,
        target_sha: receipt.target_sha || preview.target_sha,
        requested_channels: receipt.requested_channels || channels,
        pr_context: preview.pr_context || undefined,
        submittedAt: new Date().toISOString(),
        phase: "preparing",
      });
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "The request was not accepted.",
      );
      setBusy(false);
    }
  };
  const selectedPr =
    kind === "pr"
      ? inventory?.prs.find((p) => String(p.number) === ref)
      : undefined;
  return (
    <section className="analysis-configurator analysis-configurator-screen" aria-labelledby="analysis-configurator-title">
      <header className="analysis-screen-heading">
        <div>
          <span className="eyebrow">ANALYSIS WORKSPACE · {targetRepository || "SELECTED PROJECT"}</span>
          <h1 id="analysis-configurator-title">Run analysis</h1>
          <p>Choose one immutable revision and the scanner coverage that should produce its next report.</p>
        </div>
        <Button disabled={busy} onClick={close}>Back to report</Button>
      </header>
      <div className="analysis-screen-body">
      {!mode && (
        <section className="analysis-mode-picker">
          <header>
            <span className="eyebrow">RUN ANALYSIS</span>
            <h2>What do you want to analyze?</h2>
            <p>
              Repeat your last revision with every available scanner in one
              click, or explicitly choose a branch, pull request, commit, and
              scanner coverage.
            </p>
          </header>
          <div className="analysis-mode-options">
            <button type="button" onClick={() => setMode("fast")}>
              <ThunderboltOutlined />
              <span>
                <strong>Fast analysis</strong>
                <small>
                  Reuse your last revision and run every scanner available for
                  it. With no history, use{" "}
                  <code>{preferredBranch || "the preferred branch"}</code>.
                </small>
                <b>All scanners</b>
              </span>
            </button>
            <button type="button" onClick={() => setMode("configure")}>
              <ControlOutlined />
              <span>
                <strong>Configure analysis</strong>
                <small>
                  Choose any available branch or pull request, or enter an exact
                  commit, then choose scanners.
                </small>
                <b>Choose scope</b>
              </span>
            </button>
          </div>
          <p className="analysis-readonly-note">
            Analysis is read-only. Results are published here automatically.
          </p>
        </section>
      )}
      {mode === "fast" && (
        <>
          <Button type="link" onClick={() => setMode(undefined)}>
            Back to analysis choices
          </Button>
          <FastPathRunAction
            embedded
            auth={auth}
            projectId={project}
            repository={repository}
            preferredBranch={preferredBranch}
            canLaunch={canLaunch}
            active={active}
            onAccepted={accepted}
            onConfigure={() => setMode("configure")}
          />
        </>
      )}
      {mode === "configure" && (
        <>
          <Button
            type="link"
            disabled={busy}
            onClick={() => setMode(undefined)}
          >
            Back to analysis choices
          </Button>
          <Steps
            current={step}
            items={[
              { title: "Choose code" },
              { title: "Choose scanners" },
              { title: "Start" },
            ]}
          />
          <p className="analysis-configurator-intro">
            Choose the code and scanners. Before analysis begins, the workspace
            resolves your selection to an exact commit.
          </p>
          {error && (
            <Alert
              type="error"
              showIcon
              title="Analysis could not be configured"
              description={error}
            />
          )}{" "}
          {inventory?.inventory_warning && (
            <Alert
              type="warning"
              showIcon
              title="Some pull requests are unavailable"
              description={inventory.inventory_warning}
            />
          )}
          <Descriptions
            column={1}
            items={[
              {
                key: "source",
                label: "Project",
                children: <code>{inventory?.repository || (error ? "Unavailable" : "Loading…")}</code>,
              },
            ]}
          />
          {step === 0 && (
            <section className="revision-choice">
              <header>
                <span>Recommended</span>
                <h3>Enter the full commit SHA</h3>
                <p>
                  A full 40-character SHA identifies the exact code you intend
                  to analyze and cannot move after selection.
                </p>
              </header>
              <Input
                aria-label="Full commit SHA"
                placeholder="40-character commit SHA"
                value={kind === "commit" ? ref : ""}
                onFocus={() => {
                  setFallback(false);
                  setKind("commit");
                }}
                onChange={(event) => {
                  setFallback(false);
                  setKind("commit");
                  setRef(event.target.value.trim());
                  setPreview(undefined);
                }}
              />
              {kind === "commit" && ref && !validRevision && (
                <Alert
                  type="warning"
                  showIcon
                  title="Enter all 40 hexadecimal characters."
                />
              )}
              <div className="revision-fallback">
                <Button type="link" onClick={() => chooseFallback("branch")}>
                  Choose a branch or pull request instead
                </Button>
                {fallback && (
                  <>
                    <Radio.Group
                      aria-label="Revision type"
                      value={kind}
                      onChange={(event) => chooseFallback(event.target.value)}
                      options={[
                        { label: "Branch", value: "branch" },
                        { label: "Pull request", value: "pr" },
                      ]}
                    />
                    <Select
                      style={{ width: "100%" }}
                      aria-label="Revision"
                      showSearch
                      optionFilterProp="label"
                      value={ref || undefined}
                      placeholder={
                        kind === "branch"
                          ? "Choose a branch"
                          : "Choose an open pull request"
                      }
                      onChange={(value) => {
                        setRef(value);
                        setPreview(undefined);
                      }}
                      options={
                        kind === "branch"
                          ? inventory?.branches.map((branch) => ({
                              value: branch.name,
                              label: `${branch.name} · ${short(branch.sha)}`,
                            }))
                          : inventory?.prs.map((pr) => ({
                              value: String(pr.number),
                              disabled: !pr.available,
                              label: `PR #${pr.number}${pr.draft ? " · Draft" : ""} · ${pr.title} · ${pr.head_branch} → ${pr.base_branch}`,
                            }))
                      }
                    />
                  </>
                )}
              </div>
              {selectedPr && (
                <p className="revision-provenance">
                  Head{" "}
                  <code>
                    {selectedPr.head_repository}:{selectedPr.head_branch}@
                    {selectedPr.head_sha}
                  </code>
                  <br />
                  Base{" "}
                  <code>
                    {selectedPr.base_branch}@{selectedPr.base_sha}
                  </code>
                </p>
              )}
              <Button
                type="primary"
                loading={busy}
                disabled={!validRevision || !inventory}
                onClick={resolve}
              >
                Resolve applicable scanners
              </Button>
            </section>
          )}
          {step === 1 && (
            <section className="channel-configurator">
              <header>
                <div>
                  <h3>Choose scanners</h3>
                  <p>
                    Repository detection and reviewed overrides are applied
                    before non-overridable organization guardrails.
                  </p>
                </div>
                <Button
                  type={
                    channels.length === allAvailable.length &&
                    allAvailable.every((id) => channels.includes(id))
                      ? "primary"
                      : "default"
                  }
                  onClick={() => {
                    setChannels(allAvailable);
                    setVendorConfirmed(false);
                  }}
                >
                  Select all applicable scanners
                </Button>
              </header>
              {preview && (
                <Collapse
                  defaultActiveKey={["profile", "policy"]}
                  items={[
                    {
                      key: "profile",
                      label: `Repository profile · ${preview.repo_profile.inventory.file_count} files`,
                      children: (
                        <Descriptions
                          bordered
                          size="small"
                          column={1}
                          items={[
                            {
                              key: "languages",
                              label: "Languages",
                              children: list(
                                preview.repo_profile.languages.map(
                                  (row) =>
                                    `${row.name} ${(row.byte_ratio_ppm / 10000).toFixed(2)}%`,
                                ),
                              ),
                            },
                            {
                              key: "packages",
                              label: "Package managers",
                              children: list(
                                preview.repo_profile.package_managers.map(
                                  (row) => row.name,
                                ),
                              ),
                            },
                            {
                              key: "frameworks",
                              label: "Frameworks",
                              children: list(
                                preview.repo_profile.frameworks.map(
                                  (row) => row.name,
                                ),
                              ),
                            },
                            {
                              key: "infrastructure",
                              label: "Infrastructure",
                              children: list(
                                Object.entries(
                                  preview.repo_profile.infrastructure,
                                )
                                  .filter(([, paths]) => paths.length)
                                  .map(([name]) => name),
                              ),
                            },
                            {
                              key: "ci",
                              label: "CI",
                              children: list(
                                preview.repo_profile.ci.map(
                                  (row) => row.provider,
                                ),
                              ),
                            },
                            {
                              key: "tooling",
                              label: "Existing tooling",
                              children: list(
                                preview.repo_profile.tooling.map(
                                  (row) => row.tool,
                                ),
                              ),
                            },
                            {
                              key: "phase2b",
                              label: "Phase 2B agent lanes",
                              children: preview.analysis_plan.phase_2b.lanes
                                .length
                                ? preview.analysis_plan.phase_2b.lanes.map(
                                    (row) => (
                                      <Tag
                                        key={row.id}
                                        color={
                                          row.selected ? "blue" : "default"
                                        }
                                      >
                                        {row.id}:{" "}
                                        {row.status.replaceAll("_", " ")}
                                      </Tag>
                                    ),
                                  )
                                : "No executable agent lane is applicable.",
                            },
                          ]}
                        />
                      ),
                    },
                    {
                      key: "policy",
                      label: "Scanner policy",
                      children: (
                        <Descriptions
                          bordered
                          size="small"
                          column={1}
                          items={[
                            {
                              key: "source",
                              label: "Repository policy",
                              children:
                                preview.analysis_plan.policy?.source.state ===
                                "valid" ? (
                                  <>
                                    <code>.code-analysis.yml</code> Â·{" "}
                                    <code>
                                      {short(
                                        preview.analysis_plan.policy.source
                                          .digest || undefined,
                                      )}
                                    </code>
                                  </>
                                ) : (
                                  "No repository override file"
                                ),
                            },
                            {
                              key: "date",
                              label: "Evaluated",
                              children:
                                preview.analysis_plan.policy?.evaluation_date ||
                                "Unavailable",
                            },
                            {
                              key: "locks",
                              label: "Organization locked",
                              children: list(
                                preview.analysis_plan.policy?.organization
                                  .mandatory_channels || [],
                              ),
                            },
                          ]}
                        />
                      ),
                    },
                  ]}
                />
              )}
              <div className="coverage-choice-summary">
                <strong>
                  {channels.length} selected · {allAvailable.length} applicable
                  · {choices.length} in catalog
                </strong>
                <span>
                  {unavailableCount} unavailable or irrelevant channel
                  {unavailableCount === 1 ? " is" : "s are"} retained below with
                  the exact reason.
                </span>
              </div>
              <Collapse
                ghost
                defaultActiveKey={["technical"]}
                items={[
                  {
                    key: "technical",
                    label: `All ${choices.length} catalog channels`,
                    children: (
                      <div className="scanner-list">
                        {grouped.map(([key, { label, members }]) => {
                          const selectable = members.filter(
                            (member) => member.selectable,
                          );
                          const checked =
                            selectable.length > 0 &&
                            selectable.every((member) =>
                              channels.includes(member.id),
                            );
                          return (
                            <section className="scanner-group" key={key}>
                              <header>
                                <div>
                                  <strong>{label.replaceAll("_", " ")}</strong>
                                  <span>
                                    {selectable.length} of {members.length}{" "}
                                    applicable
                                  </span>
                                </div>
                                <Checkbox
                                  disabled={
                                    !selectable.length ||
                                    selectable.every(
                                      (member) => member.org_locked,
                                    )
                                  }
                                  checked={checked}
                                  onChange={(event) =>
                                    toggleGroup(members, event.target.checked)
                                  }
                                >
                                  Select group
                                </Checkbox>
                              </header>
                              <div className="scanner-options">
                                {members.map((member) => (
                                  <article
                                    className="scanner-option"
                                    key={member.id}
                                  >
                                    <Checkbox
                                      disabled={
                                        !member.selectable || member.org_locked
                                      }
                                      checked={channels.includes(member.id)}
                                      onChange={(event) =>
                                        toggleChannel(
                                          member,
                                          event.target.checked,
                                        )
                                      }
                                    >
                                      <span className="scanner-option-name">
                                        {member.id}
                                      </span>
                                    </Checkbox>
                                    <div className="scanner-group-meta">
                                      <Tag>{member.layer}</Tag>
                                      <Tag>{member.mode}</Tag>
                                      <Tag
                                        color={
                                          member.selectable ? "blue" : "default"
                                        }
                                      >
                                        {member.selectable
                                          ? "Applicable"
                                          : member.status.replaceAll("_", " ")}
                                      </Tag>
                                      {member.org_locked && (
                                        <Tag color="gold">Org locked</Tag>
                                      )}
                                      {member.policy_decision &&
                                        member.policy_decision !==
                                          "auto_detected" && (
                                          <Tag color="purple">
                                            {member.policy_decision.replaceAll(
                                              "_",
                                              " ",
                                            )}
                                          </Tag>
                                        )}
                                    </div>
                                    {member.reason && (
                                      <p title={member.reason}>
                                        {member.reason}
                                      </p>
                                    )}
                                    {member.policy_expires_at && (
                                      <small>
                                        Suppression expiry: {member.policy_expires_at}
                                      </small>
                                    )}
                                  </article>
                                ))}
                              </div>
                            </section>
                          );
                        })}
                      </div>
                    ),
                  },
                ]}
              />
              {selectedVendor.length > 0 && (
                <Alert
                  type="info"
                  showIcon
                  title="External scanners included"
                  description={
                    <Checkbox
                      checked={vendorConfirmed}
                      onChange={(event) =>
                        setVendorConfirmed(event.target.checked)
                      }
                    >
                      Include{" "}
                      {selectedVendor.map((channel) => channel.id).join(", ")}.
                      These services are approved for this public repository.
                    </Checkbox>
                  }
                />
              )}
              <Space wrap>
                <Button onClick={() => setStep(0)}>Back</Button>
                <Button
                  type="primary"
                  disabled={
                    !validChannels ||
                    Boolean(selectedVendor.length && !vendorConfirmed)
                  }
                  onClick={() => setStep(2)}
                >
                  Review exact revision
                </Button>
              </Space>
            </section>
          )}
          {step === 2 && preview && (
            <section className="analysis-review">
              <Alert
                type="success"
                showIcon
                title="Ready to analyze"
                description="The revision is fixed. Start analysis now; results are bound to the repository profile and routing plan shown below."
              />
              <Descriptions
                size="small"
                column={1}
                items={[
                  {
                    key: "source",
                    label: "Code",
                    children: (
                      <>
                        {preview.selection.kind}{" "}
                        <code>{preview.selection.ref}</code>
                      </>
                    ),
                  },
                  {
                    key: "sha",
                    label: "Exact commit",
                    children: (
                      <Typography.Text copyable code>
                        {preview.target_sha}
                      </Typography.Text>
                    ),
                  },
                  {
                    key: "coverage",
                    label: "Phase 2A coverage",
                    children: `${channels.length} selected channels`,
                  },
                  {
                    key: "profile",
                    label: "Repository profile",
                    children: <code>{short(preview.repo_profile.digest)}</code>,
                  },
                  {
                    key: "plan",
                    label: "Analysis plan",
                    children: (
                      <code>{short(preview.analysis_plan.digest)}</code>
                    ),
                  },
                ]}
              />
              {preview.pr_context && (
                <Alert
                  type="info"
                  showIcon
                  title="Pull request selected"
                  description={
                    <>
                      Analyzing <code>{preview.pr_context.head_branch}</code>{" "}
                      against <code>{preview.pr_context.base_branch}</code>.
                    </>
                  }
                />
              )}
              <Collapse
                ghost
                items={[
                  {
                    key: "technical",
                    label: "Technical details",
                    children: (
                      <Descriptions
                        bordered
                        size="small"
                        column={1}
                        items={[
                          {
                            key: "tooling",
                            label: "Trusted tooling",
                            children: <code>{preview.tooling_sha}</code>,
                          },
                          {
                            key: "channels",
                            label: "Selected channels",
                            children: channels.join(", "),
                          },
                          {
                            key: "cache",
                            label: "Reusable evidence",
                            children: preview.cached_channels.length
                              ? preview.cached_channels.join(", ")
                              : "No matching retained evidence",
                          },
                        ]}
                      />
                    ),
                  },
                ]}
              />
              {selectedVendor.length > 0 && (
                <Checkbox
                  checked={vendorConfirmed}
                  onChange={(event) => setVendorConfirmed(event.target.checked)}
                >
                  Include the approved external scanners in this analysis.
                </Checkbox>
              )}
              <Space>
                <Button
                  disabled={busy}
                  onClick={() => {
                    setStep(1);
                    setPreview(undefined);
                  }}
                >
                  Back
                </Button>
                <Button
                  type="primary"
                  loading={busy}
                  disabled={Boolean(selectedVendor.length && !vendorConfirmed)}
                  onClick={confirm}
                >
                  Start analysis
                </Button>
              </Space>
            </section>
          )}
          {step === 1 && preview && (
            <section
              className="launcher-four-buckets"
              aria-label="Four-bucket scanner inventory"
            >
              <header>
                <span className="eyebrow">CATALOG ROUTING</span>
                <h3>Full scanner portfolio</h3>
                <p>
                  All {preview.scanner_portfolio.proposal_count} portfolio tools
                  are classified from catalog metadata and this immutable
                  repository profile.
                </p>
                <small>
                  <strong>Scope &amp; disclaimer:</strong> scanner coverage and
                  advisory findings do not guarantee secure, compliant, or
                  defect-free code.
                </small>
              </header>
              {portfolioBuckets.map((bucket) => (
                <details
                  key={bucket.key}
                  open={["active", "ready"].includes(bucket.key)}
                >
                  <summary>
                    <strong>
                      {bucket.key === "active"
                        ? "Active & Enabled"
                        : bucket.key === "ready"
                          ? "Ready to Unlock"
                          : bucket.key === "not_applicable"
                            ? "Not Applicable"
                            : "Platform Roadmap"}
                    </strong>
                    <span>{bucket.rows.length}</span>
                  </summary>
                  <div>
                    {bucket.rows.map((tool) => (
                      <article key={tool.tool_id}>
                        <div>
                          <strong>{tool.tool}</strong>
                          <small>
                            {tool.domain_group} ·{" "}
                            {tool.engine_type.replace("_", " ")}
                          </small>
                        </div>
                        <Tag>{tool.setup_mode.replaceAll("_", " ")}</Tag>
                        <Tag>{tool.usage_tier.replaceAll("_", " ")}</Tag>
                        <p>{tool.reason}</p>
                        <small>
                          {tool.license_spdx || "NOASSERTION"}
                          {tool.upstream_url && (
                            <>
                              {" "}
                              ·{" "}
                              <a
                                href={tool.upstream_url}
                                target="_blank"
                                rel="noreferrer"
                                title={tool.attribution_notice}
                              >
                                Upstream
                              </a>
                            </>
                          )}
                        </small>
                      </article>
                    ))}
                  </div>
                </details>
              ))}
            </section>
          )}
        </>
      )}
      </div>
    </section>
  );
}
