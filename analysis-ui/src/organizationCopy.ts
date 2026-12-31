// Plain-language copy for tenancy responses. The backend codes and statuses are unchanged; this only
// replaces wording that describes an expected state of the organization as if it were a fault.
const SCOPE_COPY=new Map<string,string>(Object.entries({
 organization_installation_scope_required:'This GitHub installation is not connected to the active organization. A Platform Admin can add it to the organization.',
 organization_project_scope_required:'Reviewed project reports are not enabled for this organization. Repositories you admit appear under Organization repositories.',
 organization_context_required:'Choose an organization before continuing.',
 role_forbidden:'Your role in this organization does not allow this action.',
 last_org_admin:'This is the last active Org Admin. Give another member the org_admin role first.',
 membership_exists:'That GitHub account already has a membership in this organization.',
 membership_not_found:'That membership no longer exists. Reload the page.',
 membership_pending:'This invitation is still pending. Assign a role to activate it.',
 membership_suspended:'This membership is suspended and cannot be changed here.',
 organization_exists:'An organization with that slug already exists.',
 installation_exists:'One of those installation IDs already belongs to another organization.',
}));

export function errorCode(reason:unknown){const code=(reason as {code?:unknown}|null)?.code;return typeof code==='string'?code:undefined;}

export function tenancyMessage(reason:unknown,fallback:string){
 const copy=SCOPE_COPY.get(errorCode(reason)||'');if(copy)return copy;
 return reason instanceof Error&&reason.message?reason.message:fallback;
}

export const isProjectScopeDenied=(reason:unknown)=>errorCode(reason)==='organization_project_scope_required';

export function organizationInitials(name?:string|null){
 const words=(name||'').trim().split(/[\s_-]+/).filter(Boolean);
 if(!words.length)return'?';
 return(words.length===1?words[0].slice(0,2):words[0][0]+words[1][0]).toUpperCase();
}

export const roleLabel=(role?:string|null)=>role?role.replaceAll('_',' '):'';

export type AdmittedRepository={id:string;repository:string;installation_id:number;admission_status:'active'|'revoked';updated_at:string};
export type ReportPresence={published:boolean}|undefined;

// One sentence per admitted repository that never contradicts the admission state shown beside it.
export function admissionSummary(status:AdmittedRepository['admission_status'],report:ReportPresence,reviewedAvailable:boolean){
 if(status==='revoked')return'Admission revoked. New analyses cannot start until it is admitted again.';
 if(report?.published)return'Repository admitted. A report is published.';
 if(reviewedAvailable)return'Repository admitted. No report published yet.';
 return'Repository admitted. Reports for organization repositories are not listed on this page yet.';
}
