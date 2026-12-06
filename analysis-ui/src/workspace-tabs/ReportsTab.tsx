import React,{useState} from 'react';
import {applicationEndpoint,reportFetch} from '../repositoryReports';
import {parseAppRoute} from '../appRoutes';
import {Button,Empty,message} from '../ui';

type Target={id:string;export_target_id?:string;scan_key?:string;head_sha:string;report?:string;audit_bundle?:{asset:string;bytes:number;sha256:string}};
const ThreatReport=React.lazy(()=>import('../ThreatReport').then(module=>({default:module.ThreatReport})));

export default function ReportsTab({target}:{target:Target}){
 const current=parseAppRoute(),projectId=('projectId' in current?current.projectId:'')||'';
 const[downloading,setDownloading]=useState(false);
 const downloadAudit=async()=>{
   if(!applicationEndpoint||!target.scan_key){message.error('Canonical scan identity is unavailable.');return;}
  setDownloading(true);
  try{
   const query=new URLSearchParams({project_id:projectId,target_id:target.export_target_id||target.id,format:'audit-zip'});
    query.set('scan_key',target.scan_key);
   const response=await reportFetch(`${applicationEndpoint}/api/report-export?${query}`);
   if(!response.ok){let value:{error?:string}={};try{value=await response.json()}catch{}throw new Error(value.error||'Audit bundle download failed.')}
   const blob=await response.blob(),url=URL.createObjectURL(blob),anchor=document.createElement('a');
   anchor.href=url;anchor.download=`audit-${projectId}-${target.head_sha.slice(0,12)}.zip`;anchor.click();
   window.setTimeout(()=>URL.revokeObjectURL(url),1000);message.success('Sanitized audit bundle downloaded.');
  }catch(reason){message.error(reason instanceof Error?reason.message:'Audit bundle download failed.')}finally{setDownloading(false)}
 };
 return <section className="workspace-tab workspace-tab-reports report-workspace"><header className="report-workspace-heading"><div><span className="eyebrow">REPORT EXPORTS</span><h2>Downloadable reports</h2><p>Download portable evidence for this immutable revision. Investigate individual findings in Issues.</p></div>{target.audit_bundle&&<Button type="primary" loading={downloading} onClick={downloadAudit}>Download sanitized audit ZIP</Button>}</header>{target.report?<React.Suspense fallback={<div className="workspace-loading" role="status">Opening report…</div>}><ThreatReport reportPath={target.report} targetSha={target.head_sha}/></React.Suspense>:<Empty description="The immutable report is unavailable for this revision."/>}</section>;
}
