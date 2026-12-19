const json=(value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store'}});
const USER_ID=/^[1-9][0-9]{0,19}$/;
const SLUG=/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const ROLES=new Set(['platform_admin','org_admin','developer','viewer']);
const ORG_STATUSES=new Set(['active','suspended']);
const MEMBERSHIP_STATUSES=new Set(['active','suspended','revoked']);
const now=()=>new Date().toISOString();

const seedOrganization=()=>({id:'org-code-analysis-dashboard',slug:'code-analysis-dashboard',name:'Code Analysis Dashboard',status:'active',github_installation_ids:[],created_at:now(),updated_at:now(),created_by_user_id:0});
const validUserId=value=>USER_ID.test(String(value||''))?Number(value):undefined;

export function platformAdminIds(value=''){
  return new Set(String(value).split(',').map(item=>item.trim()).filter(item=>USER_ID.test(item)&&Number.isSafeInteger(Number(item))).map(Number));
}
export function isPlatformAdmin(env,userId){return platformAdminIds(env.PLATFORM_ADMIN_GITHUB_IDS).has(Number(userId));}

export class EnterpriseTenancyStore{
  constructor(state){this.state=state;}
  transact(fn){return this.state.storage.transaction(storage=>fn(storage));}
  async ensureSeed(storage,{user_id,login,is_platform_admin,legacy_authorized}){
    let org=await storage.get('org:id:org-code-analysis-dashboard');
    if(!org){org=seedOrganization();await storage.put(`org:id:${org.id}`,org);await storage.put(`org:slug:${org.slug}`,org.id);}
    const id=validUserId(user_id);
    if(!id||typeof login!=='string'||!login)return;
    const key=`membership:${org.id}:${id}`,prior=await storage.get(key);
    if(!is_platform_admin&&!legacy_authorized)return;
    const role=is_platform_admin?'platform_admin':prior?.role||'developer';
    if(!prior){const timestamp=now(),membership={organization_id:org.id,github_user_id:id,github_login:login,role,status:'active',created_at:timestamp,updated_at:timestamp,updated_by_user_id:0};await storage.put(key,membership);}
    else if(prior.status==='active'&&prior.role!==(is_platform_admin?'platform_admin':prior.role==='platform_admin'?'developer':prior.role)){await storage.put(key,{...prior,github_login:login,role:is_platform_admin?'platform_admin':'developer',updated_at:now(),updated_by_user_id:0});}
  }
  async context(storage,{user_id,login,is_platform_admin,legacy_authorized,active_organization_id,session_handle}){
    await this.ensureSeed(storage,{user_id,login,is_platform_admin,legacy_authorized});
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
      if(path==='/admin/organizations'){
        if(!body.is_platform_admin)return json({error:'platform_admin_required'},403);
        const rows=await storage.list({prefix:'org:id:'});
        return json({organizations:[...rows.values()].sort((a,b)=>a.slug.localeCompare(b.slug))});
      }
      if(path==='/admin/organizations/create'){
        if(!body.is_platform_admin)return json({error:'platform_admin_required'},403);
        await this.ensureSeed(storage,{});
        const slug=typeof body.slug==='string'?body.slug.trim().toLowerCase():'';
        const name=typeof body.name==='string'?body.name.trim():'';const adminId=validUserId(body.initial_org_admin_github_user_id);const login=typeof body.initial_org_admin_github_login==='string'?body.initial_org_admin_github_login.trim():'';const actorId=validUserId(body.actor_user_id);
        if(!SLUG.test(slug)||name.length<1||name.length>160||!adminId||!actorId||!/^[A-Za-z0-9-]{1,39}$/.test(login)||!Array.isArray(body.github_installation_ids)&&body.github_installation_ids!==undefined)return json({error:'invalid_request'},400);
        if(Array.isArray(body.github_installation_ids)&&body.github_installation_ids.some(value=>!Number.isSafeInteger(value)||value<=0))return json({error:'invalid_request'},400);
        if(await storage.get(`org:slug:${slug}`))return json({error:'organization_exists'},409);
        const timestamp=now(),org={id:`org-${crypto.randomUUID()}`,slug,name,status:'active',github_installation_ids:Array.isArray(body.github_installation_ids)?body.github_installation_ids:[],created_at:timestamp,updated_at:timestamp,created_by_user_id:actorId};
        const membership={organization_id:org.id,github_user_id:adminId,github_login:login,role:'org_admin',status:'active',created_at:timestamp,updated_at:timestamp,updated_by_user_id:actorId};
        await storage.put(`org:id:${org.id}`,org);await storage.put(`org:slug:${slug}`,org.id);await storage.put(`membership:${org.id}:${adminId}`,membership);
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
      return json({error:'not_found'},404);
    });
  }
}
