import {test,expect} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const handle='h'.repeat(43),headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, PATCH, OPTIONS'};
const registry={execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},projects:[]};
const organization=(id:string,name:string,role:'platform_admin'|'org_admin'|'developer'|'viewer')=>({id,slug:id,name,status:'active' as const,role});

function bootstrap(orgs= [organization('org-one','One Org','developer')],active: string|null=orgs.length===1?orgs[0].id:null,platform=false){return{schema_version:'auth-bootstrap-v1',session:{handle,login:platform?'owner':'developer',user_id:platform?1:73,role:'read',capabilities:{read:false,write:false,admin:false},verified_at:new Date().toISOString(),is_platform_admin:platform,organizations:orgs,active_organization_id:active,active_organization:active?orgs.find(org=>org.id===active):null,organization_role:active?orgs.find(org=>org.id===active)?.role:null},registry};}

test.beforeEach(async({page,context})=>{test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');await context.addInitScript(value=>sessionStorage.setItem('analysis-auth-session',value),handle);});

test('US-01 routes multiple organizations through a visible selector and keeps the active role',async({page,context})=>{
 let active:string|null=null;
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([organization('org-one','One Org','developer'),organization('org-two','Two Org','viewer')],active)});if(url.pathname==='/api/organization-projects')return route.fulfill({headers,json:{schema_version:'organization-projects-v1',projects:[]}});if(url.pathname==='/api/session/active-organization'){active=route.request().postDataJSON().organization_id;return route.fulfill({headers,json:{active_organization_id:active}});}throw new Error(`Unexpected request ${url.pathname}`);});
 await page.goto('/#/projects');await expect(page.getByRole('heading',{name:'Choose an organization',level:1})).toBeVisible();await page.getByRole('button',{name:/Two Org/}).click();await expect.poll(()=>active).toBe('org-two');const activeOrg=page.getByRole('link',{name:/^Two Org/});await expect(activeOrg).toBeVisible();await expect(activeOrg.locator('small')).toHaveText('viewer');
 await page.setViewportSize({width:390,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('US-01 shows an actionable no-membership state instead of an empty Projects table',async({page,context})=>{
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([],null,false)});throw new Error(`Unexpected request ${url.pathname}`);});
 await page.goto('/#/projects');await expect(page.getByRole('heading',{name:'No organization membership yet'})).toBeVisible();await expect(page.getByText(/no active membership/)).toBeVisible();await expect(page.getByRole('heading',{name:'Projects'})).toHaveCount(0);
});

test('US-02 exposes organization administration only to Platform Admin and preserves navigation',async({page,context})=>{
 let status:'active'|'suspended'='active',created=false;
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url()),method=route.request().method();if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([],null,true)});if(url.pathname==='/api/admin/organizations'&&method==='GET')return route.fulfill({headers,json:{organizations:created?[{id:'org-acme',slug:'acme',name:'Acme',status}]:[]}});if(url.pathname==='/api/admin/audit-events')return route.fulfill({headers,json:{events:[]}});if(url.pathname==='/api/admin/organizations'&&method==='POST'){created=true;return route.fulfill({status:201,headers,json:{organization:{id:'org-acme'}}});}if(url.pathname.endsWith('/status')&&method==='PATCH'){status=route.request().postDataJSON().status;return route.fulfill({headers,json:{organization:{id:'org-acme',status}}});}throw new Error(`Unexpected request ${method} ${url.pathname}`);});
 await page.on('dialog',dialog=>void dialog.accept());await page.goto('/#/admin/organizations');await expect(page.getByRole('heading',{name:'Organizations',level:1})).toBeVisible();await page.getByLabel('Organization name').fill('Acme');await page.getByLabel('Slug').fill('acme');await page.getByLabel('Initial Org Admin GitHub user ID').fill('73');await page.getByLabel('Initial Org Admin GitHub login').fill('developer');await page.getByLabel('GitHub App installation IDs').fill('501, 502');const sent=page.waitForRequest(request=>request.method()==='POST'&&request.url().endsWith('/api/admin/organizations'));await page.getByRole('button',{name:'Create organization'}).click();expect((await sent).postDataJSON().github_installation_ids).toEqual([501,502]);await expect(page.getByText('Organization created and initial Org Admin assigned.')).toBeVisible();await expect(page.getByText('Acme',{exact:true})).toBeVisible();await page.getByRole('button',{name:'Suspend'}).click();await expect.poll(()=>status).toBe('suspended');await page.goBack();await page.goForward();await expect(page).toHaveURL(/#\/admin\/organizations$/);
});

test('US-03 org admins invite, assign, change, and revoke members and cannot demote the last Org Admin',async({page,context})=>{
 type Member={github_user_id:number;github_login:string;role:string;status:string;updated_at:string};
 let members:Member[]=[{github_user_id:73,github_login:'owner',role:'org_admin',status:'active',updated_at:'2026-12-19T00:00:00Z'}];
 const calls:string[]=[];
 const activeAdmins=()=>members.filter(member=>member.status==='active'&&member.role==='org_admin').length;
 const update=(id:number,change:Partial<Member>)=>{members=members.map(member=>member.github_user_id===id?{...member,...change}:member);return members.find(member=>member.github_user_id===id);};
 // The mock mirrors the server lifecycle: invite -> pending, assign activates pending only, role changes active only, and the last active Org Admin is protected.
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url()),method=route.request().method();if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([organization('org-one','One Org','org_admin')],'org-one')});
  const action=url.pathname.match(/\/api\/admin\/organizations\/org-one\/members(?:\/(invite|assign|role|revoke))?$/);if(!action)throw new Error(`Unexpected request ${method} ${url.pathname}`);
  if(!action[1]&&method==='GET')return route.fulfill({headers,json:{members}});
  const body=route.request().postDataJSON(),prior=members.find(member=>member.github_user_id===body.github_user_id);calls.push(action[1]);
  if(action[1]==='invite'){members.push({github_user_id:body.github_user_id,github_login:body.github_login,role:body.role,status:'pending',updated_at:'2026-12-19T00:00:00Z'});return route.fulfill({status:201,headers,json:{membership:members.at(-1)}});}
  if(!prior||prior.status==='revoked')return route.fulfill({status:404,headers,json:{error:'membership_not_found'}});
  if(action[1]==='assign'){if(prior.status!=='pending')return route.fulfill({status:409,headers,json:{error:'membership_pending'}});return route.fulfill({headers,json:{membership:update(prior.github_user_id,{role:body.role,status:'active'})}});}
  if(action[1]==='role'&&prior.status!=='active')return route.fulfill({status:409,headers,json:{error:'membership_pending'}});
  if(prior.status==='active'&&prior.role==='org_admin'&&(action[1]==='revoke'||body.role!=='org_admin')&&activeAdmins()<2)return route.fulfill({status:409,headers,json:{error:'last_org_admin'}});
  return route.fulfill({headers,json:{membership:update(prior.github_user_id,action[1]==='role'?{role:body.role}:{status:'revoked'})}});});
 for(const size of [{width:1280,height:720},{width:390,height:844}]){
  await page.setViewportSize(size);await page.goto('/#/organizations/org-one/members');await expect(page.getByRole('heading',{name:'Members & Roles'})).toBeVisible();
  const login=`new-user-${size.width}`,row=page.locator('article').filter({hasText:login}),owner=page.locator('article').filter({hasText:'owner'});
  await page.getByLabel('GitHub numeric user ID').fill(String(size.width));await page.getByLabel('GitHub login').fill(login);await page.getByRole('button',{name:'Invite member'}).click();
  await expect(row).toContainText('developer / pending');await expect(row.getByRole('button',{name:'Change role'})).toHaveCount(0);
  page.once('dialog',dialog=>void dialog.accept('viewer'));await row.getByRole('button',{name:'Assign role'}).click();await expect(row).toContainText('viewer / active');
  page.once('dialog',dialog=>void dialog.accept('developer'));await row.getByRole('button',{name:'Change role'}).click();await expect(row).toContainText('developer / active');
  page.once('dialog',dialog=>void dialog.accept('viewer'));await owner.getByRole('button',{name:'Change role'}).click();await expect(page.getByRole('alert')).toBeVisible();await expect(owner).toContainText('org_admin / active');
  page.once('dialog',dialog=>void dialog.accept());await row.getByRole('button',{name:'Revoke'}).click();await expect(row).toContainText('developer / revoked');await expect(row.getByRole('button')).toHaveCount(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width);
 }
 expect(calls).toEqual(['invite','assign','role','role','revoke','invite','assign','role','role','revoke']);
});

test('US-09 viewer sessions have no launch, onboarding, settings, or member controls and mutation calls fail closed',async({page,context})=>{
 let mutationStatus=0;
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(url.pathname==='/api/bootstrap'){const value=bootstrap([organization('org-one','One Org','viewer')],'org-one');(value.session.capabilities as Record<string,boolean>).onboard=true;return route.fulfill({headers,json:value});}if(url.pathname==='/api/organization-projects')return route.fulfill({headers,json:{schema_version:'organization-projects-v1',projects:[]}});if(url.pathname==='/api/project-launch'){mutationStatus=403;return route.fulfill({status:403,headers,json:{code:'role_forbidden'}});}throw new Error(`Unexpected request ${url.pathname}`);});
 for(const size of [{width:1280,height:720},{width:390,height:844}]){await page.setViewportSize(size);await page.goto('/#/projects');await expect(page.locator('.shell-organization')).toContainText('One Org');await expect(page.getByRole('link',{name:'Run analysis'})).toHaveCount(0);await expect(page.getByRole('link',{name:'Settings'})).toHaveCount(0);await expect(page.getByRole('link',{name:'Members and roles'})).toHaveCount(0);await expect(page.getByText('Organization onboarding')).toHaveCount(0);const response=await page.evaluate(async()=>fetch('https://launcher.example/api/project-launch',{method:'POST',headers:{Authorization:'Bearer h'}}).then(value=>value.status));expect(response).toBe(403);expect(mutationStatus).toBe(403);expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width);}
});

test('US-10 a re-added Platform Admin whose stored seed row is viewer keeps Settings and Members navigation',async({page,context})=>{
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([organization('org-one','One Org','viewer')],'org-one',true)});if(url.pathname==='/api/admin/organizations')return route.fulfill({headers,json:{organizations:[]}});if(url.pathname==='/api/admin/audit-events')return route.fulfill({headers,json:{events:[]}});throw new Error(`Unexpected request ${url.pathname}`);});
 for(const size of [{width:1280,height:720},{width:390,height:844}]){await page.setViewportSize(size);await page.goto('/#/admin/organizations');await expect(page.getByRole('heading',{name:'Organizations',level:1})).toBeVisible();await expect(page.getByRole('link',{name:'Settings'}).first()).toBeVisible();}
 await page.setViewportSize({width:1280,height:720});await expect(page.getByRole('link',{name:'Members and roles'})).toBeVisible();
});

test('US-05 lists only the active organization admitted repositories and never names an organization in the request',async({page,context})=>{
 const requests:string[]=[];let projects=[{id:'42',repository:'Acme/app',installation_id:501,admission_status:'active',updated_at:'2026-12-21T00:00:00Z'},{id:'43',repository:'Acme/old',installation_id:501,admission_status:'revoked',updated_at:'2026-12-21T00:00:00Z'}];
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([organization('org-one','One Org','viewer')])});if(url.pathname==='/api/organization-projects'){requests.push(url.search||'(none)');return route.fulfill({headers,json:{schema_version:'organization-projects-v1',organization_id:'org-one',truncated:true,projects}});}throw new Error(`Unexpected request ${url.pathname}`);});
 await page.goto('/#/projects');const section=page.getByRole('region',{name:'Organization repositories'});await expect(section).toBeVisible();
 await expect(section.getByText('Acme/app')).toBeVisible();await expect(section.getByText('Admitted',{exact:true})).toBeVisible();await expect(section.getByText('Admission revoked')).toBeVisible();await expect(section.getByText(/Only part of the list could be checked/)).toBeVisible();
 expect(requests).toEqual(['(none)']);await expect(page.getByRole('button',{name:/Add repository|Admit/i})).toHaveCount(0);
 await page.setViewportSize({width:390,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('US-05 explains an organization with no admitted repositories and reports an unavailable listing',async({page,context})=>{
 let unavailable=false;
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([organization('org-one','One Org','developer')])});if(url.pathname==='/api/organization-projects')return unavailable?route.fulfill({status:503,headers,json:{error:'Organization projects are unavailable.',code:'organization_projects_unavailable'}}):route.fulfill({headers,json:{schema_version:'organization-projects-v1',organization_id:'org-one',projects:[]}});throw new Error(`Unexpected request ${url.pathname}`);});
 await page.goto('/#/projects');await expect(page.getByText(/No repositories are admitted for this organization yet/)).toBeVisible();
 unavailable=true;await page.reload();await expect(page.getByRole('region',{name:'Organization repositories'}).getByRole('alert')).toBeVisible();
});

const admittedRow=(id:string,repository:string,status:'active'|'revoked'='active')=>({id,repository,installation_id:9,admission_status:status,updated_at:'2026-12-21T00:00:00Z'});
const publishedRegistry={execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:'42',source_repository:'Acme/app',source_repository_id:42,relationship:'observer',preferred_branch:'main',native_feedback_enabled:false,current_report:{status:'complete',analyzed_sha:'a'.repeat(40)}}]};
type Mock={role?:'org_admin'|'developer'|'viewer';orgName?:string;bootstrapRegistry?:unknown;projectsDenied?:boolean;projectsFailure?:{status:number;body:Record<string,unknown>};admitted?:boolean;rows?:ReturnType<typeof admittedRow>[]};
async function mockOrganization(context:import('@playwright/test').BrowserContext,{role='org_admin',orgName='Code Analysis Dashboard Engineering',bootstrapRegistry=registry,projectsDenied=false,projectsFailure,admitted=false,rows=[]}:Mock={}){
 const value=bootstrap([organization('org-one',orgName,role)]);(value as {registry:unknown}).registry=bootstrapRegistry;
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:value});
  if(url.pathname==='/api/organization-projects')return route.fulfill({headers,json:{schema_version:'organization-projects-v1',organization_id:'org-one',truncated:false,projects:rows}});
  if(url.pathname==='/api/projects'&&projectsFailure)return route.fulfill({status:projectsFailure.status,headers,json:projectsFailure.body});
  if(url.pathname==='/api/projects')return projectsDenied?route.fulfill({status:403,headers,json:{error:'This project is not bound to the active organization.',code:'organization_project_scope_required'}}):route.fulfill({headers,json:bootstrapRegistry});
  if(url.pathname==='/api/onboarding/repositories')return route.fulfill({headers,json:{schema_version:'onboarding-repository-catalog-v1',installation_inventory_truncated:false,installations:[{id:9,account:{id:73,login:'example',type:'Organization'},can_manage_policy:true,repository_inventory_truncated:false,repositories:[{id:77,full_name:'example/secure-service',private:false,archived:false,disabled:false,default_branch:'main',permissions:{pull:true,push:true,admin:true}}]}]}});
  if(url.pathname==='/api/onboarding/policy')return route.fulfill({headers,json:{policy:{schema_version:'organization-onboarding-policy-v1',installation_id:9,revision:1,default_enabled_channels:['ext-a','ext-b'],mandatory_scanner_channels:['ext-a'],private_repo_usage_tiers:['free_oss'],ai_default_enabled:false,updated_at:null},available_default_channels:['ext-a','ext-b']}});
  if(url.pathname==='/api/admission/status')return route.fulfill({headers,json:{schema_version:'repository-admission-status-v1',repository:{id:77,full_name:'example/secure-service'},admission:admitted?{schema_version:'repository-admission-v1',status:'active',scope_key:'k',tenant_id:'t',installation_id:9,repository_id:77,repository:'example/secure-service',generation:3,digest:'d'.repeat(64)}:null,tombstone:null}});
  if(url.pathname==='/api/admission/targets')return route.fulfill({headers,json:{default_branch:'main',branches:[{name:'main',sha:'a'.repeat(40)}],pull_requests:[]}});
  throw new Error(`Unexpected request ${url.pathname}`);});
}

test('US-10 an admitted repository without a published report reads as one coherent state',async({page,context})=>{
 await mockOrganization(context,{rows:[admittedRow('77','example/secure-service')]});
 await page.goto('/#/projects');
 const section=page.getByRole('region',{name:'Organization repositories'});
 await expect(section.getByText('Admitted',{exact:true})).toBeVisible();
 await expect(section.getByText('Repository admitted. No report published yet.')).toBeVisible();
 await expect(page.getByRole('heading',{name:'No reviewed project reports yet'})).toBeVisible();
 await expect(page.getByText('Admitted repositories are listed above.')).toBeVisible();
 for(const contradictory of ['No repositories are connected','Configured projects','not bound'])await expect(page.getByText(contradictory)).toHaveCount(0);
 await expect(page.locator('.portfolio-context')).toContainText('Code Analysis Dashboard Engineering');
 await expect(page.locator('.portfolio-context .role-pill')).toHaveText('org admin');
 const accessibility=await new AxeBuilder({page}).include('.portfolio').withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 expect(accessibility.violations).toEqual([]);
 await page.evaluate(()=>{document.documentElement.dataset.theme='light';});
 const light=await new AxeBuilder({page}).include('.portfolio').include('.shell-header').withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 expect(light.violations).toEqual([]);
});

test('US-10 an organization with nothing admitted says so instead of claiming nothing is connected',async({page,context})=>{
 await mockOrganization(context,{rows:[]});
 await page.goto('/#/projects');
 await expect(page.getByRole('heading',{name:'No repositories are admitted yet'})).toBeVisible();
 await expect(page.getByText(/No repositories are admitted for this organization yet/)).toBeVisible();
 await expect(page.getByText('No repositories are connected')).toHaveCount(0);
});

test('US-10 a published reviewed report is reachable from its admitted repository and a revoked admission is explicit',async({page,context})=>{
 await mockOrganization(context,{bootstrapRegistry:publishedRegistry,rows:[admittedRow('42','acme/app'),admittedRow('43','acme/old','revoked')]});
 await page.goto('/#/projects');
 const section=page.getByRole('region',{name:'Organization repositories'});
 await expect(section.getByText('Repository admitted. A report is published.')).toBeVisible();
 await expect(section.getByRole('link',{name:'Open report'})).toHaveAttribute('href',/42/);
 await expect(section.getByText('Admission revoked. New analyses cannot start until it is admitted again.')).toBeVisible();
 await expect(section.getByRole('link',{name:'Open report'})).toHaveCount(1);
});

test('US-11 an organization without reviewed projects gets an explanation, not a project-scope error',async({page,context})=>{
 await mockOrganization(context,{projectsDenied:true,rows:[admittedRow('77','example/secure-service')]});
 await page.goto('/#/projects');
 await page.getByRole('button',{name:'Refresh'}).click();
 await expect(page.getByText('Repositories this organization admitted for analysis.')).toBeVisible();
 await expect(page.getByText('Repository admitted. Reports for organization repositories are not listed on this page yet.')).toBeVisible();
 for(const hidden of ['not bound','Reviewed projects','Showing the last verified project list'])await expect(page.getByText(hidden)).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Refresh'})).toHaveCount(0);
 await expect(page.getByText('Last checked')).toHaveCount(0);
 await expect(page.locator('.project-alert')).toHaveCount(0);
});

test('US-12 the organization and role stay readable in the full sidebar and the narrow rail',async({page,context})=>{
 await mockOrganization(context,{orgName:'Code Analysis Dashboard Engineering',rows:[admittedRow('77','example/secure-service')]});
 await page.setViewportSize({width:1280,height:800});await page.goto('/#/projects');
 const org=page.getByRole('link',{name:/^Code Analysis Dashboard Engineering, org admin\. Switch organization/});
 await expect(org).toBeVisible();await expect(org).toHaveAttribute('title',/Code Analysis Dashboard Engineering · org admin/);
 await expect(org.locator('small')).toHaveText('org admin');
 const box=await org.boundingBox();expect(box!.width).toBeLessThanOrEqual(230);
 const lines=await org.locator('strong').evaluate(element=>Math.round(element.getBoundingClientRect().height/parseFloat(getComputedStyle(element).lineHeight)));expect(lines).toBeLessThanOrEqual(2);
 await expect(page.getByRole('link',{name:'Projects'})).toHaveAttribute('aria-current','page');
 await page.setViewportSize({width:960,height:800});
 await expect(page.locator('.shell-links a.active span')).toBeVisible();await expect(page.locator('.shell-links a.active span')).toHaveText('Projects');
 await expect(page.getByRole('link',{name:'Members and roles'}).locator('span')).toBeVisible();
 await expect(org.locator('.shell-organization-mark')).toHaveAttribute('data-initials','CA');await expect(org.locator('.shell-organization-text')).toBeHidden();
 await expect(org).toHaveAttribute('title',/Code Analysis Dashboard Engineering · org admin/);
 for(const width of [960,390]){await page.setViewportSize({width,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);}
});

test('US-13 onboarding is staged, gated by the selection, and keeps one persistent summary',async({page,context})=>{
 await mockOrganization(context);
 await page.goto('/#/projects');
 await page.getByRole('button',{name:'Onboard repository'}).click();
 const dialog=page.getByRole('dialog',{name:'Onboard a GitHub repository'});await expect(dialog).toBeVisible();
 const summary=dialog.getByLabel('Onboarding summary');
 await expect(summary).toContainText('Not selected');await expect(summary).toContainText('Not admitted');
 await expect(dialog.getByRole('button',{name:'Repository',exact:true})).toHaveAttribute('aria-current','step');
 for(const locked of ['Setup pull request','Admission','Analysis'])await expect(dialog.getByRole('button',{name:locked,exact:true})).toBeDisabled();
 await expect(dialog.getByRole('button',{name:'Continue to setup'})).toBeDisabled();
 await expect(dialog.getByText(/2 baseline channels \/ 1 mandatory/)).toBeVisible();
 await expect(dialog.getByText('Mandatory organization guardrails')).toBeHidden();
 await dialog.getByText('Organization defaults',{exact:true}).click();
 await expect(dialog.getByText('Mandatory organization guardrails')).toBeVisible();
 await expect(dialog.getByRole('button',{name:'Save organization defaults'})).toBeVisible();
 await dialog.getByRole('combobox',{name:'Repository'}).fill('example/secure-service');
 await expect(summary).toContainText('example/secure-service');
 await expect(dialog.getByRole('button',{name:'Analysis',exact:true})).toBeDisabled();
 await dialog.getByRole('button',{name:'Continue to setup'}).click();
 await expect(dialog.getByRole('button',{name:'Setup pull request',exact:true})).toHaveAttribute('aria-current','step');
 await expect(dialog.getByText('No direct pushes')).toBeVisible();
 await expect(dialog.getByText('Organization defaults',{exact:true})).toHaveCount(0);
 await expect(summary).toContainText('example/secure-service');
 await dialog.getByRole('button',{name:'Continue to admission'}).click();
 await expect(dialog.getByRole('button',{name:'Admit merged setup for analysis'})).toBeVisible();
 for(const lifecycleControl of ['Revoke admission','Delete repository data'])await expect(dialog.getByRole('button',{name:lifecycleControl})).toHaveCount(0);
 await expect(dialog.getByText(/I understand deletion purges/)).toHaveCount(0);
 await expect(dialog.getByRole('button',{name:'Continue to analysis'})).toBeDisabled();
 await expect(dialog.getByRole('button',{name:'Analysis',exact:true})).toBeDisabled();
 await dialog.getByRole('button',{name:'Back'}).click();
 await expect(dialog.getByRole('button',{name:'Setup pull request',exact:true})).toHaveAttribute('aria-current','step');
 const accessibility=await new AxeBuilder({page}).include('.onboarding-modal').withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 expect(accessibility.violations).toEqual([]);
 await page.setViewportSize({width:390,height:844});
 const modal=await page.locator('.onboarding-modal .ant-modal').boundingBox();expect(modal!.x+modal!.width).toBeLessThanOrEqual(390);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('US-13 onboarding error codes become plain language',async({page,context})=>{
 await mockOrganization(context);
 await context.route('https://launcher.example/api/onboarding/repositories',route=>route.fulfill({status:403,headers,json:{error:'This installation is not bound to the active organization.',code:'organization_installation_scope_required'}}));
 await page.goto('/#/projects');
 await page.getByRole('button',{name:'Onboard repository'}).click();
 const alert=page.getByRole('dialog',{name:'Onboard a GitHub repository'}).getByText(/not connected to the active organization/);
 await expect(alert).toBeVisible();
 await expect(page.getByText('This installation is not bound to the active organization.')).toHaveCount(0);
});

test('US-13 an admitted repository exposes lifecycle controls only in the admission step and unlocks analysis',async({page,context})=>{
 await mockOrganization(context,{admitted:true});
 await page.goto('/#/projects');
 await page.getByRole('button',{name:'Onboard repository'}).click();
 const dialog=page.getByRole('dialog',{name:'Onboard a GitHub repository'});
 await expect(dialog.getByLabel('Installed organization or account')).toContainText('example / 1 repositories');
 await dialog.getByRole('combobox',{name:'Repository'}).fill('example/secure-service');
 await expect(dialog.getByLabel('Onboarding summary')).toContainText('Active · generation 3');
 await expect(dialog.getByRole('button',{name:'Analysis',exact:true})).toBeEnabled();
 for(const control of ['Revoke admission','Delete repository data'])await expect(dialog.getByRole('button',{name:control})).toHaveCount(0);
 await dialog.getByRole('button',{name:'Continue to setup'}).click();await dialog.getByRole('button',{name:'Continue to admission'}).click();
 await expect(dialog.getByRole('button',{name:'Revoke admission'})).toBeVisible();
 await expect(dialog.getByRole('button',{name:'Delete repository data'})).toBeDisabled();
 await dialog.getByRole('checkbox',{name:/I understand deletion purges/}).check();
 await expect(dialog.getByRole('button',{name:'Delete repository data'})).toBeEnabled();
 await expect(dialog.getByRole('button',{name:'Admit merged setup for analysis'})).toHaveCount(0);
 await dialog.getByRole('button',{name:'Continue to analysis'}).click();
 await expect(dialog.getByRole('button',{name:'Resolve exact target'})).toBeVisible();
 await expect(dialog.getByRole('button',{name:'Revoke admission'})).toHaveCount(0);
});

test('US-11 only the project-scope denial is softened; real registry failures still show an alert',async({page,context})=>{
 await mockOrganization(context,{bootstrapRegistry:publishedRegistry,projectsFailure:{status:500,body:{error:'Registry service unavailable.',code:'registry_unavailable'}},rows:[admittedRow('42','Acme/app')]});
 await page.goto('/#/projects');
 await page.getByRole('button',{name:'Refresh'}).click();
 await expect(page.locator('.project-alert')).toContainText('Registry service unavailable.');
 await expect(page.getByText('Repositories this organization admitted for analysis.')).toHaveCount(0);
 await expect(page.getByText('Repository admitted. A report is published.')).toBeVisible();
});

test('US-13 viewers and developers still get no onboarding entry point from the new listing',async({page,context})=>{
 for(const role of ['viewer','developer'] as const){
  await mockOrganization(context,{role,rows:[admittedRow('77','example/secure-service')]});
  await page.goto('/#/projects');
  await expect(page.getByRole('region',{name:'Organization repositories'}).getByText('Admitted',{exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Onboard repository'})).toHaveCount(0);
  await expect(page.getByText('Organization onboarding')).toHaveCount(0);
  await context.unroute('https://launcher.example/**');
 }
});

test('US-14 administration pages opened directly keep the sidebar, styled forms and a full-page dialog overlay',async({page,context})=>{
 await mockOrganization(context);
 await context.route('https://launcher.example/api/admin/organizations/org-one/members',route=>route.fulfill({headers,json:{members:[]}}));
 await page.setViewportSize({width:1280,height:800});
 await page.goto('/#/organizations/org-one/members');
 await expect(page.getByRole('heading',{name:'Members & Roles'})).toBeVisible();
 await expect(page.locator('.shell-header')).toHaveCSS('position','fixed');
 await expect(page.locator('.shell-mobile-nav')).toBeHidden();
 expect((await page.getByRole('button',{name:'Invite member'}).boundingBox())!.height).toBeGreaterThanOrEqual(44);
 await page.goto('/#/projects');await page.reload();
 await page.getByRole('button',{name:'Onboard repository'}).click();
 await expect(page.getByRole('dialog',{name:'Onboard a GitHub repository'})).toBeVisible();
 const overlay=await page.locator('.ant-modal-mask').boundingBox();expect(overlay!.width).toBe(1280);
 const modal=await page.locator('.ant-modal').boundingBox();expect(Math.abs(modal!.x*2+modal!.width-1280)).toBeLessThanOrEqual(2);
});

test('US-06 developers analyze an admitted repository from Projects and viewers get no action',async({page,context})=>{
 await mockOrganization(context,{role:'developer',admitted:true,rows:[admittedRow('77','example/secure-service'),admittedRow('78','example/revoked-service','revoked')]});
 await page.goto('/#/projects');
 await expect(page.getByRole('button',{name:'Analyze example/revoked-service'})).toHaveCount(0);
 await page.getByRole('button',{name:'Analyze example/secure-service'}).click();
 const dialog=page.getByRole('dialog',{name:'Analyze example/secure-service'});
 await expect(dialog.getByRole('button',{name:'Resolve exact target'})).toBeVisible();
 await expect(dialog.getByRole('button',{name:/Admission|Setup pull request|Revoke/})).toHaveCount(0);
 await context.unroute('https://launcher.example/**');
 await mockOrganization(context,{role:'viewer',rows:[admittedRow('77','example/secure-service')]});
 await page.reload();
 await expect(page.getByRole('region',{name:'Organization repositories'}).getByText('Admitted',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:/^Analyze /})).toHaveCount(0);
});

test('US-03 a refused membership change says why',async({page,context})=>{
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url()),method=route.request().method();if(method==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([organization('org-one','One Org','org_admin')])});
  if(method==='GET')return route.fulfill({headers,json:{members:[{github_user_id:73,github_login:'developer',role:'org_admin',status:'active',updated_at:'2026-12-21T00:00:00Z'}]}});
  return route.fulfill({status:409,headers,json:{error:'Administration request failed.',code:'last_org_admin'}});});
 page.on('dialog',dialog=>void dialog.accept('viewer'));
 await page.goto('/#/organizations/current/members');
 await page.getByRole('button',{name:'Change role'}).click();
 await expect(page.getByRole('alert')).toContainText('last active Org Admin');
});
