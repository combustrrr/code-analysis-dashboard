import { Alert, Button, Card, Input, Select, Space, Tag } from './ui';
import { DownloadOutlined, FilePdfOutlined } from './icons';
import { useEffect, useRef, useState } from 'react';
import { refreshRepositoryReports, repositoryJson } from './repositoryReports';
import { navigateAppHash, parseAppRoute, routeHash } from './appRoutes';
import { filterThreatFindings, hasActiveFilters, normalizeThreatReportEvidence, threatFindingEvidenceState, type ExportScope, type ReportFilterSnapshot, type ThreatReportData } from './threatReportExportModel';
import {MultiValuePicker} from './PathMultiPicker';
import {JourneyState} from './JourneyState';

export type { ThreatFinding, ThreatReportData } from './threatReportExportModel';

function download(name: string, value: string, type: string) {
  const url = URL.createObjectURL(new Blob([value], { type }));
  const link = document.createElement('a');
  link.href = url; link.download = name; document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function downloadBlob(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url; link.download = name; document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function ThreatReport({ reportPath, targetSha }: { reportPath: string; targetSha?: string }) {
  const [report, setReport] = useState<ThreatReportData>();
  const [markdown, setMarkdown] = useState('');
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [exporting, setExporting] = useState(false);
  const [exportProgress,setExportProgress]=useState(0);
  const [exportError, setExportError] = useState('');
  const pdfWorker=useRef<Worker|null>(null);
  const [filters,setFilters]=useState<ReportFilterSnapshot>({});

  useEffect(() => {
    const controller = new AbortController(); setReport(undefined); setMarkdown(''); setError('');
    repositoryJson<ThreatReportData>(`data/${reportPath}/threat-report.json`, controller.signal)
      .then(value => setReport(normalizeThreatReportEvidence(value)))
      .catch(cause => { if (cause.name !== 'AbortError') setError(cause.message || 'Report unavailable.'); });
    repositoryJson<string>(`data/${reportPath}/threat-report.md`, controller.signal).then(setMarkdown).catch(() => {});
    return () => controller.abort();
  }, [reportPath, retry]);
  useEffect(()=>()=>pdfWorker.current?.terminate(),[]);

  if (error) {
    const detail = error.toLowerCase(); const expired = detail.includes('expired') || detail.includes('freshness'); const missing = detail.includes('not found') || detail.includes('unavailable');
    return <Alert showIcon type="warning" title={expired ? 'Report expired' : missing ? 'Report temporarily unavailable' : 'Report could not be retrieved'} description={<>{error} <Space><Button type="link" onClick={() => { refreshRepositoryReports(); setRetry(value => value + 1); }}>Refresh report</Button><Button type="link" onClick={() => { const route = parseAppRoute(); if (route.kind === 'project') navigateAppHash(routeHash({ kind: 'project', projectId: route.projectId, view: 'issues', target: route.target }),{preserveScroll:true}); }}>Return to observations</Button></Space></>} />;
  }
  if (!report) return <JourneyState eyebrow="Opening exports" title="Preparing report downloads" description="The selected report will not change while its files are retrieved." steps={['Revision','Report','Downloads']} activeStep={1}/>;

  const exportPdf = async (scope:ExportScope) => {
    pdfWorker.current?.terminate();setExporting(true);setExportProgress(0);setExportError('');
    const worker=new Worker(new URL('./ThreatReportPdf.worker.ts',import.meta.url),{type:'module'});pdfWorker.current=worker;
    const id=crypto.randomUUID();
    worker.onmessage=(event:MessageEvent<{id:string;type:'progress'|'complete'|'error';percent?:number;blob?:Blob;filename?:string;message?:string}>)=>{
      if(event.data.id!==id)return;
      if(event.data.type==='progress'){setExportProgress(event.data.percent||0);return;}
      if(event.data.type==='complete'&&event.data.blob&&event.data.filename)downloadBlob(event.data.filename,event.data.blob);
      if(event.data.type==='error')setExportError(event.data.message||'The PDF could not be generated. No partial download was created.');
      worker.terminate();if(pdfWorker.current===worker)pdfWorker.current=null;setExporting(false);setExportProgress(0);
    };
    worker.onerror=()=>{setExportError('The PDF worker stopped unexpectedly. No partial download was created.');worker.terminate();if(pdfWorker.current===worker)pdfWorker.current=null;setExporting(false);setExportProgress(0);};
    worker.postMessage({id,report,scope,filters});
  };
  const cancelPdf=()=>{pdfWorker.current?.terminate();pdfWorker.current=null;setExporting(false);setExportProgress(0);setExportError('PDF generation was cancelled.');};

  const selected=filterThreatFindings(report.findings,filters),active=hasActiveFilters(filters);
  const values=(items:string[])=>[...new Set(items.filter(Boolean))].sort().map(value=>({value,label:value}));
  const locations=values(report.findings.map(f=>f.file&&f.line>0?`${f.file}#L${f.line}`:''));
  const directories=values(report.findings.map(f=>f.file.includes('/')?f.file.slice(0,f.file.lastIndexOf('/')):'(root)'));
  const setFilter=(key:keyof ReportFilterSnapshot,value:string)=>setFilters(current=>({...current,[key]:value}));
  const selectedValues=(value?:string|string[])=>Array.isArray(value)?value:value?[value]:[];

  return <section className="report-download-center" aria-label="Report downloads">
    {exportError && <Alert showIcon type="error" title="PDF export failed" description={`${exportError} JSON and Markdown downloads remain available.`} />}
    {report.coverage.incomplete_channels.length > 0 && <Alert showIcon type="warning" title="Some scanners did not complete" description="This report is incomplete. Unavailable scanner results are listed separately and are never counted as zero observations." />}
    <Card className="report-download-card">
      <div className="report-download-main">
        <div><span className="eyebrow">EVIDENCE REPORT · PDF</span><h3>Complete scanner evidence report</h3><p>Download all {report.findings.length.toLocaleString()} retained observations with their evidence states, source classifications, scanners, guidance, coverage limits, and revision details.</p></div>
        <Space><Button type="primary" icon={<FilePdfOutlined />} loading={exporting} onClick={()=>exportPdf('complete')}>{exporting ? `Building PDF ${exportProgress}%` : 'Download complete PDF'}</Button>{exporting&&<Button onClick={cancelPdf}>Cancel</Button>}</Space>
      </div>
      <dl className="report-download-facts">
        <div><dt>Repository</dt><dd>{report.source_repository || 'Unavailable'}</dd></div>
        <div><dt>Revision</dt><dd><code>{report.target_sha || targetSha || 'Unavailable'}</code></dd></div>
        <div><dt>Report ID</dt><dd><code>{report.report_id}</code></dd></div>
        <div><dt>Status</dt><dd><Tag>{report.status}</Tag></dd></div>
        <div><dt>Generated</dt><dd>{new Date(report.report_generation_timestamp || report.generated_at).toLocaleString()}</dd></div>
        <div><dt>Observations</dt><dd>{report.metrics.findings_total.toLocaleString()}</dd></div>
        <div><dt>Confirmed</dt><dd>{(report.metrics.findings_by_evidence_state?.confirmed||0).toLocaleString()}</dd></div>
        <div><dt>Reproduced</dt><dd>{(report.metrics.findings_by_evidence_state?.reproduced||0).toLocaleString()}</dd></div>
      </dl>
    </Card>
    <Card className="report-filter-export" title="Create a filtered observations report">
      <p>Choose which observations to include. The PDF records evidence states, filters, selected count, and report identity.</p>
      <div className="report-export-filters">
        <Input aria-label="Report search" placeholder="Search title, message, file, rule, or scanner" allowClear value={filters.query} onChange={event=>setFilter('query',event.target.value)}/>
        <MultiValuePicker label="Report severities" itemName="severity" options={values(report.findings.map(f=>f.severity)).map(option=>String(option.value))} value={selectedValues(filters.severity)} onChange={severity=>setFilters(current=>({...current,severity}))}/>
        <MultiValuePicker label="Report evidence states" itemName="evidence state" options={values(report.findings.map(threatFindingEvidenceState)).map(option=>String(option.value))} value={selectedValues(filters.evidenceState)} onChange={evidenceState=>setFilters(current=>({...current,evidenceState}))}/>
        <MultiValuePicker label="Report categories" itemName="category" options={values(report.findings.map(f=>f.category)).map(option=>String(option.value))} value={selectedValues(filters.category)} onChange={category=>setFilters(current=>({...current,category}))}/>
        <MultiValuePicker label="Report scanners" itemName="scanner" options={values(report.findings.flatMap(f=>f.scanners)).map(option=>String(option.value))} value={selectedValues(filters.scanner)} onChange={scanner=>setFilters(current=>({...current,scanner}))}/>
        <MultiValuePicker label="Report rules" itemName="rule" options={values(report.findings.map(f=>f.rule)).map(option=>String(option.value))} value={selectedValues(filters.rule)} onChange={rule=>setFilters(current=>({...current,rule}))}/>
        <MultiValuePicker label="Report files" itemName="file" searchPlaceholder="Search repository paths" options={values(report.findings.map(f=>f.file)).map(option=>String(option.value))} value={filters.files||[]} onChange={files=>setFilters(current=>({...current,file:undefined,files}))}/>
        <MultiValuePicker label="Report directories" itemName="directory" options={directories.map(option=>String(option.value))} value={selectedValues(filters.directory)} onChange={directory=>setFilters(current=>({...current,directory}))}/>
        <Select aria-label="Report location" showSearch optionFilterProp="label" value={filters.location||''} onChange={value=>setFilter('location',value)} options={[{value:'',label:'All locations'},{value:'located',label:'Any file and line'},{value:'unlocated',label:'Missing file or line'},...locations.map(option=>({...option,label:option.label.replace('#L',':')}))]}/>
      </div>
      <div className="report-filter-actions"><strong>{selected.length.toLocaleString()} of {report.findings.length.toLocaleString()} observations selected</strong><Space wrap><Button onClick={()=>setFilters({})} disabled={!active}>Clear report filters</Button><Button type="primary" icon={<FilePdfOutlined/>} loading={exporting} disabled={!active||!selected.length} onClick={()=>exportPdf('filtered')}>Download filtered PDF</Button>{exporting&&<Button onClick={cancelPdf}>Cancel</Button>}</Space></div>
      <span className="sr-only" aria-live="polite">{exporting?`PDF generation ${exportProgress} percent complete.`:exportError}</span>
      {!active&&<small>Choose at least one filter to create a filtered report. The complete PDF remains available above.</small>}
    </Card>
    <Card className="report-machine-exports" title="Machine-readable exports">
      <p>Use these files for audits, automation, or offline review.</p>
      <Space wrap><Button icon={<DownloadOutlined />} onClick={() => download('threat-report.json', JSON.stringify(report, null, 2), 'application/json')}>Download JSON</Button><Button icon={<DownloadOutlined />} disabled={!markdown} loading={!markdown} onClick={() => download('threat-report.md', markdown, 'text/markdown')}>Download Markdown</Button></Space>
    </Card>
    <p className="report-investigation-link">Want to inspect an observation or its source? <Button type="link" onClick={() => { const route = parseAppRoute(); if (route.kind === 'project') navigateAppHash(routeHash({ kind: 'project', projectId: route.projectId, view: 'issues', target: route.target }),{preserveScroll:true}); }}>Open Observations</Button></p>
  </section>;
}
