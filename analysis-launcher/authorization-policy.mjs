export const ROLE_POLICY=Object.freeze({
  platform_admin:Object.freeze({manageMembers:true,manageOrganizations:true,onboard:true,launch:true,read:true}),
  org_admin:Object.freeze({manageMembers:true,manageOrganizations:false,onboard:true,launch:true,read:true}),
  developer:Object.freeze({manageMembers:false,manageOrganizations:false,onboard:false,launch:true,read:true}),
  viewer:Object.freeze({manageMembers:false,manageOrganizations:false,onboard:false,launch:false,read:true}),
});
export function rolePolicy(role){return ROLE_POLICY[role]||null;}
export function allowsRole(role,capability){return rolePolicy(role)?.[capability]===true;}
