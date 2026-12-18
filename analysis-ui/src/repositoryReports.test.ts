import {afterEach,describe,expect,it,vi} from 'vitest';

afterEach(()=>{
 vi.unstubAllEnvs();
 vi.unstubAllGlobals();
 vi.resetModules();
});

describe('repository report loading',()=>{
 it('coalesces the batched index and manifest read for one project',async()=>{
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  vi.stubGlobal('location',new URL('https://dashboard.example/#/projects/1267340546?target=current%3A1267340546'));
  const scanKey='b'.repeat(64);
  const index={schema_version:'analysis-scan-index-v1' as const,preferred_scan_key:scanKey,available_scans:[{scan_key:scanKey}]},manifest={schema_version:'analysis-report-v1',scan_identity:{key:scanKey},targets:[],preferred_branch:'main'};
  const fetchMock=vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{void input;void init;return Response.json({schema_version:'report-bootstrap-v1',index,selected_scan_key:scanKey,manifest,initial_asset:null});});
  vi.stubGlobal('fetch',fetchMock);
  const reports=await import('./repositoryReports');
  reports.setReportSession('session-handle');

  const [first,second]=await Promise.all([
   reports.repositoryJson<{preferred_branch:string}>('data/index.json'),
   reports.repositoryJson<{preferred_branch:string}>('data/index.json'),
  ]);

  expect(fetchMock).toHaveBeenCalledTimes(1);
  expect(fetchMock.mock.calls[0][0]).toContain('/api/public/report-bootstrap?');
  expect(first.preferred_branch).toBe('main');
  expect(second.preferred_branch).toBe('main');
 });

 it.each(['run','progress'])('honors an explicit non-preferred scan on the %s route',async(screen)=>{
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  const preferred='a'.repeat(64),selected='b'.repeat(64),project='1267340546';
  vi.stubGlobal('location',new URL(`https://dashboard.example/#/projects/${project}/${screen}?target=${selected}`));
  const index={schema_version:'analysis-scan-index-v1' as const,preferred_scan_key:preferred,available_scans:[{scan_key:preferred},{scan_key:selected}]};
  const manifest={schema_version:'analysis-report-v1',scan_identity:{key:selected},targets:[]};
  const fetchMock=vi.fn(async(input:RequestInfo|URL)=>{const url=new URL(String(input));expect(url.searchParams.get('scan_key')).toBe(selected);return Response.json({schema_version:'report-bootstrap-v1',index,selected_scan_key:selected,manifest,initial_asset:null});});
  vi.stubGlobal('fetch',fetchMock);
  const reports=await import('./repositoryReports');
  const value=await reports.repositoryJson<{scan_identity:{key:string}}>('data/index.json');
  expect(value.scan_identity.key).toBe(selected);
  expect(fetchMock).toHaveBeenCalledTimes(1);
 });

 it('does not coalesce bootstraps for different routed scan identities',async()=>{
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  const firstKey='a'.repeat(64),secondKey='b'.repeat(64);
  const locationValue=new URL(`https://dashboard.example/#/projects/1267340546?target=${firstKey}`);
  vi.stubGlobal('location',locationValue);
  const pending=new Map<string,()=>void>();
  const bundle=(scanKey:string)=>({schema_version:'report-bootstrap-v1',index:{schema_version:'analysis-scan-index-v1',preferred_scan_key:secondKey,available_scans:[{scan_key:firstKey},{scan_key:secondKey}]},selected_scan_key:scanKey,manifest:{schema_version:'analysis-report-v1',scan_identity:{key:scanKey},targets:[{id:`target:${scanKey[0]}`,collected_run:1,assets:{}}]},initial_asset:null});
  const fetchMock=vi.fn(async(input:RequestInfo|URL)=>{
   const scanKey=new URL(String(input)).searchParams.get('scan_key')!;
   await new Promise<void>(resolve=>pending.set(scanKey,resolve));
   return Response.json(bundle(scanKey));
  });
  vi.stubGlobal('fetch',fetchMock);
  const reports=await import('./repositoryReports');
  const first=reports.repositoryJson<{scan_identity:{key:string}}>('data/index.json');
  locationValue.hash=`#/projects/1267340546?target=${secondKey}`;
  const second=reports.repositoryJson<{scan_identity:{key:string}}>('data/index.json');
  expect(fetchMock).toHaveBeenCalledTimes(2);
  pending.get(secondKey)!();expect((await second).scan_identity.key).toBe(secondKey);
  pending.get(firstKey)!();expect((await first).scan_identity.key).toBe(firstKey);
 });

 it('loads and identifies an explicitly selected branch or PR scan',async()=>{
  const scanKey='a'.repeat(64);
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  vi.stubGlobal('location',new URL(`https://dashboard.example/#/projects/1267340546?target=${scanKey}`));
  const indexValue={schema_version:'analysis-scan-index-v1',preferred_scan_key:'b'.repeat(64),available_scans:[{scan_key:scanKey}]},manifest={schema_version:'analysis-report-v1',scan_identity:{key:scanKey},targets:[{id:'current:1267340546',collected_run:7,documents:{'report.json':'asset'},assets:{}}],preferred_branch:'main'};
  const fetchMock=vi.fn(async(input:RequestInfo|URL)=>{void input;return Response.json({schema_version:'report-bootstrap-v1',index:indexValue,selected_scan_key:scanKey,manifest,initial_asset:null});});
  vi.stubGlobal('fetch',fetchMock);
  const reports=await import('./repositoryReports');
  const index=await reports.repositoryJson<{targets:{id:string;export_target_id:string;scan_key:string}[]}>('data/index.json');
  const requested=new URL(String(fetchMock.mock.calls[0][0]));
  expect(requested.searchParams.get('scan_key')).toBe(scanKey);
  expect(index.targets[0]).toMatchObject({id:scanKey,export_target_id:'current:1267340546',scan_key:scanKey});
 });

 it('rejects a report asset that completes after its consumer is aborted',async()=>{
  const scanKey='a'.repeat(64),targetId='current:1267340546',assetName='overview.json.gz';
  const compressed=new Blob([new TextEncoder().encode(JSON.stringify({'project-overview.json':{schema_version:'project-overview-v1'}}))]).stream().pipeThrough(new CompressionStream('gzip')),bytes=new Uint8Array(await new Response(compressed).arrayBuffer());
  const sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),value=>value.toString(16).padStart(2,'0')).join('');
  const index={schema_version:'analysis-scan-index-v1',preferred_scan_key:scanKey,available_scans:[{scan_key:scanKey}]},manifest={schema_version:'analysis-report-v1',scan_identity:{key:scanKey},targets:[{id:targetId,collected_run:7,documents:{'project-overview.json':assetName},assets:{[assetName]:{sha256,bytes:bytes.byteLength}}}]};
  let releaseAsset!:()=>void;
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  vi.stubGlobal('location',new URL('https://dashboard.example/#/projects/1267340546?view=overview'));
  vi.stubGlobal('fetch',vi.fn(async(input:RequestInfo|URL)=>{
   if(String(input).includes('/report-bootstrap?'))return Response.json({schema_version:'report-bootstrap-v1',index,selected_scan_key:scanKey,manifest,initial_asset:null});
   await new Promise<void>(resolve=>{releaseAsset=resolve;});
   return new Response(bytes);
  }));
  const reports=await import('./repositoryReports');
  const loadedIndex=await reports.repositoryJson<{targets:{report:string}[]}>('data/index.json');
  const controller=new AbortController(),request=reports.repositoryJson(`data/${loadedIndex.targets[0].report}/project-overview.json`,controller.signal);
  await vi.waitFor(()=>expect(releaseAsset).toBeTypeOf('function'));
  controller.abort();releaseAsset();
  await expect(request).rejects.toMatchObject({name:'AbortError'});
 });

 it('rejects a batched initial asset whose bytes do not match its manifest digest',async()=>{
  const scanKey='c'.repeat(64),targetId='current:1267340546',name=`analysis-${'d'.repeat(64)}.json.gz`;
  const compressed=new Blob([new TextEncoder().encode(JSON.stringify({'project-overview.json':{ok:true}}))]).stream().pipeThrough(new CompressionStream('gzip')),bytes=new Uint8Array(await new Response(compressed).arrayBuffer());
  const sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),value=>value.toString(16).padStart(2,'0')).join(''),tampered=bytes.slice();tampered[0]^=1;
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  vi.stubGlobal('location',new URL('https://dashboard.example/#/projects/1267340546?view=overview'));
  const index={schema_version:'analysis-scan-index-v1',preferred_scan_key:scanKey,available_scans:[{scan_key:scanKey}]};
  const manifest={schema_version:'analysis-report-v1',scan_identity:{key:scanKey},preferred_branch:'main',targets:[{id:targetId,collected_run:7,documents:{'project-overview.json':name},assets:{[name]:{sha256,bytes:bytes.byteLength}}}]};
  vi.stubGlobal('fetch',vi.fn(async()=>Response.json({schema_version:'report-bootstrap-v1',index,selected_scan_key:scanKey,manifest,initial_asset:{document:'project-overview.json',target_id:targetId,overlay:false,name,sha256,bytes:bytes.byteLength,body_base64:btoa(String.fromCharCode(...tampered))}})));
  const reports=await import('./repositoryReports');
  await expect(reports.repositoryJson('data/index.json')).rejects.toThrow(/integrity check/i);
 });

 it('rejects a selected scan whose batched manifest has another canonical identity',async()=>{
  const scanKey='e'.repeat(64);
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  vi.stubGlobal('location',new URL('https://dashboard.example/#/projects/1267340546'));
  vi.stubGlobal('fetch',vi.fn(async()=>Response.json({schema_version:'report-bootstrap-v1',index:{schema_version:'analysis-scan-index-v1',preferred_scan_key:scanKey,available_scans:[{scan_key:scanKey}]},selected_scan_key:scanKey,manifest:{schema_version:'analysis-report-v1',scan_identity:{key:'f'.repeat(64)},targets:[]},initial_asset:null})));
  const reports=await import('./repositoryReports');
  await expect(reports.repositoryJson('data/index.json')).rejects.toThrow(/manifest identity/i);
 });

 it('does not turn an unrelated report failure into a global sign-out',async()=>{
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  vi.stubGlobal('location',new URL('https://dashboard.example/#/projects/1267340546'));
  const browserEvents=new EventTarget();
  const denied=vi.fn();browserEvents.addEventListener('analysis-access-denied',denied);
  vi.stubGlobal('window',browserEvents);
  vi.stubGlobal('fetch',vi.fn(async()=>Response.json({code:'report_access_forbidden',error:'Report unavailable'},{status:403})));
  const reports=await import('./repositoryReports');reports.setReportSession('session-handle');
  await reports.reportFetch('https://launcher.example/api/public/manifest');
  expect(denied).not.toHaveBeenCalled();
 });

 it('emits sign-out only for an explicit session denial',async()=>{
  vi.stubEnv('VITE_LAUNCH_ENDPOINT','https://launcher.example');
  vi.stubGlobal('location',new URL('https://dashboard.example/#/projects/1267340546'));
  const browserEvents=new EventTarget();
  const denied=vi.fn();browserEvents.addEventListener('analysis-access-denied',denied);
  vi.stubGlobal('window',browserEvents);
  vi.stubGlobal('fetch',vi.fn(async()=>Response.json({code:'session_invalid'},{status:401})));
  const reports=await import('./repositoryReports');reports.setReportSession('session-handle');
  await reports.reportFetch('https://launcher.example/api/public/manifest');
  expect(denied).toHaveBeenCalledTimes(1);
 });
});
