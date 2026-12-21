import {test,expect} from '@playwright/test';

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
 await page.goto('/#/projects');await expect(page.getByRole('heading',{name:'No organization membership yet'})).toBeVisible();await expect(page.getByText(/must invite your GitHub account/)).toBeVisible();await expect(page.getByRole('heading',{name:'Projects'})).toHaveCount(0);
});

test('US-02 exposes organization administration only to Platform Admin and preserves navigation',async({page,context})=>{
 let status:'active'|'suspended'='active',created=false;
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url()),method=route.request().method();if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([],null,true)});if(url.pathname==='/api/admin/organizations'&&method==='GET')return route.fulfill({headers,json:{organizations:created?[{id:'org-acme',slug:'acme',name:'Acme',status}]:[]}});if(url.pathname==='/api/admin/audit-events')return route.fulfill({headers,json:{events:[]}});if(url.pathname==='/api/admin/organizations'&&method==='POST'){created=true;return route.fulfill({status:201,headers,json:{organization:{id:'org-acme'}}});}if(url.pathname.endsWith('/status')&&method==='PATCH'){status=route.request().postDataJSON().status;return route.fulfill({headers,json:{organization:{id:'org-acme',status}}});}throw new Error(`Unexpected request ${method} ${url.pathname}`);});
 await page.on('dialog',dialog=>void dialog.accept());await page.goto('/#/admin/organizations');await expect(page.getByRole('heading',{name:'Organizations',level:1})).toBeVisible();await page.getByLabel('Organization name').fill('Acme');await page.getByLabel('Slug').fill('acme');await page.getByLabel('Initial Org Admin GitHub user ID').fill('73');await page.getByLabel('Initial Org Admin GitHub login').fill('developer');await page.getByRole('button',{name:'Create organization'}).click();await expect(page.getByText('Organization created and initial Org Admin assigned.')).toBeVisible();await expect(page.getByText('Acme',{exact:true})).toBeVisible();await page.getByRole('button',{name:'Suspend'}).click();await expect.poll(()=>status).toBe('suspended');await page.goBack();await page.goForward();await expect(page).toHaveURL(/#\/admin\/organizations$/);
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
