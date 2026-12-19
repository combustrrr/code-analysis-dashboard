import { safeGithubUrl } from './safeUrls';
import { effectiveFindingEvidenceState, normalizeFindingEvidence, type FindingEvidence, type FindingEvidenceState } from './findingEvidence';

export type ThreatFinding = {
  finding_id: string; category: string; severity: string; evidence_sources: string[]; guidance_source: string;
  guidance_match: string; title: string; explanation: string; impact: string; remediation_steps: string[];
  references: string[]; message: string; file: string; line: number; rule: string; scanners: string[];
  observation_ids?: string[];
  evidence_provenance?: Array<{ observation_id: string; scanner?: string; workflow_run_id?: string | number; attempt?: number; source_sha?: string; artifact?: string }>;
  uncertainty_notice?: boolean;
  evidence?: FindingEvidence;
  effective_evidence_state?:FindingEvidenceState;
};

export type ThreatReportData = {
  schema_version: string; report_id: string; analysis_id?: string; immutable: boolean; source_repository?: string; ref?: string; pr?: number; target_sha: string; analysis_timestamp?: string; report_generation_timestamp?: string; tooling_sha?: string; generated_at: string;
  guidance_catalog_version: string; generator_version: string; status: string; limitations: string[];
  coverage: { status: string; expected_channels: string[]; available_channels: string[]; incomplete_channels: string[]; positioning_statement?: string; summary?: Record<string, number>; channel_matrix?: Array<{ channel: string; name: string; raw_status: string; normalized_status: string; reason: string; finding_count: number | null }> };
  metrics: { findings_total: number; observations_total?:number; findings_by_evidence_state?:Record<string,number>; retained_findings_by_evidence_state?:Record<string,number>; findings_by_source_classification?:Record<string,number>; retained_findings_by_source_classification?:Record<string,number>; gate_candidate_total?:number; retained_gate_candidate_total?:number; findings_by_category: Record<string, number>; findings_by_severity: Record<string, number>; advisories_total: number; guidance_matched: number; guidance_fallback: number };
  findings: ThreatFinding[];
  truncated?: boolean; findings_truncated?:boolean; truncation_notice?: string; truncation_reason?: string; findings_retained?: number; findings_omitted?: number;
};

type MultiReportFilter=string|string[];
export type ReportFilterSnapshot = { query?: string; severity?: MultiReportFilter; evidenceState?:MultiReportFilter; category?: MultiReportFilter; guidance?: MultiReportFilter; scanner?: MultiReportFilter; rule?: MultiReportFilter; file?: string; files?: string[]; directory?: MultiReportFilter; location?: string };
export type ExportScope = 'complete' | 'filtered';
export type PdfExportModel = {
  report: ThreatReportData; findings: ThreatFinding[]; scope: ExportScope; filters: ReportFilterSnapshot;
  exportedAt: string; sourceUrl?: string; totalSelected: number;
};

export function hasActiveFilters(filters: ReportFilterSnapshot): boolean {
  return Object.values(filters).some(value => Array.isArray(value)?value.length>0:String(value||'').trim().length > 0);
}

export function normalizeThreatReportEvidence(report: ThreatReportData): ThreatReportData {
  const evaluatedAt=report.report_generation_timestamp||report.generated_at;
  const findings = Array.isArray(report.findings)
    ? report.findings.map(finding => {
        const evidence=normalizeFindingEvidence(finding.evidence,finding.finding_id);
        return{...finding,evidence,effective_evidence_state:effectiveFindingEvidenceState(evidence,evaluatedAt)};
      })
    : [];
  const byState: Record<string, number> = {};
  const bySource: Record<string, number> = {};
  let gateCandidates = 0;
  for (const finding of findings) {
    const evidence = finding.evidence!;
    const state=finding.effective_evidence_state||'incomplete';
    byState[state] = (byState[state] || 0) + 1;
    bySource[evidence.source_classification] = (bySource[evidence.source_classification] || 0) + 1;
    if (evidence.gate_candidate) gateCandidates += 1;
  }
  const total=Number.isInteger(report.metrics?.findings_total)&&report.metrics.findings_total>=0?report.metrics.findings_total:findings.length;
  const truncated=report.truncated===true||report.findings_truncated===true||findings.length<total;
  const object=(value:unknown):value is Record<string,unknown>=>value!==null&&typeof value==='object'&&!Array.isArray(value);
  const validCounter=(value:unknown,allowed:Set<string>)=>object(value)&&Object.keys(value).every(key=>allowed.has(key)&&Number.isInteger(value[key])&&Number(value[key])>=0)&&Object.values(value).reduce<number>((sum,count)=>sum+Number(count),0)===total;
  const allowedStates=new Set(['observed','reproduced','confirmed','disputed','false_positive','accepted_risk','incomplete','fixed','regressed']);
  const allowedSources=new Set(['production_source','generated_source','test_source','benchmark_fixture','security_canary','third_party_artifact','unknown']);
  const stateCounts=truncated&&validCounter(report.metrics.findings_by_evidence_state,allowedStates)?report.metrics.findings_by_evidence_state!:(truncated?{incomplete:total}:byState);
  const sourceCounts=truncated&&validCounter(report.metrics.findings_by_source_classification,allowedSources)?report.metrics.findings_by_source_classification!:(truncated?{unknown:total}:bySource);
  const fullGate=truncated&&Number.isInteger(report.metrics.gate_candidate_total)&&Number(report.metrics.gate_candidate_total)>=0&&Number(report.metrics.gate_candidate_total)<=total?Number(report.metrics.gate_candidate_total):truncated?0:gateCandidates;
  return {
    ...report,
    findings,
    metrics: {
      ...report.metrics,
      findings_by_evidence_state: stateCounts,
      retained_findings_by_evidence_state: byState,
      findings_by_source_classification: sourceCounts,
      retained_findings_by_source_classification: bySource,
      gate_candidate_total: fullGate,
      retained_gate_candidate_total: gateCandidates,
    },
  };
}

export function threatFindingEvidenceState(finding:ThreatFinding){return finding.effective_evidence_state||'incomplete'}

export function filterThreatFindings(findings: ThreatFinding[], filters: ReportFilterSnapshot): ThreatFinding[] {
  const needle = (filters.query||'').trim().toLowerCase();
  const directory=(file:string)=>file.includes('/')?file.slice(0,file.lastIndexOf('/')):'(root)';
  const location=(finding:ThreatFinding)=>finding.file&&finding.line>0?`${finding.file}#L${finding.line}`:'';
  const selected=(filter:MultiReportFilter|undefined,value:string)=>!filter||(Array.isArray(filter)?!filter.length||filter.includes(value):filter===value);
  const scanners=Array.isArray(filters.scanner)?filters.scanner:filters.scanner?[filters.scanner]:[];
  return findings.filter(finding =>
    selected(filters.severity,finding.severity) &&
    selected(filters.evidenceState,threatFindingEvidenceState(finding)) &&
    selected(filters.category,finding.category) &&
    selected(filters.guidance,finding.guidance_source) &&
    (!scanners.length || finding.scanners.some(scanner=>scanners.includes(scanner))) &&
    selected(filters.rule,finding.rule) &&
    (!filters.file || finding.file === filters.file) &&
    (!filters.files?.length || filters.files.includes(finding.file)) &&
    selected(filters.directory,directory(finding.file)) &&
    (!filters.location || (filters.location === 'located' ? !!location(finding) : filters.location === 'unlocated' ? !location(finding) : location(finding) === filters.location)) &&
    (!needle || `${finding.title} ${finding.message} ${finding.file} ${finding.rule} ${finding.scanners.join(' ')}`.toLowerCase().includes(needle))
  );
}

export function sourceLocationUrl(report: ThreatReportData, finding: ThreatFinding): string | undefined {
  if (!report.source_repository || !/^[0-9a-f]{40}$/i.test(report.target_sha) || !finding.file) return undefined;
  const repo = report.source_repository.replace(/^https?:\/\/github\.com\//i, '').replace(/\.git$/i, '');
  if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repo)) return undefined;
  const safePath = finding.file.split('/').map(encodeURIComponent).join('/');
  return safeGithubUrl(`https://github.com/${repo}/blob/${report.target_sha}/${safePath}${finding.line > 0 ? `#L${finding.line}` : ''}`);
}

export function safeExportBaseName(report: ThreatReportData, scope: ExportScope): string {
  const repo = (report.source_repository || 'threat-report').split('/').pop() || 'threat-report';
  const clean = repo.normalize('NFKD').replace(/[^A-Za-z0-9._-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 70) || 'threat-report';
  const sha = /^[0-9a-f]{7,40}$/i.test(report.target_sha) ? report.target_sha.slice(0, 12) : 'unknown-sha';
  return `${clean}-${sha}-${scope}`;
}

export function buildPdfModel(report: ThreatReportData, scope: ExportScope, filters: ReportFilterSnapshot, exportedAt = new Date().toISOString()): PdfExportModel {
  const selected = scope === 'complete' ? [...report.findings] : filterThreatFindings(report.findings, filters);
  return { report, scope, filters: { ...filters }, exportedAt, sourceUrl: undefined, findings: selected, totalSelected: selected.length };
}
