import {describe,expect,test} from 'vitest';
import {isProjectRunOrigin,parseAppRoute,retainTargetForProject,routeHash} from './appRoutes';

describe('project evidence routes',()=>{
 test('round-trips developer issue filters without repository names',()=>{
  const hash=routeHash({kind:'project',projectId:'1278177697',target:'branch:Testing',view:'issues',issue:'finding-1',filters:{severity:['HIGH','MEDIUM'],category:'security',scanner:['Bandit','Semgrep'],files:['src/a.ts','src/b.ts'],directory:['src/api','src/web'],group:'rule'}});
  expect(hash).not.toContain('combustrrr');
  expect(parseAppRoute(hash)).toEqual({kind:'project',projectId:'1278177697',target:'branch:Testing',view:'issues',issue:'finding-1',filters:{query:undefined,severity:['HIGH','MEDIUM'],category:'security',scanner:['Bandit','Semgrep'],rule:undefined,files:['src/a.ts','src/b.ts'],directory:['src/api','src/web'],location:undefined,overlap:undefined,group:'rule'}});
 });
 test('preserves meaningful search whitespace while rejecting blank queries',()=>{
  expect(parseAppRoute('#/projects/1278177697/issues?q=sql+injection').kind).toBe('project');
  expect(parseAppRoute('#/projects/1278177697/issues?q=sql+injection')).toMatchObject({filters:{query:'sql injection'}});
  expect(parseAppRoute('#/projects/1278177697/issues?q=sql+')).toMatchObject({filters:{query:'sql '}});
  expect(parseAppRoute('#/projects/1278177697/issues?q=+++')).toMatchObject({filters:{query:undefined}});
 });
 test('keeps coverage as a distinct project section',()=>{
  expect(parseAppRoute('#/projects/1278177697/coverage?target=branch%3ATesting')).toEqual({kind:'project',projectId:'1278177697',view:'coverage',target:'branch:Testing',issue:undefined,filters:undefined});
  const filtered=routeHash({kind:'project',projectId:'1278177697',view:'coverage',target:'branch:Testing',filters:{domain:'AI Advisory',engine:'ai'}});
  expect(parseAppRoute(filtered)).toEqual({kind:'project',projectId:'1278177697',view:'coverage',target:'branch:Testing',issue:undefined,filters:{domain:'AI Advisory',engine:'ai'}});
 });
 test('round-trips every project screen through a distinct canonical URL',()=>{
  for(const view of ['overview','issues','coverage','report'] as const){
   const hash=routeHash({kind:'project',projectId:'1278177697',view});
   expect(hash).toBe(`#/projects/1278177697/${view}`);
   expect(parseAppRoute(hash)).toMatchObject({kind:'project',projectId:'1278177697',view});
  }
  expect(parseAppRoute('#/projects/1278177697')).toMatchObject({kind:'project',view:'issues'});
 });
 test('supports contextual progress and rejects poisoned opaque identifiers',()=>{
  expect(parseAppRoute('#/projects/1278177697/progress?request=req_abc-123')).toEqual({kind:'project-progress',projectId:'1278177697',requestId:'req_abc-123',target:undefined});
  expect(routeHash({kind:'project-progress',projectId:'1278177697',requestId:'req_abc-123'})).toBe('#/projects/1278177697/progress?request=req_abc-123');
  expect(parseAppRoute('#/projects/1278177697/issues?target=..%2Fsecret&issue=bad%5Cpath')).toMatchObject({kind:'project',target:undefined,issue:undefined});
 });
 test('normalizes legacy settings sections into canonical paths',()=>{
  expect(parseAppRoute('#/settings?section=connections&project=1278177697')).toEqual({kind:'settings',section:'integrations',projectId:'1278177697',target:undefined});
  expect(routeHash({kind:'settings',section:'provenance',projectId:'1278177697'})).toBe('#/settings/provenance?project=1278177697');
  expect(parseAppRoute('#/settings/integrations?project=not-trusted')).toEqual({kind:'settings',section:'integrations',projectId:undefined,target:undefined});
 });
 test('carries an explicit scan identity through run, progress, and settings routes',()=>{
  const target='a'.repeat(64);
  expect(parseAppRoute(routeHash({kind:'project-run',projectId:'1278177697',target}))).toEqual({kind:'project-run',projectId:'1278177697',target});
  expect(parseAppRoute(routeHash({kind:'project-progress',projectId:'1278177697',requestId:'request-1',target}))).toEqual({kind:'project-progress',projectId:'1278177697',requestId:'request-1',target});
  expect(parseAppRoute(routeHash({kind:'settings',section:'overview',projectId:'1278177697',target}))).toEqual({kind:'settings',section:'overview',projectId:'1278177697',target});
  expect(retainTargetForProject('1278177697',target,'1278177697')).toBe(target);
  expect(retainTargetForProject('1278177697',target,'42')).toBeUndefined();
 });
 test('recognizes every safe Run Analysis return origin for the same project',()=>{
  const project='1278177697';
  expect(isProjectRunOrigin('#/projects',project)).toBe(true);
  expect(isProjectRunOrigin(`#/projects/${project}/overview`,project)).toBe(true);
  expect(isProjectRunOrigin(`#/projects/${project}/progress?request=request-1`,project)).toBe(true);
  expect(isProjectRunOrigin(`#/settings/overview?project=${project}`,project)).toBe(true);
  expect(isProjectRunOrigin('#/settings/overview',project)).toBe(true);
  expect(isProjectRunOrigin('#/projects/42/issues',project)).toBe(false);
  expect(isProjectRunOrigin('#/settings/overview?project=42',project)).toBe(false);
  expect(isProjectRunOrigin('#',project)).toBe(false);
 });
 test('redirects duplicate settings project routes to the project register',()=>{
  expect(parseAppRoute('#/settings?section=projects&project=1267340546')).toEqual({kind:'projects'});
  expect(parseAppRoute('#/settings/projects?project=1267340546')).toEqual({kind:'projects'});
 });
});
