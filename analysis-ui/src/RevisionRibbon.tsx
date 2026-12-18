import {Select,Tag,type SelectProps} from './ui';
import {BranchesOutlined,ClockCircleOutlined,SafetyCertificateOutlined} from './icons';

type Target={id:string;label:string;kind:string;head_sha:string;status:string;lifecycle_status?:string};
export type RevisionFreshness='current'|'behind'|'unknown';

export function revisionFreshness(publishedRevision?:string,targetHead?:string):RevisionFreshness{
 const published=String(publishedRevision||'').trim().toLowerCase();
 const head=String(targetHead||'').trim().toLowerCase();
 if(!published||!head)return'unknown';
 return published===head?'current':'behind';
}

export function displayedTargetHead(publishedTargetHead?:string,verifiedComparableHead?:string){
 return String(verifiedComparableHead||publishedTargetHead||'').trim()||undefined;
}

export function freshnessComparisonHead(publishedRevision?:string,publishedTargetHead?:string,verifiedComparableHead?:string){
 const live=String(verifiedComparableHead||'').trim();
 if(live)return live;
 const published=String(publishedRevision||'').trim().toLowerCase();
 const target=String(publishedTargetHead||'').trim().toLowerCase();
 return published&&target&&published!==target?publishedTargetHead:undefined;
}

export function RevisionRibbon({repository,target,targets,freshness,statusLabel,coverage,published,publishedRevision,targetHead,onTarget}:{repository:string;target?:Target;targets:Target[];freshness:RevisionFreshness;statusLabel:string;coverage:string;published?:string;publishedRevision?:string;targetHead?:string;onTarget:(id:string)=>void}){
 const groups=['branch','pr','commit'].map(kind=>({label:kind==='branch'?'Branches':kind==='pr'?'Pull requests':'Commits',options:targets.filter(item=>item.kind===kind).map(item=>({value:item.id,label:item.kind==='commit'?`${item.head_sha.slice(0,12)} · exact commit`:item.label}))})).filter(group=>group.options.length>0);
 const options:SelectProps['options']=groups.length===1?groups[0].options:groups;
 return <section className="revision-ribbon" aria-label="Selected analysis revision">
  <div className="revision-repository"><span>Project</span><strong>{repository}</strong></div>
  {targets.length>1&&<div className="revision-target"><BranchesOutlined/><Select aria-label="Target revision" showSearch optionFilterProp="label" value={target?.id} placeholder="Choose revision" onChange={onTarget} options={options}/></div>}
  <div className="revision-fact"><SafetyCertificateOutlined/><span>Published Revision<strong title={publishedRevision}>{publishedRevision?.slice(0,12)||'Unavailable'}</strong></span></div>
  <div className="revision-fact"><BranchesOutlined/><span>Selected target head<strong title={targetHead}>{targetHead?.slice(0,12)||'Unavailable'}</strong></span></div>
  <div className="revision-fact"><span className={`state-dot state-${statusLabel.toLowerCase()}`}/><span>Coverage<strong>{coverage}</strong></span></div>
  <div className="revision-fact"><ClockCircleOutlined/><span>Published<strong>{published?new Date(published).toLocaleDateString():'Unavailable'}</strong></span></div>
  <div className="revision-freshness"><Tag>{freshness==='current'?'Target current':freshness==='behind'?'Newer target revision awaiting analysis':'Target freshness unavailable'}</Tag></div>
  <div className="revision-fact"><span className={`state-dot state-${target?.lifecycle_status||target?.status}`}/><span>Report<strong>{statusLabel}</strong></span></div>
 </section>;
}
