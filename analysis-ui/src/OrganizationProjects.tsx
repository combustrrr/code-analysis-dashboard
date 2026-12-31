import {useEffect,useState,type ReactNode} from 'react';
import type {useLaunchAuth} from './useLaunchAuth';
import {routeHash} from './appRoutes';
import type {ProjectRegister} from './projectRegister';
import {admissionSummary,tenancyMessage,type AdmittedRepository} from './organizationCopy';

type Auth=ReturnType<typeof useLaunchAuth>;
export type OrganizationProjectsState={projects?:AdmittedRepository[];truncated:boolean;error:string};

// Repositories the active organization admitted on its own GitHub App installation. The Worker resolves the organization; the browser never names one.
export function useOrganizationProjects(auth:Auth,revision=0):OrganizationProjectsState|undefined{
 const organizationId=auth.session?.active_organization_id||'';
 const [state,setState]=useState<OrganizationProjectsState>({truncated:false,error:''});
 useEffect(()=>{
  if(!organizationId)return;let current=true;if(!revision)setState({truncated:false,error:''});
  auth.api<{projects:AdmittedRepository[];truncated?:boolean}>('organization-projects').then(value=>{if(current)setState({projects:value.projects,truncated:value.truncated===true,error:''});}).catch(reason=>{if(current)setState({truncated:false,error:tenancyMessage(reason,'Organization repositories are unavailable.')});});
  return()=>{current=false;};
 },[organizationId,revision]);
 return organizationId?state:undefined;
}

export function OrganizationRepositories({state,registry,reviewedAvailable,analyze}:{state?:OrganizationProjectsState;registry?:ProjectRegister;reviewedAvailable:boolean;analyze?:(project:AdmittedRepository)=>ReactNode}){
 if(!state)return null;
 const {projects,truncated,error}=state;
 return <section className="organization-repositories" aria-labelledby="organization-repositories-title">
  <header><h2 id="organization-repositories-title">Organization repositories</h2>{projects&&<span className="count-pill">{projects.length} admitted</span>}</header>
  {error&&<p role="alert">{error}</p>}
  {!error&&!projects&&<p role="status">Checking admitted repositories…</p>}
  {projects&&truncated&&<p role="status">Only part of the list could be checked in one request. Some admitted repositories are not shown.</p>}
  {projects&&projects.length===0&&<p role="status">No repositories are admitted for this organization yet. An Organization Admin admits a repository from Onboard repository.</p>}
  {projects&&projects.length>0&&<ul className="organization-repository-list">{projects.map(project=>{
   const match=reviewedAvailable?registry?.projects.find(entry=>entry.source_repository.toLowerCase()===project.repository.toLowerCase()):undefined,published=Boolean(match&&(match.current_report||match.published_sha));
   return <li key={`${project.installation_id}:${project.id}`}>
    <div className="organization-repository-head"><strong>{project.repository}</strong><span className={`admission-badge ${project.admission_status}`}>{project.admission_status==='active'?'Admitted':'Revoked'}</span></div>
    <p>{admissionSummary(project.admission_status,{published},reviewedAvailable)}</p>
    {match&&published&&<a className="project-action" href={routeHash({kind:'project',projectId:match.id,view:'issues'})}>Open report</a>}
    {project.admission_status==='active'&&analyze?.(project)}
   </li>;})}</ul>}
 </section>;
}
