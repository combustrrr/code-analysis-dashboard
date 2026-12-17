import {describe,expect,it} from 'vitest';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {landingShell} from './landing-shell';
import {EvidenceMarquee,EvidenceWeave} from './LandingPage';
import {AUTH_ENTRY_BOUNDARIES,AUTH_ENTRY_DENIAL,AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PATHS,AUTH_ENTRY_PRIMARY_ACTION,AUTH_ENTRY_SCOPE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_TITLE,AUTH_ENTRY_TRACK,AUTH_ENTRY_TRUST_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE} from './authEntryCopy';
import {EVIDENCE_WEAVE_IDENTITY,EVIDENCE_WEAVE_LABEL,EVIDENCE_WEAVE_SHAPES,EVIDENCE_WEAVE_VIEWBOX} from './evidenceWeave';

describe('landing shell',()=>{
 it('keeps project identity and evidence private before authorization',()=>{
  const html=landingShell();
  expect(html).toContain(AUTH_ENTRY_TITLE);
  expect(html).toContain('before the workbench reveals a private repository or report');
  expect(html).not.toContain('Agentic Kibana');
  expect(html).not.toContain('trusted repositories');
 });
 it('uses the shared authorization copy contract',()=>{
  const html=landingShell();
  for(const value of [AUTH_ENTRY_TITLE,AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PRIMARY_ACTION,AUTH_ENTRY_SCOPE,AUTH_ENTRY_DENIAL,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE,AUTH_ENTRY_TRUST_DESCRIPTION,...AUTH_ENTRY_BOUNDARIES.flat(),...AUTH_ENTRY_PATHS.flatMap(path=>Object.values(path)),...AUTH_ENTRY_TRACK])expect(html).toContain(value);
  expect(html.match(new RegExp(AUTH_ENTRY_PRIMARY_ACTION,'g'))).toHaveLength(4);
 });
 it('uses two identical groups for a seamless decorative marquee',()=>{
  const staticHtml=landingShell();
  const reactHtml=renderToStaticMarkup(createElement(EvidenceMarquee));
  expect(staticHtml.match(/class="auth-entry-track-group"/g)).toHaveLength(2);
  expect(reactHtml.match(/class="auth-entry-track-group"/g)).toHaveLength(2);
  for(const value of AUTH_ENTRY_TRACK){
   expect(staticHtml.match(new RegExp(`>${value}<`,'g'))).toHaveLength(2);
   expect(reactHtml.match(new RegExp(`>${value}<`,'g'))).toHaveLength(2);
  }
  const marquee=(html:string)=>html.match(/<div class="auth-entry-marquee-frame"[\s\S]*?<\/button><\/div>/)?.[0].replace(/><\/span>/g,'/>').replace(/\s+/g,' ');
  expect(marquee(reactHtml)).toBe(marquee(staticHtml));
  expect(staticHtml).toContain('data-marquee-toggle');
  expect(reactHtml).not.toContain('aria-pressed');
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
  expect(html.match(/class="auth-entry-weave"/g)).toHaveLength(1);
  expect(html).toContain('weave-path-primary');
  expect(html).toContain('weave-node-merge');
  expect(html).toContain('weave-node-endpoint');
  expect(html).toContain('class="weave-revision"');
  expect(html.indexOf('class="auth-entry-weave"')).toBeGreaterThan(html.indexOf('class="auth-entry-chain landing-proof"'));
  expect(html).toContain('data-sign-in-label');
  expect(html.match(/class="ui-icon"/g)).toHaveLength(2);
  expect(html).toContain('Two review paths.<br>One canonical record.');
  expect(html.match(/class="auth-entry-path-copy"/g)).toHaveLength(2);
  expect(html).toContain('data-reveal');
 });
 it('shares the provenance path contract across the static and React shells',()=>{
  const staticHtml=landingShell();
  const reactHtml=renderToStaticMarkup(EvidenceWeave());
  for(const value of [EVIDENCE_WEAVE_VIEWBOX,EVIDENCE_WEAVE_LABEL,EVIDENCE_WEAVE_IDENTITY,...EVIDENCE_WEAVE_SHAPES.flatMap(shape=>[shape.className,...('d' in shape?[shape.d]:[])])]){
   expect(staticHtml).toContain(value);
   expect(reactHtml).toContain(value);
  }
  const svgMarkup=(html:string)=>html.match(/auth-entry-weave"[^>]*><svg[^>]*>([\s\S]*?)<\/svg>/)?.[1].replace(/><\/(path|circle|rect)>/g,'/>').replace(/\s+/g,' ');
  expect(svgMarkup(reactHtml)).toBe(svgMarkup(staticHtml));
 });
});
