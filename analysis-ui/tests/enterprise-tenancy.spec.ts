import {test,expect} from '@playwright/test';

const handle='h'.repeat(43),headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, PATCH, OPTIONS'};
const registry={execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},projects:[]};
const organization=(id:string,name:string,role:'platform_admin'|'org_admin'|'developer'|'viewer')=>({id,slug:id,name,status:'active' as const,role});

function bootstrap(orgs= [organization('org-one','One Org','developer')],active: string|null=orgs.length===1?orgs[0].id:null,platform=false){return{schema_version:'auth-bootstrap-v1',session:{handle,login:platform?'owner':'developer',user_id:platform?1:73,role:'read',capabilities:{read:false,write:false,admin:false},verified_at:new Date().toISOString(),is_platform_admin:platform,organizations:orgs,active_organization_id:active,active_organization:active?orgs.find(org=>org.id===active):null,organization_role:active?orgs.find(org=>org.id===active)?.role:null},registry};}

test.beforeEach(async({page,context})=>{test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');await context.addInitScript(value=>sessionStorage.setItem('analysis-auth-session',value),handle);});

test('US-01 routes multiple organizations through a visible selector and keeps the active role',async({page,context})=>{
 let active:string|null=null;
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(url.pathname==='/api/bootstrap')return route.fulfill({headers,json:bootstrap([organization('org-one','One Org','developer'),organization('org-two','Two Org','viewer')],active)});if(url.pathname==='/api/session/active-organization'){active=route.request().postDataJSON().organization_id;return route.fulfill({headers,json:{active_organization_id:active}});}throw new Error(`Unexpected request ${url.pathname}`);});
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
