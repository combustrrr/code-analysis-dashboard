import { isCompleteChannelStatus } from "./channelStatusContract";

export type EngineType = "deterministic" | "agentic_ai" | "hybrid";
export type SetupMode =
  | "zero_config_direct"
  | "repo_config_required"
  | "auth_or_byok_required"
  | "external_service_required";
export type TargetDomain =
  | "security_sast"
  | "security_secrets"
  | "security_sca_sbom"
  | "security_iac"
  | "code_quality"
  | "licensing_compliance"
  | "accessibility"
  | "performance"
  | "architecture_review";
export type ProjectScope =
  "universal_any_repo" | "language_specific" | "framework_or_iac_specific";
export type UsageTier =
  | "free_oss"
  | "copyleft"
  | "public_oss_only"
  | "commercial_or_byok";
export type ScannerBucket = "active" | "ready" | "not_applicable" | "roadmap";
export type PortfolioTool = {
  tool_id: string;
  tool: string;
  kind?: string;
  channel?: string;
  engine_type: EngineType;
  setup_mode: SetupMode;
  target_domain: TargetDomain;
  project_scope: ProjectScope;
  usage_tier: UsageTier;
  project_scope_targets: string[];
  capabilities: string[];
  license_spdx?: string;
  upstream_url?: string;
  attribution_notice?: string;
  state: string;
  activation_requirements?: string;
  execution_evidence_id?: string;
};
export type ScannerPortfolio = {
  schema_version: "scanner-portfolio-v1";
  catalog_version: string;
  proposal_count: number;
  platform_count: number;
  tools: PortfolioTool[];
};
export type RepoProfile = {
  digest?: string;
  source?: { repository_id?: number; full_name?: string; sha?: string };
  inventory?: { file_count?: number; total_bytes?: number };
  languages?: { name: string; byte_ratio_ppm?: number }[];
  package_managers?: { name: string; manifests: string[] }[];
  frameworks?: { name: string; evidence: string[] }[];
  infrastructure?: Record<string, string[]>;
  ci?: { provider: string; configs: string[] }[];
  tooling?: { tool: string; configs: string[] }[];
  capabilities?: string[];
  capability_evidence?: Record<string, string[]>;
  limitations?: string[];
};
export type VaultMetadata = {
  status: "active" | "revoked" | "rotated" | "not_configured";
  masked: string | null;
  last4: string | null;
  fingerprint: string | null;
  key_version: number | null;
  created_at: string | null;
  rotated_at: string | null;
  revoked_at: string | null;
};
export type BudgetReadiness = {
  enforcement_status: "ready" | "blocked";
  provider_mode: string;
  provider_status: string;
  model: string;
  pricing_status: string;
  pricing_reason: string | null;
  pricing_revision: string;
  pricing_valid_until: string;
  caps: Record<string, string>;
};
export type GovernanceStatus = {
  schema_version: "project-ai-governance-v1";
  project_id: string;
  repo_id: number;
  scanner: { tool_id: string; channel: string; name: string };
  vault: VaultMetadata;
  budget: BudgetReadiness;
};
export type InventoryChannel = {
  id?: string;
  channel?: string;
  status?: string;
  selectable?: boolean;
  reason?: string;
  executed_tool_ids?: string[];
};
export type ScannerPolicyDecision = {
  scanner_id: string;
  channel: string;
  decision: string;
  reason: string;
  org_locked: boolean;
  expires_at: string | null;
  options?: Record<string, unknown> | null;
};
export type ClassifiedTool = PortfolioTool & {
  bucket: ScannerBucket;
  applicable: boolean;
  reason: string;
  domain_group: string;
  configured: boolean;
};

const languageAliases: Record<string, string[]> = {
  c: ["c-cpp"],
  "c++": ["c-cpp"],
  java: ["jvm"],
  kotlin: ["jvm"],
  javascript: ["javascript"],
  typescript: ["typescript"],
  html: ["html"],
  css: ["css"],
  python: ["python"],
  go: ["go"],
  ruby: ["ruby"],
  rust: ["rust"],
  php: ["php"],
  sql: ["sql"],
  markdown: ["markdown"],
  "jvm bytecode": ["jvm"],
};
const domainLabels: Record<TargetDomain, string> = {
  security_sast: "SAST",
  security_secrets: "Secrets",
  security_sca_sbom: "SCA / Dependencies",
  security_iac: "IaC / Containers",
  code_quality: "SAST",
  licensing_compliance: "Supply Chain / License",
  accessibility: "DAST / Accessibility",
  performance: "DAST / Accessibility",
  architecture_review: "AI Advisory",
};
const directCapability = (capability: string) =>
  capability !== "repository" &&
  !capability.startsWith("runtime:") &&
  !capability.startsWith("configured:") &&
  !capability.startsWith("review:") &&
  !capability.startsWith("discovery:");

export function safeExternalUrl(value?: string) {
  if (!value) return undefined;
  try {
    const parsed = new URL(value);
    return parsed.protocol === "https:" && !parsed.username && !parsed.password
      ? parsed.href
      : undefined;
  } catch {
    return undefined;
  }
}

export function domainGroup(tool: PortfolioTool) {
  return tool.engine_type === "agentic_ai" || tool.engine_type === "hybrid"
    ? "AI Advisory"
    : domainLabels[tool.target_domain];
}

function applicability(tool: PortfolioTool, profile: RepoProfile) {
  const capabilities = new Set(profile.capabilities || []),
    languages = new Set(
      (profile.languages || []).map((row) => row.name.toLowerCase()),
    ),
    frameworks = new Set(
      (profile.frameworks || []).map((row) => row.name.toLowerCase()),
    );
  if (tool.project_scope === "universal_any_repo")
    return { applicable: true, reason: "Runs on any repository." };
  if (tool.project_scope === "language_specific") {
    const matched = tool.project_scope_targets.find((target) =>
      (languageAliases[target.toLowerCase()] || [target.toLowerCase()]).some(
        (language) =>
          languages.has(language) ||
          capabilities.has(`language:${language}`) ||
          (language === "javascript" &&
            capabilities.has("language:javascript-typescript")),
      ),
    );
    return matched
      ? {
          applicable: true,
          reason: `Detected ${matched} source in repo_profile.json.`,
        }
      : {
          applicable: false,
          reason: `No ${tool.project_scope_targets.join(" or ")} source was detected in repo_profile.json.`,
        };
  }
  const matchedCapability = tool.capabilities.find(
    (capability) =>
      directCapability(capability) && capabilities.has(capability),
  );
  if (matchedCapability)
    return {
      applicable: true,
      reason: `repo_profile.json detected ${matchedCapability}.`,
    };
  const target = tool.project_scope_targets.find((value) =>
    frameworks.has(value.toLowerCase()),
  );
  if (target)
    return {
      applicable: true,
      reason: `repo_profile.json detected the ${target} framework.`,
    };
  const targetText = tool.project_scope_targets.join(" ").toLowerCase(),
    infra = profile.infrastructure || {},
    packages = profile.package_managers || [];
  if (/package manifests|lockfiles/.test(targetText) && packages.length)
    return {
      applicable: true,
      reason: `Detected ${packages.map((row) => row.name).join(", ")} package manifests.`,
    };
  const frontendFrameworks = new Set([
    "react",
    "vue",
    "angular",
    "svelte",
    "next.js",
    "nuxt",
    "vite",
    "astro",
    "remix",
  ]);
  const hasFrontendFramework = [...frameworks].some((framework) =>
    frontendFrameworks.has(framework.toLowerCase()),
  );
  if (
    /web user interfaces|frontend applications|locally runnable web/.test(
      targetText,
    ) &&
    (capabilities.has("surface:ui") || hasFrontendFramework)
  )
    return {
      applicable: true,
      reason: "Detected a web UI; runtime setup is still required.",
    };
  if (
    /kubernetes/.test(targetText) &&
    (infra.kubernetes?.length || capabilities.has("surface:kubernetes"))
  )
    return { applicable: true, reason: "Detected Kubernetes manifests." };
  if (
    /terraform|infrastructure-as-code/.test(targetText) &&
    (infra.terraform?.length || capabilities.has("surface:iac"))
  )
    return {
      applicable: true,
      reason: "Detected infrastructure-as-code files.",
    };
  if (/yaml/.test(targetText) && capabilities.has("surface:yaml"))
    return { applicable: true, reason: "Detected YAML manifests." };
  const expected =
    tool.project_scope_targets[0] ||
    tool.capabilities.find(directCapability) ||
    "required stack";
  return {
    applicable: false,
    reason: `No ${expected} evidence was detected in repo_profile.json.`,
  };
}

function channelConfigured(tool: PortfolioTool, channels: InventoryChannel[]) {
  if (!tool.channel) return false;
  const row = channels.find(
    (value) => (value.id || value.channel) === tool.channel,
  );
  if (!row) return false;
  const status = String(row.status || "").toUpperCase();
  return (
    row.selectable === true ||
    [
      "COMPLETED",
      "CONFIGURED_COMPLETE",
      "POLICY_FINDINGS",
      "NO_FINDINGS",
    ].includes(status)
  );
}

function channelHasCompleteEvidence(
  tool: PortfolioTool,
  channels: InventoryChannel[],
) {
  if (!tool.channel) return false;
  const row = channels.find(
    (value) => (value.id || value.channel) === tool.channel,
  );
  if (!row || !isCompleteChannelStatus(row.status)) return false;
  return tool.execution_evidence_id
    ? (row.executed_tool_ids || []).includes(tool.execution_evidence_id)
    : true;
}

function zeroConfigExecutionReason(channel: InventoryChannel) {
  const status = String(channel.status || "unknown").toUpperCase();
  if (
    [
      "SETUP_REQUIRED",
      "PERMISSION_DENIED",
      "VENDOR_PERMISSION_REQUIRED",
    ].includes(status)
  )
    return `This applicable zero-config scanner is eligible for automatic execution, but channel status ${status} shows that setup or permission evidence is blocking it.`;
  if (["NOT_SELECTED", "NOT_APPLICABLE", "DEFERRED"].includes(status))
    return `This applicable zero-config scanner is eligible for automatic execution, but channel status ${status} shows that it was not executed; review the selection and applicability evidence.`;
  return `This applicable zero-config scanner is enabled automatically, but its latest channel status (${status}) needs attention or a retry.`;
}

export function classifyPortfolio(
  portfolio: ScannerPortfolio,
  profile: RepoProfile,
  channels: InventoryChannel[] = [],
  governance: Record<string, GovernanceStatus | undefined> = {},
  policyDecisions: ScannerPolicyDecision[] = [],
): ClassifiedTool[] {
  if (
    portfolio?.schema_version !== "scanner-portfolio-v1" ||
    !Array.isArray(portfolio.tools)
  )
    return [];
  return portfolio.tools
    .map((tool) => {
      const match = applicability(tool, profile),
        upstream_url = safeExternalUrl(tool.upstream_url),
        configured = channelConfigured(tool, channels),
        completeEvidence = channelHasCompleteEvidence(tool, channels),
        executionChannel = tool.channel
          ? channels.find(
              (row) => (row.id || row.channel) === tool.channel,
            )
          : undefined,
        governed = governance[tool.tool_id],
        policy = policyDecisions.find((row) => row.scanner_id === tool.tool_id);
      let bucket: ScannerBucket,
        reason = match.reason;
      if (
        policy?.decision === "repo_disabled" ||
        policy?.decision === "guardrail_quarantined"
      ) {
        bucket = "not_applicable";
        reason = policy.reason;
      } else if (tool.state !== "active") {
        bucket = "roadmap";
        reason =
          tool.activation_requirements ||
          "The platform adapter is not yet implemented.";
      } else if (!match.applicable) bucket = "not_applicable";
      else if (tool.setup_mode === "zero_config_direct") {
        bucket = "active";
        reason = completeEvidence
          ? "This report contains complete execution evidence for the applicable zero-config scanner."
          : !executionChannel
            ? "This applicable zero-config scanner is enabled automatically, but this report contains no execution-channel evidence for it."
            : isCompleteChannelStatus(executionChannel.status)
              ? "The shared channel completed, but this report contains no exact per-tool execution proof for this enabled scanner."
              : zeroConfigExecutionReason(executionChannel);
      }
      else if (tool.setup_mode === "auth_or_byok_required") {
        const controlsReady =
          governed?.vault.status === "active" &&
          governed.budget.enforcement_status === "ready" &&
          governed.budget.provider_status === "configured";
        bucket = controlsReady && completeEvidence ? "active" : "ready";
        reason = !controlsReady
          ? "An isolated per-scanner key and fail-closed budget/provider checks are required."
          : completeEvidence
            ? "Per-scanner controls are ready and this report contains complete execution evidence."
            : "Per-scanner controls are ready, but this report has no complete execution evidence; run or retry analysis.";
      } else if (configured && completeEvidence) {
        bucket = "active";
        reason =
          "The reviewed configuration is ready and this report contains complete execution evidence.";
      } else if (configured) {
        bucket = "ready";
        reason =
          "The reviewed configuration is ready, but this report has no complete execution evidence; run or retry analysis.";
      } else {
        bucket = "ready";
        reason =
          tool.setup_mode === "repo_config_required"
            ? "Repository or runtime configuration is required."
            : "An approved external service connection is required.";
      }
      return {
        ...tool,
        upstream_url,
        bucket,
        applicable: match.applicable,
        reason,
        domain_group: domainGroup(tool),
        configured,
      };
    })
    .sort((left, right) => left.tool.localeCompare(right.tool));
}

export function deriveRepoSetup(profile: RepoProfile, tool: PortfolioTool) {
  const frameworks = new Set((profile.frameworks || []).map((row) => row.name)),
    managers = new Set((profile.package_managers || []).map((row) => row.name));
  let port = 4173,
    start_command = "";
  if (frameworks.has("Vite"))
    start_command = "npm run preview -- --host 127.0.0.1 --port 4173";
  else if (frameworks.has("Next.js")) {
    port = 3000;
    start_command = "npm run start -- --hostname 127.0.0.1 --port 3000";
  } else if (frameworks.has("FastAPI")) {
    port = 8088;
    start_command =
      "python -m uvicorn app.main:app --host 127.0.0.1 --port 8088";
  } else if (managers.has("npm"))
    start_command = "npm run start -- --host 127.0.0.1 --port 4173";
  else start_command = "<reviewed start command> --host 127.0.0.1 --port 4173";
  return {
    schema_version: "repo-scanner-setup-v1",
    scanner_id: tool.tool_id,
    target_url: `http://127.0.0.1:${port}/`,
    loopback_port: port,
    start_command,
    evidence_basis: [
      ...(profile.frameworks || []).map((row) => `framework:${row.name}`),
      ...(profile.package_managers || []).map(
        (row) => `package-manager:${row.name}`,
      ),
    ].slice(0, 8),
    notice:
      "Review this derived helper before committing configuration. It does not modify the repository or open a public target.",
  };
}
