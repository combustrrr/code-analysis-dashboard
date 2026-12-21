const json=(value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store'}});
const USER_ID=/^[1-9][0-9]{0,19}$/;
const SLUG=/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const ROLES=new Set(['platform_admin','org_admin','developer','viewer']);
const ORG_STATUSES=new Set(['active','suspended']);
const MEMBERSHIP_STATUSES=new Set(['pending','active','suspended','revoked']);
const now=()=>new Date().toISOString();
const SEED_ORGANIZATION_ID='org-code-analysis-dashboard';
export const MAX_ORGANIZATION_ADMISSIONS=200;
const ADMISSION_OPERATIONS=new Set(['admit','revoke','delete','forget']);

const seedOrganization=(github_installation_ids=[])=>({id:'org-code-analysis-dashboard',slug:'code-analysis-dashboard',name:'Code Analysis Dashboard',status:'active',github_installation_ids,created_at:now(),updated_at:now(),created_by_user_id:0});
const validUserId=value=>USER_ID.test(String(value||''))&&Number.isSafeInteger(Number(value))?Number(value):undefined;

export function platformAdminIds(value=''){
  return new Set(String(value).split(',').map(item=>item.trim()).filter(item=>USER_ID.test(item)&&Number.isSafeInteger(Number(item))).map(Number));
}
export function isPlatformAdmin(env,userId){return platformAdminIds(env.PLATFORM_ADMIN_GITHUB_IDS).has(Number(userId));}

export class EnterpriseTenancyStore{
  constructor(state){this.state=state;}
  transact(fn){return this.state.storage.transaction(storage=>fn(storage));}
  async audit(storage,type,organization_id,actor_user_id,details={}){const sequence=Number(await storage.get('audit:sequence')||0)+1;const event={id:crypto.randomUUID(),type,organization_id,actor_user_id,created_at:now(),details};await storage.put(`audit:event:${String(sequence).padStart(16,'0')}`,event);await storage.put('audit:sequence',sequence);return event;}
  async orgRole(storage,orgId,userId,is_platform_admin=false){const membership=await storage.get(`membership:${orgId}:${userId}`),org=await storage.get(`org:id:${orgId}`);return org?.status==='active'&&membership?.status==='active'&&(!['platform_admin'].includes(membership.role)||is_platform_admin)?membership.role:null;}
  canManage(role){return role==='org_admin'||role==='platform_admin';}
  // Organizations created before the ownership index existed hold installation IDs only in their record; resolve ownership from either source and heal the index.
  async installationOwner(storage,installationId){const indexed=await storage.get(`installation:${installationId}`);if(indexed)return indexed;const organizations=await storage.list({prefix:'org:id:'});for(const [,candidate] of organizations)if(Array.isArray(candidate.github_installation_ids)&&candidate.github_installation_ids.includes(installationId)){await storage.put(`installation:${installationId}`,candidate.id);return candidate.id;}return null;}
  // An actionable Org Admin is an ACTIVE org_admin member who can currently use the organization. Outside the seed organization this needs no repository access;
  // in the seed organization the member must have been observed with repository read access on their last authenticated request.
  isActionableAdmin(row,orgId){return row?.status==='active'&&row.role==='org_admin'&&(orgId!==SEED_ORGANIZATION_ID||row.repository_access?.usable===true);}
  async protectLastAdmin(storage,orgId,target){if(!this.isActionableAdmin(target,orgId))return false;const rows=await storage.list({prefix:`membership:${orgId}:`});return [...rows.values()].filter(row=>this.isActionableAdmin(row,orgId)).length<2;}
  async ensureSeed(storage,{user_id,login,is_platform_admin,legacy_authorized,legacy_launch_authorized,legacy_admin_authorized,legacy_installation_ids=[]}){
    let org=await storage.get('org:id:org-code-analysis-dashboard');
    if(!org){const claimable=[];for(const installation_id of Array.isArray(legacy_installation_ids)?legacy_installation_ids:[])if(!claimable.includes(installation_id)&&!(await this.installationOwner(storage,installation_id)))claimable.push(installation_id);org=seedOrganization(claimable);await storage.put(`org:id:${org.id}`,org);await storage.put(`org:slug:${org.slug}`,org.id);for(const installation_id of org.github_installation_ids)await storage.put(`installation:${installation_id}`,org.id);}
    else if(Array.isArray(legacy_installation_ids)&&legacy_installation_ids.length){const ids=new Set(Array.isArray(org.github_installation_ids)?org.github_installation_ids:[]);for(const installation_id of legacy_installation_ids){const owner=await this.installationOwner(storage,installation_id);if(!owner||owner===org.id){ids.add(installation_id);await storage.put(`installation:${installation_id}`,org.id);}}if(ids.size!==(org.github_installation_ids||[]).length){org={...org,github_installation_ids:[...ids],updated_at:now()};await storage.put(`org:id:${org.id}`,org);}}
    const id=validUserId(user_id);
    if(!id||typeof login!=='string'||!login)return;
    const key=`membership:${org.id}:${id}`;let prior=await storage.get(key);
    // Platform authority is evaluated live from the server-side allowlist on every request and is never read from a stored role.
    // When the allowlist no longer contains this ID, the durable platform_admin row is demoted once (least privilege, auditable, idempotent).
    if(!is_platform_admin&&prior?.role==='platform_admin'){const timestamp=now();prior={...prior,role:'viewer',updated_at:timestamp,updated_by_user_id:0,platform_admin_demoted_at:timestamp};await storage.put(key,prior);await this.audit(storage,'platform_admin_membership_demoted',org.id,0,{github_user_id:id,github_login:prior.github_login,from:'platform_admin',to:'viewer',status:prior.status,reason:'allowlist_removed'});}
    // Record the last observed repository access of a seed member so last-Org-Admin protection counts only administrators who can act.
    if(prior&&!is_platform_admin&&prior.role!=='platform_admin'&&prior.repository_access?.usable!==Boolean(legacy_authorized)){prior={...prior,repository_access:{usable:Boolean(legacy_authorized),checked_at:now()}};await storage.put(key,prior);}
    if(!is_platform_admin&&!legacy_authorized)return;
    const role=is_platform_admin?'platform_admin':prior?.role||(legacy_admin_authorized?'org_admin':legacy_launch_authorized?'developer':'viewer');
    if(!prior){const timestamp=now(),membership={organization_id:org.id,github_user_id:id,github_login:login,role,status:'active',created_at:timestamp,updated_at:timestamp,updated_by_user_id:0,...(role==='platform_admin'?{}:{repository_access:{usable:true,checked_at:timestamp}})};await storage.put(key,membership);}
  }
  async context(storage,{user_id,login,is_platform_admin,legacy_authorized,legacy_launch_authorized,legacy_admin_authorized,legacy_installation_ids,active_organization_id,session_handle}){
    await this.ensureSeed(storage,{user_id,login,is_platform_admin,legacy_authorized,legacy_launch_authorized,legacy_admin_authorized,legacy_installation_ids});
    const id=validUserId(user_id),memberships=[];
    if(id){const organizations=await storage.list({prefix:'org:id:'});for(const [key,org] of organizations){const membership=await storage.get(`membership:${org.id}:${id}`),seedVisible=org.id!=='org-code-analysis-dashboard'||legacy_authorized||is_platform_admin;if(membership?.status==='active'&&org.status==='active'&&seedVisible&&!(membership.role==='platform_admin'&&!is_platform_admin))memberships.push({organization:org,membership});}}
    const activeKey=session_handle?`active:${session_handle}`:undefined;
    let activeId=active_organization_id||(activeKey&&await storage.get(activeKey));
    if(!activeId&&memberships.length===1){activeId=memberships[0].organization.id;if(activeKey)await storage.put(activeKey,activeId);}
    const active=activeId?memberships.find(row=>row.organization.id===activeId):undefined;
    return {is_platform_admin:Boolean(is_platform_admin),organizations:memberships.map(row=>({...row.organization,role:row.membership.role})),active_organization_id:active?.organization.id||null,active_organization:active?active.organization:null,role:active?.membership.role||null};
  }
  async fetch(request){
    if(request.method!=='POST')return json({error:'not_found'},404);
    let body;try{body=await request.json();}catch{return json({error:'invalid_request'},400);}
    const path=new URL(request.url).pathname;
    return this.transact(async storage=>{
      if(path==='/bootstrap'||path==='/context')return json(await this.context(storage,body));
      if(path==='/active-organization'){
        const id=validUserId(body.user_id),orgId=typeof body.organization_id==='string'?body.organization_id:'',sessionHandle=typeof body.session_handle==='string'?body.session_handle:'';
        if(!id||!orgId)return json({error:'invalid_request'},400);
        const org=await storage.get(`org:id:${orgId}`),membership=await storage.get(`membership:${orgId}:${id}`);
        const seedVisible=orgId!=='org-code-analysis-dashboard'||body.legacy_authorized||body.is_platform_admin;
        if(!org||org.status!=='active'||!membership||membership.status!=='active'||!seedVisible||(membership.role==='platform_admin'&&!body.is_platform_admin))return json({error:'organization_not_authorized'},403);
        if(!sessionHandle)return json({error:'invalid_request'},400);
        await storage.put(`active:${sessionHandle}`,org.id);
        return json({active_organization_id:org.id,active_organization:org,role:membership.role});
      }
      if(path==='/session/delete'){
        if(typeof body.session_handle==='string')await storage.delete(`active:${body.session_handle}`);
        return json({ok:true});
      }
      if(path==='/members'){
        const actor=validUserId(body.actor_user_id),orgId=typeof body.organization_id==='string'?body.organization_id:'';if(!actor||!/^org-[a-z0-9-]+$/.test(orgId))return json({error:'invalid_request'},400);const role=body.is_platform_admin?'platform_admin':await this.orgRole(storage,orgId,actor);if(!this.canManage(role))return json({error:'forbidden'},403);const rows=await storage.list({prefix:`membership:${orgId}:`});return json({members:[...rows.values()].sort((a,b)=>a.github_login.localeCompare(b.github_login))});
      }
      if(path==='/members/invite'||path==='/members/assign'||path==='/members/role'||path==='/members/revoke'){
        const actor=validUserId(body.actor_user_id),orgId=typeof body.organization_id==='string'?body.organization_id:'',target=validUserId(body.github_user_id),login=typeof body.github_login==='string'?body.github_login.trim():'';if(!actor||!target||!/^org-[a-z0-9-]+$/.test(orgId))return json({error:'invalid_request'},400);const actorRole=body.is_platform_admin?'platform_admin':await this.orgRole(storage,orgId,actor,false);if(!this.canManage(actorRole))return json({error:'forbidden'},403);const org=await storage.get(`org:id:${orgId}`);if(!org||org.status!=='active')return json({error:'organization_not_authorized'},403);const key=`membership:${orgId}:${target}`,prior=await storage.get(key);if(path==='/members/invite'){if(!/^[A-Za-z0-9-]{1,39}$/.test(login)||!['org_admin','developer','viewer'].includes(body.role))return json({error:'invalid_request'},400);if(prior?.status==='active'||prior?.status==='pending'||prior?.status==='suspended')return json({error:'membership_exists'},409);const membership={organization_id:orgId,github_user_id:target,github_login:login,role:body.role,status:'pending',created_at:prior?.created_at||now(),updated_at:now(),updated_by_user_id:actor};await storage.put(key,membership);await this.audit(storage,'membership_invited',orgId,actor,{github_user_id:target,github_login:login,role:body.role,previous_status:prior?.status||null});return json({membership},201);}if(!prior||prior.status==='revoked'||prior.role==='platform_admin')return json({error:'membership_not_found'},404);if(path==='/members/assign'){if(prior.status!=='pending'||!['org_admin','developer','viewer'].includes(body.role))return json({error:'membership_pending'},409);const membership={...prior,role:body.role,status:'active',updated_at:now(),updated_by_user_id:actor};await storage.put(key,membership);await this.audit(storage,'membership_assigned',orgId,actor,{github_user_id:target,role:body.role,status_from:'pending',status_to:'active'});return json({membership});}if(path==='/members/role'){if(prior.status==='pending')return json({error:'membership_pending'},409);if(prior.status==='suspended')return json({error:'membership_suspended'},409);if(!['org_admin','developer','viewer'].includes(body.role))return json({error:'invalid_request'},400);if(body.role!=='org_admin'&&await this.protectLastAdmin(storage,orgId,prior))return json({error:'last_org_admin'},409);const membership={...prior,role:body.role,status:prior.status,updated_at:now(),updated_by_user_id:actor};await storage.put(key,membership);await this.audit(storage,'membership_role_changed',orgId,actor,{github_user_id:target,from:prior.role,to:body.role,status_from:prior.status,status_to:membership.status});return json({membership});}if(await this.protectLastAdmin(storage,orgId,prior))return json({error:'last_org_admin'},409);const membership={...prior,status:'revoked',updated_at:now(),updated_by_user_id:actor};await storage.put(key,membership);await this.audit(storage,'membership_revoked',orgId,actor,{github_user_id:target,status_from:prior.status});return json({membership});
      }
      if(path==='/admin/organizations'){
        if(!body.is_platform_admin)return json({error:'platform_admin_required'},403);
        const rows=await storage.list({prefix:'org:id:'});
        return json({organizations:[...rows.values()].sort((a,b)=>a.slug.localeCompare(b.slug))});
      }
      if(path==='/admin/organizations/create'){
        if(!body.is_platform_admin)return json({error:'platform_admin_required'},403);
        await this.ensureSeed(storage,{legacy_installation_ids:Array.isArray(body.legacy_installation_ids)?body.legacy_installation_ids:[]});
        const slug=typeof body.slug==='string'?body.slug.trim().toLowerCase():'';
        const name=typeof body.name==='string'?body.name.trim():'';const adminId=validUserId(body.initial_org_admin_github_user_id);const login=typeof body.initial_org_admin_github_login==='string'?body.initial_org_admin_github_login.trim():'';const actorId=validUserId(body.actor_user_id);
        if(!SLUG.test(slug)||name.length<1||name.length>160||!adminId||!actorId||!/^[A-Za-z0-9-]{1,39}$/.test(login)||!Array.isArray(body.github_installation_ids)&&body.github_installation_ids!==undefined)return json({error:'invalid_request'},400);
        if(Array.isArray(body.github_installation_ids)&&body.github_installation_ids.some(value=>!Number.isSafeInteger(value)||value<=0)||Array.isArray(body.github_installation_ids)&&new Set(body.github_installation_ids).size!==body.github_installation_ids.length)return json({error:'invalid_request'},400);
        if(await storage.get(`org:slug:${slug}`))return json({error:'organization_exists'},409);
        const installation_ids=Array.isArray(body.github_installation_ids)?body.github_installation_ids:[];for(const installation_id of installation_ids)if(await this.installationOwner(storage,installation_id))return json({error:'installation_exists'},409);
        const timestamp=now(),org={id:`org-${crypto.randomUUID()}`,slug,name,status:'active',github_installation_ids:installation_ids,created_at:timestamp,updated_at:timestamp,created_by_user_id:actorId};
        const membership={organization_id:org.id,github_user_id:adminId,github_login:login,role:'org_admin',status:'active',created_at:timestamp,updated_at:timestamp,updated_by_user_id:actorId};
        await storage.put(`org:id:${org.id}`,org);await storage.put(`org:slug:${slug}`,org.id);await storage.put(`membership:${org.id}:${adminId}`,membership);for(const installation_id of installation_ids)await storage.put(`installation:${installation_id}`,org.id);
        const event={id:crypto.randomUUID(),type:'organization_created',organization_id:org.id,actor_user_id:actorId,created_at:timestamp,details:{slug,name}};
        const assignment={id:crypto.randomUUID(),type:'initial_org_admin_assigned',organization_id:org.id,actor_user_id:actorId,created_at:timestamp,details:{github_user_id:adminId,github_login:login}};
        const sequence=Number(await storage.get('audit:sequence')||0)+1;await storage.put('audit:sequence',sequence);await storage.put(`audit:event:${String(sequence).padStart(16,'0')}`,event);await storage.put(`audit:event:${String(sequence+1).padStart(16,'0')}`,assignment);await storage.put('audit:sequence',sequence+1);
        return json({organization:org,initial_org_admin:membership},201);
      }
      if(path==='/admin/organizations/status'){
        if(!body.is_platform_admin)return json({error:'platform_admin_required'},403);
        const orgId=typeof body.organization_id==='string'?body.organization_id:'';const actorId=validUserId(body.actor_user_id);if(!ORG_STATUSES.has(body.status)||!/^org-[a-z0-9-]+$/.test(orgId)||!actorId)return json({error:'invalid_request'},400);
        const org=await storage.get(`org:id:${orgId}`);if(!org)return json({error:'not_found'},404);if(org.status===body.status)return json({organization:org});
        const timestamp=now(),next={...org,status:body.status,updated_at:timestamp};await storage.put(`org:id:${org.id}`,next);const sequence=Number(await storage.get('audit:sequence')||0)+1;const event={id:crypto.randomUUID(),type:body.status==='suspended'?'organization_suspended':'organization_reactivated',organization_id:org.id,actor_user_id:actorId,created_at:timestamp,details:{from:org.status,to:body.status}};await storage.put(`audit:event:${String(sequence).padStart(16,'0')}`,event);await storage.put('audit:sequence',sequence);return json({organization:next});
      }
      if(path==='/admin/audit-events'){
        if(!body.is_platform_admin)return json({error:'platform_admin_required'},403);
        const rows=await storage.list({prefix:'audit:event:'});return json({events:[...rows.entries()].sort(([left],[right])=>left.localeCompare(right)).map(([,value])=>value)});
      }
      if(path==='/admission-index/list'||path==='/admission-index/record'){
        // Tenant-bound index of repositories an organization admitted. The Worker supplies the organization and actor; the stored admission remains the source of truth.
        const orgId=typeof body.organization_id==='string'?body.organization_id:'';if(!/^org-[a-z0-9-]+$/.test(orgId))return json({error:'invalid_request'},400);
        const org=await storage.get(`org:id:${orgId}`);if(!org||org.status!=='active')return json({error:'organization_not_found'},404);
        const allowed=new Set(Array.isArray(org.github_installation_ids)?org.github_installation_ids:[]);
        if(path==='/admission-index/list'){
          const rows=await storage.list({prefix:`admitted:${orgId}:`,limit:MAX_ORGANIZATION_ADMISSIONS});
          return json({entries:[...rows.values()].filter(row=>allowed.has(row.installation_id)).sort((a,b)=>String(a.created_at).localeCompare(String(b.created_at))||a.repository_id-b.repository_id)});
        }
        const actor=validUserId(body.actor_user_id),installation_id=body.installation_id,repository_id=body.repository_id;
        if(!actor||!ADMISSION_OPERATIONS.has(body.operation)||![installation_id,repository_id].every(value=>Number.isSafeInteger(value)&&value>0))return json({error:'invalid_request'},400);
        if(!allowed.has(installation_id))return json({error:'installation_not_bound'},403);
        const key=`admitted:${orgId}:${installation_id}:${repository_id}`,prior=await storage.get(key),timestamp=now();
        if(body.operation==='forget'){if(prior){await storage.delete(key);await this.audit(storage,'organization_admission_removed',orgId,actor,{installation_id,repository_id});}return json({ok:true});}
        if(body.operation==='admit'){
          if(!prior&&(await storage.list({prefix:`admitted:${orgId}:`,limit:MAX_ORGANIZATION_ADMISSIONS})).size>=MAX_ORGANIZATION_ADMISSIONS)return json({error:'admission_limit_reached'},409);
          await storage.put(key,{organization_id:orgId,installation_id,repository_id,created_at:prior?.created_at||timestamp,updated_at:timestamp,created_by_user_id:prior?.created_by_user_id||actor});
        }else if(prior)await storage.put(key,{...prior,updated_at:timestamp});
        await this.audit(storage,'organization_admission_requested',orgId,actor,{operation:body.operation,installation_id,repository_id});
        return json({ok:true});
      }
      return json({error:'not_found'},404);
    });
  }
}
