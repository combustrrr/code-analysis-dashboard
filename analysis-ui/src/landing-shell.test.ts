import {describe,expect,it} from 'vitest';
import {landingShell} from './landing-shell';
import {AUTH_ENTRY_BOUNDARIES,AUTH_ENTRY_DENIAL,AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PATHS,AUTH_ENTRY_SCOPE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_TITLE,AUTH_ENTRY_TRUST_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE} from './authEntryCopy';

describe('landing shell',()=>{
 it('keeps project identity and evidence private before authorization',()=>{
  const html=landingShell();
  expect(html).toContain('Security evidence, tied to the exact revision.');
  expect(html).toContain('before any private project identity or report data is shown');
  expect(html).not.toContain('Agentic Kibana');
  expect(html).not.toContain('trusted repositories');
 });
 it('uses the shared authorization copy contract',()=>{
  const html=landingShell();
  for(const value of [AUTH_ENTRY_TITLE,AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_SCOPE,AUTH_ENTRY_DENIAL,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE,AUTH_ENTRY_TRUST_DESCRIPTION,...AUTH_ENTRY_BOUNDARIES.flat(),...AUTH_ENTRY_PATHS.flatMap(path=>Object.values(path))])expect(html).toContain(value);
 });
 it('uses an unboxed evidence chain instead of the authorization dossier',()=>{
  const html=landingShell();
  expect(html).toContain('class="auth-entry-chain landing-proof"');
  expect(html).toContain('<ol>');
  expect(html).not.toContain('auth-entry-assurance');
  expect(html).not.toContain('What this step establishes');
 });
 it('uses one evidence weave and two semantically distinct review paths',()=>{
  const html=landingShell();
  expect(html).toContain('class="auth-entry-weave"');
  expect(html).toContain('Two review paths.<br>One canonical record.');
  expect(html.match(/class="auth-entry-path-copy"/g)).toHaveLength(2);
  expect(html).toContain('data-reveal');
 });
});
