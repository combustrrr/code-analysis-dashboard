export const ROLE_POLICY=Object.freeze({
  platform_admin:Object.freeze({manageMembers:true,manageOrganizations:true,onboard:true,launch:true,read:true}),
  org_admin:Object.freeze({manageMembers:true,manageOrganizations:false,onboard:true,launch:true,read:true}),
  developer:Object.freeze({manageMembers:false,manageOrganizations:false,onboard:false,launch:true,read:true}),
  viewer:Object.freeze({manageMembers:false,manageOrganizations:false,onboard:false,launch:false,read:true}),
});
export function rolePolicy(role){return ROLE_POLICY[role]||null;}
export function allowsRole(role,capability){return rolePolicy(role)?.[capability]===true;}
// An installation is usable only when the Worker resolved it into the ACTIVE organization's allowlist. Browser-supplied IDs are never trusted.
export function installationAllowed(session,installationId){
  const id=typeof installationId==='string'&&/^[1-9][0-9]{0,15}$/.test(installationId)?Number(installationId):installationId;
  return typeof id==='number'&&Number.isSafeInteger(id)&&id>0&&typeof session?.organization_id==='string'&&Array.isArray(session.github_installation_ids)&&session.github_installation_ids.includes(id);
}
// Every admission route that names a GitHub installation; each must pass installationAllowed before any installation-scoped operation.
export const ADMISSION_SCOPED_ROUTES=Object.freeze(new Set(['POST /api/admission/lifecycle','POST /api/admission/preview','POST /api/admission/launch','GET /api/admission/status','GET /api/admission/targets','GET /api/admission/activity']));
export const INSTALLATION_SCOPE_ERROR=Object.freeze({status:403,message:'This installation is not bound to the active organization.',code:'organization_installation_scope_required'});
