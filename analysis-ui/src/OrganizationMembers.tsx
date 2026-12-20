import {FormEvent,useEffect,useState} from 'react';
import './workspace.css';
import {AppShell} from './AppShell';
import type {useLaunchAuth} from './useLaunchAuth';

type Auth=ReturnType<typeof useLaunchAuth>;
type Member={github_user_id:number;github_login:string;role:string;status:string;updated_at:string};
const roles=['org_admin','developer','viewer'] as const;

export function OrganizationMembers({auth}:{auth:Auth}){
 const [members,setMembers]=useState<Member[]>([]),[error,setError]=useState(''),[message,setMessage]=useState('');
 const [githubId,setGithubId]=useState(''),[login,setLogin]=useState(''),[role,setRole]=useState<(typeof roles)[number]>('developer');
 const canManage=auth.session?.organization_role==='org_admin'||auth.session?.is_platform_admin;
 const endpoint='admin/organizations/'+encodeURIComponent(auth.session?.active_organization_id||'')+'/members';
 const load=async()=>{try{setError('');const value=await auth.api<{members:Member[]}>(endpoint);setMembers(value.members);}catch(reason){setError(reason instanceof Error?reason.message:'Members unavailable.');}};
 useEffect(()=>{if(canManage)void load();},[canManage]);
 const invite=async(event:FormEvent)=>{event.preventDefault();setError('');try{await auth.api(endpoint+'/invite',{github_user_id:Number(githubId),github_login:login,role});setGithubId('');setLogin('');setMessage('Invitation recorded as pending. The member has no access until an administrator assigns a role.');await load();}catch(reason){setError(reason instanceof Error?reason.message:'Invitation failed.');}};
 const update=async(member:Member,action:'role'|'revoke')=>{if(action==='revoke'&&!window.confirm(`Revoke ${member.github_login}? This immediately removes organization access.`))return;const nextRole=action==='role'?window.prompt('Role: org_admin, developer, or viewer',member.role):undefined;if(action==='role'&&(!nextRole||!roles.includes(nextRole as (typeof roles)[number])))return;try{const path=action==='role'&&member.status==='pending'?'assign':action;await auth.api(endpoint+'/'+path,action==='role'?{github_user_id:member.github_user_id,role:nextRole}:{github_user_id:member.github_user_id});setMessage('Membership updated.');await load();}catch(reason){setError(reason instanceof Error?reason.message:'Membership update failed.');}};
 if(!canManage)return <AppShell auth={auth}><main className="workspace-home"><section className="journey-state route"><h1>Members unavailable</h1><p>Organization Admin or Platform Admin access is required.</p></section></main></AppShell>;
 return <AppShell auth={auth}><main className="workspace-home admin-workspace"><p className="journey-eyebrow">Organization administration</p><h1>Members &amp; Roles</h1><p>Membership changes are checked on every request. The last active Org Admin cannot be removed or demoted.</p>{message&&<p role="status">{message}</p>}{error&&<p role="alert">{error}</p>}
  <section><h2>Invite or assign a member</h2><form onSubmit={invite}><label>GitHub numeric user ID<input value={githubId} onChange={event=>setGithubId(event.target.value)} inputMode="numeric" pattern="[1-9][0-9]{0,19}" required/></label><label>GitHub login<input value={login} onChange={event=>setLogin(event.target.value)} pattern="[A-Za-z0-9-]{1,39}" required/></label><label>Role<select value={role} onChange={event=>setRole(event.target.value as (typeof roles)[number])}>{roles.map(value=><option key={value}>{value}</option>)}</select></label><button type="submit">Invite member</button></form></section>
  <section><h2>Members</h2>{members.length===0?<p role="status">No members are recorded for this organization.</p>:members.map(member=><article key={member.github_user_id}><strong>{member.github_login}</strong><span>{member.role} / {member.status}</span>{member.status!=='revoked'&&<><button type="button" onClick={()=>void update(member,'role')}>{member.status==='pending'?'Assign role':'Change role'}</button><button type="button" onClick={()=>void update(member,'revoke')}>Revoke</button></>}</article>)}</section>
 </main></AppShell>;
}
