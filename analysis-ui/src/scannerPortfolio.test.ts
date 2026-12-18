import {describe,expect,it} from 'vitest';
import {classifyPortfolio,deriveRepoSetup,type RepoProfile,type ScannerPortfolio} from './scannerPortfolio';
import {safeHttpsUrl} from './safeUrls';

const profile:RepoProfile={languages:[{name:'typescript',byte_ratio_ppm:1000000}],package_managers:[{name:'npm',manifests:['package.json']}],frameworks:[{name:'Vite',evidence:['package.json']}],infrastructure:{dockerfiles:[],compose:[],kubernetes:[],terraform:[],cloudformation:[],helm:[]},capabilities:['repository','language:typescript','language:javascript-typescript','build:npm','surface:ui','configured:frontend-profile']};
const base={kind:'deterministic_scanner',usage_tier:'free_oss' as const,license_spdx:'MIT',upstream_url:'https://example.test',attribution_notice:'fixture'};
const portfolio:ScannerPortfolio={schema_version:'scanner-portfolio-v1',catalog_version:'test',proposal_count:4,platform_count:1,tools:[
 {...base,tool_id:'universal',tool:'Universal',engine_type:'deterministic',setup_mode:'zero_config_direct',target_domain:'security_sast',project_scope:'universal_any_repo',project_scope_targets:[],capabilities:['repository'],channel:'universal',state:'active'},
 {...base,tool_id:'configured',tool:'Configured',engine_type:'deterministic',setup_mode:'repo_config_required',target_domain:'accessibility',project_scope:'framework_or_iac_specific',project_scope_targets:['web user interfaces'],capabilities:['surface:ui','configured:frontend-profile'],channel:'configured',state:'active'},
 {...base,tool_id:'rust-only',tool:'Rust only',engine_type:'deterministic',setup_mode:'zero_config_direct',target_domain:'code_quality',project_scope:'language_specific',project_scope_targets:['Rust'],capabilities:['language:rust'],channel:'rust',state:'active'},
 {...base,tool_id:'future',tool:'Future',engine_type:'deterministic',setup_mode:'zero_config_direct',target_domain:'security_iac',project_scope:'universal_any_repo',project_scope_targets:[],capabilities:['repository'],state:'activation-planned'},
 {...base,tool_id:'governed',tool:'Governed',engine_type:'agentic_ai',setup_mode:'auth_or_byok_required',target_domain:'architecture_review',project_scope:'universal_any_repo',project_scope_targets:[],capabilities:['repository'],channel:'ext-governed',state:'active'},
]};

describe('scanner portfolio classifier',()=>{
 it('places every tool in exactly one deterministic bucket with exact profile reasons',()=>{
  const rows=classifyPortfolio(portfolio,profile,[{id:'universal',selectable:true,status:'COMPLETED'},{id:'configured',selectable:false}]);
  expect(rows).toHaveLength(5);
  expect(Object.fromEntries(rows.map(row=>[row.tool_id,row.bucket]))).toEqual({configured:'ready',future:'roadmap',governed:'ready','rust-only':'not_applicable',universal:'active'});
  expect(rows.find(row=>row.tool_id==='rust-only')?.reason).toContain('No Rust source');
  expect(new Set(rows.map(row=>row.tool_id)).size).toBe(rows.length);
  expect(rows.find(row=>row.tool_id==='universal')).toMatchObject({usage_tier:'free_oss',license_spdx:'MIT',upstream_url:'https://example.test/',attribution_notice:'fixture'});
 });

 it('keeps applicable zero-config scanners active while exposing incomplete execution evidence',()=>{
  const missing=classifyPortfolio(portfolio,profile,[]).find(row=>row.tool_id==='universal');
  const failed=classifyPortfolio(portfolio,profile,[{id:'universal',status:'FAILED',selectable:true}]).find(row=>row.tool_id==='universal');
  const complete=classifyPortfolio(portfolio,profile,[{id:'universal',status:'COMPLETED'}]).find(row=>row.tool_id==='universal');
  expect(missing).toMatchObject({bucket:'active'});
  expect(failed).toMatchObject({bucket:'active'});
  expect(failed?.reason).toContain('needs attention');
  expect(complete).toMatchObject({bucket:'active'});
 });

 it('describes zero-config setup and selection blockers without prescribing a blind retry',()=>{
  const setup=classifyPortfolio(portfolio,profile,[{id:'universal',status:'SETUP_REQUIRED',selectable:false}]).find(row=>row.tool_id==='universal');
  const skipped=classifyPortfolio(portfolio,profile,[{id:'universal',status:'NOT_SELECTED',selectable:false}]).find(row=>row.tool_id==='universal');
  expect(setup).toMatchObject({bucket:'active'});
  expect(setup?.reason).toContain('setup or permission evidence is blocking it');
  expect(skipped).toMatchObject({bucket:'active'});
  expect(skipped?.reason).toContain('not executed; review the selection and applicability evidence');
 });

 it('routes policy-disabled scanners to not applicable with the audited reason',()=>{
  const rows=classifyPortfolio(portfolio,profile,[{id:'universal',selectable:true}],{},[{
   scanner_id:'universal',channel:'universal',decision:'repo_disabled',
   reason:'Temporarily suppressed for migration',org_locked:false,
   expires_at:'2027-01-31',options:null,
  }]);
  expect(rows.find(row=>row.tool_id==='universal')).toMatchObject({
   bucket:'not_applicable',reason:'Temporarily suppressed for migration',
  });
 });

 it('requires per-tool proof in the execution reason when scanners share a completed channel',()=>{
  const shared:ScannerPortfolio['tools']=[
   {...base,tool_id:'plugin-a',tool:'Plugin A',engine_type:'deterministic',setup_mode:'zero_config_direct',target_domain:'security_sast',project_scope:'language_specific',project_scope_targets:['TypeScript'],capabilities:['language:typescript'],channel:'eslint',state:'active',execution_evidence_id:'plugin-a'},
   {...base,tool_id:'plugin-b',tool:'Plugin B',engine_type:'deterministic',setup_mode:'zero_config_direct',target_domain:'security_sast',project_scope:'language_specific',project_scope_targets:['TypeScript'],capabilities:['language:typescript'],channel:'eslint',state:'active',execution_evidence_id:'plugin-b'},
  ];
  const rows=classifyPortfolio({...portfolio,proposal_count:2,platform_count:0,tools:shared},profile,[{id:'eslint',status:'COMPLETED',executed_tool_ids:['plugin-a']}]);
  expect(rows.find(row=>row.tool_id==='plugin-a')?.bucket).toBe('active');
  expect(rows.find(row=>row.tool_id==='plugin-b')).toMatchObject({bucket:'active'});
  expect(rows.find(row=>row.tool_id==='plugin-b')?.reason).toContain('no exact per-tool execution proof');
 });

 it('activates configured and governed tools only after reviewed readiness evidence',()=>{
  const rows=classifyPortfolio(portfolio,profile,[{id:'configured',selectable:true,status:'COMPLETED'},{id:'ext-governed',status:'COMPLETED'}],{governed:{schema_version:'project-ai-governance-v1',project_id:'1',repo_id:1,scanner:{tool_id:'governed',channel:'ext-governed',name:'Governed'},vault:{status:'active',masked:'****1234',last4:'1234',fingerprint:'f',key_version:1,created_at:'now',rotated_at:null,revoked_at:null},budget:{enforcement_status:'ready',provider_mode:'byok',provider_status:'configured',model:'model',pricing_status:'ready',pricing_reason:null,pricing_revision:'1',pricing_valid_until:'later',caps:{}}}});
  expect(rows.find(row=>row.tool_id==='configured')?.bucket).toBe('active');
  expect(rows.find(row=>row.tool_id==='governed')?.bucket).toBe('active');
 });

 it('keeps configured controls ready until the current report has complete evidence',()=>{
  const governance={governed:{schema_version:'project-ai-governance-v1',project_id:'1',repo_id:1,scanner:{tool_id:'governed',channel:'ext-governed',name:'Governed'},vault:{status:'active',masked:'****1234',last4:'1234',fingerprint:'f',key_version:1,created_at:'now',rotated_at:null,revoked_at:null},budget:{enforcement_status:'ready',provider_mode:'byok',provider_status:'configured',model:'model',pricing_status:'ready',pricing_reason:null,pricing_revision:'1',pricing_valid_until:'later',caps:{}}}} as const;
  const rows=classifyPortfolio(portfolio,profile,[{id:'configured',selectable:true}],governance);
  expect(rows.find(row=>row.tool_id==='configured')).toMatchObject({bucket:'ready',configured:true});
  expect(rows.find(row=>row.tool_id==='governed')).toMatchObject({bucket:'ready'});
 });

 it('does not treat a generic repository capability as scoped IaC evidence',()=>{
  const scoped:ScannerPortfolio['tools'][number]={...base,tool_id:'iac-only',tool:'IaC only',engine_type:'deterministic',setup_mode:'zero_config_direct',target_domain:'security_iac',project_scope:'framework_or_iac_specific',project_scope_targets:['infrastructure-as-code files'],capabilities:['repository'],channel:'iac-only',state:'active'};
  const rows=classifyPortfolio({...portfolio,proposal_count:5,tools:[...portfolio.tools,scoped]},profile,[{id:'iac-only',selectable:true}]);
  expect(rows.find(row=>row.tool_id==='iac-only')).toMatchObject({bucket:'not_applicable',applicable:false});
 });

 it('derives a bounded loopback helper without mutating repository configuration',()=>{
  const tool=portfolio.tools.find(row=>row.tool_id==='configured')!;
  expect(deriveRepoSetup(profile,tool)).toMatchObject({target_url:'http://127.0.0.1:4173/',loopback_port:4173,start_command:'npm run preview -- --host 127.0.0.1 --port 4173'});
 });

 it('drops unsafe upstream navigation values from untrusted portfolio payloads',()=>{
  expect(safeHttpsUrl('https://example.test/tool')).toBe('https://example.test/tool');
  expect(safeHttpsUrl('javascript:alert(1)')).toBeUndefined();
  expect(safeHttpsUrl('https://user:secret@example.test/tool')).toBeUndefined();
  expect(safeHttpsUrl('https:///ambiguous-host')).toBeUndefined();
  expect(safeHttpsUrl('https://evil.com\\.good.com/tool')).toBeUndefined();
  expect(safeHttpsUrl('https://example.test:/tool')).toBeUndefined();
  const unsafe={...portfolio,tools:portfolio.tools.map((tool,index)=>index?tool:{...tool,upstream_url:'javascript:alert(1)'})};
  expect(classifyPortfolio(unsafe,profile).find(row=>row.tool_id==='universal')?.upstream_url).toBeUndefined();
 });
});
