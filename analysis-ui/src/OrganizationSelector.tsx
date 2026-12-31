import {useState} from 'react';
import {AppShell} from './AppShell';
import {navigateAppHash,routeHash} from './appRoutes';
import type {useLaunchAuth} from './useLaunchAuth';

type Auth=ReturnType<typeof useLaunchAuth>;
export function OrganizationSelector({auth}:{auth:Auth}){
 const [busy,setBusy]=useState(false),[error,setError]=useState('');const organizations=auth.session?.organizations||[];
 const choose=async(id:string)=>{setBusy(true);setError('');try{await auth.api('session/active-organization',{organization_id:id});location.assign(`${location.pathname}${location.search}${routeHash({kind:'projects'})}`);location.reload();}catch(reason){setError(reason instanceof Error?reason.message:'The organization is no longer available.');setBusy(false);}};
 return <AppShell auth={auth}><main className="workspace-home"><section className="journey-state route" aria-labelledby="organization-title"><p className="journey-eyebrow">Organization access</p><h1 id="organization-title">{organizations.length?'Choose an organization':'No organization membership yet'}</h1><p>{organizations.length?'Select the organization you want to work in. Your evidence workspace will stay bound to that choice.':'Your GitHub account has no active membership. It may not have been invited or assigned a role yet, it may have been removed, or the organization may be suspended. Ask a Platform Admin or organization administrator, then sign in again.'}</p>{error&&<p role="alert">{error}</p>}{organizations.length?<div className="organization-choice-list">{organizations.map(org=><button type="button" key={org.id} disabled={busy} onClick={()=>void choose(org.id)}><strong>{org.name}</strong><span>{org.slug} · {org.role.replace('_',' ')}</span></button>)}</div>:<button type="button" onClick={()=>auth.signOut()}>Sign out</button>}</section></main></AppShell>;
}
