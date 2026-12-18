import { describe, expect, test } from 'vitest';
import { buildPdfModel, filterThreatFindings, hasActiveFilters, normalizeThreatReportEvidence, safeExportBaseName, sourceLocationUrl, type ThreatReportData } from './threatReportExportModel';

const report: ThreatReportData = {
  schema_version: '1', report_id: 'report-1', immutable: true, source_repository: 'owner/repo', ref: 'main', target_sha: 'a'.repeat(40), generated_at: '2026-10-20T00:00:00Z', guidance_catalog_version: 'cat-1', generator_version: 'gen-1', status: 'completed', limitations: [],
  coverage: { status: 'complete', expected_channels: [], available_channels: [], incomplete_channels: [] },
  metrics: { findings_total: 1, findings_by_category: {}, findings_by_severity: {}, advisories_total: 0, guidance_matched: 1, guidance_fallback: 0 },
  findings: [{ finding_id: 'f-1', category: 'security', severity: 'HIGH', evidence_sources: ['scanner'], guidance_source: 'catalog', guidance_match: 'rule', title: 'Unicode café 漢字', explanation: 'explanation', impact: 'impact', remediation_steps: ['fix'], references: [], message: 'message', file: 'src/a b.ts', line: 12, rule: 'rule', scanners: ['scanner'] }],
};

describe('threat report export model', () => {
  test('complete scope ignores filters while filtered scope freezes the selection', () => {
    const filters = { query: 'does-not-match', severity: 'HIGH', category: '', guidance: '' };
    expect(buildPdfModel(report, 'complete', filters).totalSelected).toBe(1);
    expect(buildPdfModel(report, 'filtered', filters).totalSelected).toBe(0);
    filters.query = '';
    expect(buildPdfModel(report, 'filtered', { query: 'café', severity: '', category: '', guidance: '' }).findings[0].finding_id).toBe('f-1');
  });

  test('detects filters and builds safe exact-SHA links and filenames', () => {
    expect(hasActiveFilters({ query: ' ', severity: '', category: '', guidance: '' })).toBe(false);
    expect(hasActiveFilters({ query: '', severity: 'HIGH', category: '', guidance: '' })).toBe(true);
    expect(sourceLocationUrl(report, report.findings[0])).toBe(`https://github.com/owner/repo/blob/${'a'.repeat(40)}/src/a%20b.ts#L12`);
    expect(safeExportBaseName(report, 'complete')).toBe(`repo-${'a'.repeat(12)}-complete`);
    expect(filterThreatFindings(report.findings, { query: '', severity: 'LOW', category: '', guidance: '' })).toHaveLength(0);
    expect(filterThreatFindings(report.findings, { scanner: 'scanner', rule: 'rule', file: 'src/a b.ts', directory: 'src', location: 'src/a b.ts#L12' })).toHaveLength(1);
    expect(filterThreatFindings(report.findings, { location: 'unlocated' })).toHaveLength(0);
  });

  test('keeps every selected finding in one PDF model', () => {
    const many = { ...report, findings: Array.from({ length: 251 }, (_, index) => ({ ...report.findings[0], finding_id: `f-${index}` })) };
    const model = buildPdfModel(many, 'complete', { query: '', severity: '', category: '', guidance: '' }, '2026-10-20T01:00:00Z');
    expect(model.findings).toHaveLength(251);
    expect(model.exportedAt).toBe('2026-10-20T01:00:00Z');
  });

  test('includes findings from every selected file path', () => {
    const findings=[report.findings[0],{...report.findings[0],finding_id:'f-2',file:'src/b.ts'},{...report.findings[0],finding_id:'f-3',file:'src/c.ts'}];
    expect(filterThreatFindings(findings,{files:['src/a b.ts','src/b.ts']}).map(finding=>finding.finding_id)).toEqual(['f-1','f-2']);
    expect(hasActiveFilters({files:[]})).toBe(false);
    expect(hasActiveFilters({files:['src/a b.ts']})).toBe(true);
  });

  test('uses OR within a filter and AND across filter dimensions', () => {
    const findings=[
      report.findings[0],
      {...report.findings[0],finding_id:'f-2',severity:'MEDIUM',file:'src/b.ts',scanners:['other']},
      {...report.findings[0],finding_id:'f-3',severity:'LOW',file:'test/c.ts',scanners:['scanner']},
    ];
    expect(filterThreatFindings(findings,{severity:['HIGH','MEDIUM']})).toHaveLength(2);
    expect(filterThreatFindings(findings,{scanner:['scanner','other']})).toHaveLength(3);
    expect(filterThreatFindings(findings,{severity:['HIGH','MEDIUM'],files:['src/b.ts','test/c.ts']})).toEqual([findings[1]]);
  });

  test('fails malformed evidence and inconsistent confirmed totals closed', () => {
    const untrusted = {
      ...report,
      metrics: { ...report.metrics, findings_by_evidence_state: { confirmed: 999 }, gate_candidate_total: 999 },
      findings: [{ ...report.findings[0], evidence: { state: 'confirmed' } }],
    } as unknown as ThreatReportData;
    const normalized = normalizeThreatReportEvidence(untrusted);
    expect(normalized.findings[0].evidence?.state).toBe('incomplete');
    expect(normalized.metrics.findings_by_evidence_state).toEqual({ incomplete: 1 });
    expect(normalized.metrics.gate_candidate_total).toBe(0);
  });

  test('preserves validated full-population metrics for truncated reports', () => {
    const truncated = {
      ...report,
      findings_truncated: true,
      metrics: {
        ...report.metrics,
        findings_total: 10,
        findings_by_evidence_state: { observed: 9, confirmed: 1 },
        findings_by_source_classification: { production_source: 10 },
        gate_candidate_total: 8,
      },
    };
    const normalized = normalizeThreatReportEvidence(truncated);
    expect(normalized.metrics.findings_by_evidence_state).toEqual({ observed: 9, confirmed: 1 });
    expect(normalized.metrics.retained_findings_by_evidence_state).toEqual({ incomplete: 1 });
    expect(normalized.metrics.gate_candidate_total).toBe(8);
    expect(normalized.metrics.retained_gate_candidate_total).toBe(0);
  });

  test('evaluates accepted-risk expiry at the immutable report time',()=>{
    const identity={source_identity:{repository:'owner/repo',branch_name:'main',pr_number:null,head_sha:'a'.repeat(40),workflow_run_id:1,workflow_run_attempt:1},scanner_identity:{scanner_families:['Semgrep'],scanner_versions:['1.0'],tooling_sha:'b'.repeat(40),profile_digest:'c'.repeat(64)},policy_identity:{policy_digest:'d'.repeat(64)}};
    const transition=(from_state:string|null,to_state:string,occurred_at:string,expires_at:string|null,evidence_ref:string|null)=>({from_state,to_state,actor:evidence_ref?'reviewer:1':'system:canonicalizer',occurred_at,reason:'Retained review evidence.',expires_at,authorization:{kind:evidence_ref?'authorized_reviewer':'system',evidence_ref},...identity,supporting_evidence_refs:['scan:1']});
    const history=[transition(null,'observed','2026-12-18T00:00:00Z',null,null),transition('observed','confirmed','2026-12-18T01:00:00Z',null,'review:1'),transition('confirmed','accepted_risk','2026-12-18T02:00:00Z','2026-12-19T02:00:00Z','review:2')];
    const evidence={schema_version:'finding-evidence-state-v1',state:'accepted_risk',source_classification:'production_source',gate_candidate:true,gate_reasons:['candidate'],current_support:{source_identity:history[0].source_identity,scanner_identity:history[0].scanner_identity,policy_identity:history[0].policy_identity,supporting_evidence_refs:history[0].supporting_evidence_refs},transition_history:history};
    const value={...report,generated_at:'2026-12-18T03:00:00Z',findings:[{...report.findings[0],evidence}]} as unknown as ThreatReportData;
    expect(normalizeThreatReportEvidence(value).findings[0].effective_evidence_state).toBe('accepted_risk');
    expect(normalizeThreatReportEvidence({...value,generated_at:'2026-12-20T03:00:00Z'}).findings[0].effective_evidence_state).toBe('confirmed');
  });
});
