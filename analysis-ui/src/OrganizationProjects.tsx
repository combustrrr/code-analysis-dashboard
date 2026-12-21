import {useEffect,useState} from 'react';
import type {useLaunchAuth} from './useLaunchAuth';

type Auth=ReturnType<typeof useLaunchAuth>;
type OrganizationProject={id:string;repository:string;installation_id:number;admission_status:'active'|'revoked';updated_at:string};

// Repositories the active organization admitted on its own GitHub App installation. The Worker resolves the organization; the browser never names one.
export function OrganizationProjects({auth}:{auth:Auth}){
 const organizationId=auth.session?.active_organization_id||'';
 const [projects,setProjects]=useState<OrganizationProject[]>(),[truncated,setTruncated]=useState(false),[error,setError]=useState('');
 useEffect(()=>{
  if(!organizationId)return;let current=true;setProjects(undefined);setError('');
  auth.api<{projects:OrganizationProject[];truncated?:boolean}>('organization-projects').then(value=>{if(current){setProjects(value.projects);setTruncated(value.truncated===true);}}).catch(reason=>{if(current)setError(reason instanceof Error?reason.message:'Organization repositories are unavailable.');});
  return()=>{current=false;};
 },[organizationId]);
 if(!organizationId)return null;
 return <section className="organization-projects" aria-labelledby="organization-projects-title">
  <h2 id="organization-projects-title">Organization repositories</h2>
  {error&&<p role="alert">{error}</p>}
  {!error&&!projects&&<p role="status">Checking admitted repositories…</p>}
  {projects&&projects.length===0&&<p role="status">No repositories are admitted for this organization yet. An Organization Admin admits a repository from the onboarding panel.</p>}
  {projects&&truncated&&<p role="status">Only part of the list could be checked in one request. Some admitted repositories are not shown.</p>}
  {projects&&projects.length>0&&<ul>{projects.map(project=><li key={`${project.installation_id}:${project.id}`}><strong>{project.repository}</strong> <span>{project.admission_status==='active'?'Admitted':'Admission revoked'}</span></li>)}</ul>}
 </section>;
}
