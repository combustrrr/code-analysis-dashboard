export type ProjectRegistry={execution_repository:{id:number;full_name:string};projects:Array<{id:string|number;source_repository?:string;preferred_branch?:string}>;[key:string]:unknown};
export type OrganizationSummary={id:string;slug:string;name:string;status:'active'|'suspended';role:'platform_admin'|'org_admin'|'developer'|'viewer';};
export type AuthSession={handle:string;login:string;user_id:number;role:'onboarding'|'read'|'write'|'admin';capabilities:{read:boolean;write:boolean;admin:boolean;onboard?:boolean};verified_at:string;is_platform_admin?:boolean;organizations?:OrganizationSummary[];active_organization_id?:string|null;active_organization?:OrganizationSummary|null;organization_role?:OrganizationSummary['role']|null};
export type AuthBootstrap={schema_version:'auth-bootstrap-v1';session:AuthSession;registry:ProjectRegistry;token?:string;login?:string};
export type AuthErrorAction='RETRY'|'SIGN_IN'|'SIGN_OUT'|'NONE';
export type AuthError={code:string;message:string;recoverable:boolean;action:AuthErrorAction;retry_after_seconds?:number};

export function decodeBootstrap(value:unknown):AuthBootstrap{
 const candidate=value as Partial<AuthBootstrap>|null,session=candidate?.session,registry=candidate?.registry;
 if(candidate?.schema_version!=='auth-bootstrap-v1'||!session||!registry||!/^[A-Za-z0-9_-]{12,128}$/.test(session.handle||'')||typeof session.login!=='string'||!Number.isSafeInteger(session.user_id)||!['onboarding','read','write','admin'].includes(session.role)||typeof session.capabilities?.read!=='boolean'||typeof session.capabilities?.write!=='boolean'||typeof session.capabilities?.admin!=='boolean'||(session.capabilities.onboard!==undefined&&typeof session.capabilities.onboard!=='boolean')||typeof session.verified_at!=='string'||!Number.isSafeInteger(registry.execution_repository?.id)||typeof registry.execution_repository?.full_name!=='string'||!Array.isArray(registry.projects))throw new Error('The authentication response is incompatible. Retry sign-in.');
 return candidate as AuthBootstrap;
}

export function decodeAuthError(value:unknown,status=0):AuthError{
 const candidate=value as {error?:Partial<AuthError>|string;code?:string;message?:string}|null;
 if(candidate?.error&&typeof candidate.error==='object'&&typeof candidate.error.code==='string'&&typeof candidate.error.message==='string')return{code:candidate.error.code,message:candidate.error.message,recoverable:candidate.error.recoverable!==false,action:candidate.error.action||'RETRY',...(Number.isFinite(candidate.error.retry_after_seconds)?{retry_after_seconds:candidate.error.retry_after_seconds}: {})};
 // An uncoded server failure is not a sign-in problem; only say so when the status is about identity.
 const code=candidate?.code||([0,401,403].includes(status)?'AUTH_UNAVAILABLE':'request_failed');
 const message=candidate?.message||(typeof candidate?.error==='string'?candidate.error:`Authentication failed (${status}).`);
 return{code,message,recoverable:!['viewer_not_authorized','session_invalid'].includes(code),action:['viewer_not_authorized','session_invalid'].includes(code)?'SIGN_OUT':'RETRY'};
}
