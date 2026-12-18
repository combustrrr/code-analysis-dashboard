import {describe,expect,it} from 'vitest';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {landingShell} from './landing-shell';
import {EvidenceMarquee} from './LandingPage';
import {AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PATHS,AUTH_ENTRY_PRIMARY_ACTION,AUTH_ENTRY_SCOPE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_TITLE,AUTH_ENTRY_TRACK,AUTH_ENTRY_TRUST_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE} from './authEntryCopy';

describe('landing shell',()=>{
 it('keeps project identity and evidence private before authorization',()=>{
  const html=landingShell();
  expect(html).toContain(AUTH_ENTRY_TITLE);
  expect(html).toContain('Sign in with GitHub to review private repositories and reports');
  expect(html).not.toContain('Agentic Kibana');
  expect(html).not.toContain('trusted repositories');
 });
 it('uses the shared authorization copy contract',()=>{
  const html=landingShell();
  for(const value of [AUTH_ENTRY_TITLE,AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PRIMARY_ACTION,AUTH_ENTRY_SCOPE,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE,AUTH_ENTRY_TRUST_DESCRIPTION,...AUTH_ENTRY_PATHS.flatMap(path=>Object.values(path)),...AUTH_ENTRY_TRACK])expect(html).toContain(value);
  expect(html.match(new RegExp(`data-idle-label="${AUTH_ENTRY_PRIMARY_ACTION}"`,'g'))).toHaveLength(2);
  expect(html.match(new RegExp(`data-sign-in-label>${AUTH_ENTRY_PRIMARY_ACTION}<`,'g'))).toHaveLength(2);
 });
 it('uses two identical groups for a seamless decorative marquee',()=>{
  const staticHtml=landingShell();
  const reactHtml=renderToStaticMarkup(createElement(EvidenceMarquee));
  expect(staticHtml.match(/class="auth-entry-track-group"/g)).toHaveLength(2);
  expect(reactHtml.match(/class="auth-entry-track-group"/g)).toHaveLength(2);
  const marquee=(html:string)=>html.match(/<div class="auth-entry-marquee-frame"[\s\S]*?<\/button><\/div>/)?.[0].replace(/><\/span>/g,'/>').replace(/\s+/g,' ')||'';
  const staticMarquee=marquee(staticHtml),reactMarquee=marquee(reactHtml);
  for(const value of AUTH_ENTRY_TRACK){
   expect(staticMarquee.match(new RegExp(`>${value}<`,'g'))).toHaveLength(2);
   expect(reactMarquee.match(new RegExp(`>${value}<`,'g'))).toHaveLength(2);
  }
  expect(reactMarquee).toBe(staticMarquee);
  expect(staticHtml).toContain('data-marquee-toggle');
  expect(reactHtml).not.toContain('aria-pressed');
 });
 it('keeps the hero single-purpose without a preview, evidence chain, or authorization dossier',()=>{
  const html=landingShell();
  expect(html.match(/class="auth-entry-action landing-copy"/g)).toHaveLength(1);
  expect(html).not.toContain('auth-entry-preview');
  expect(html).not.toContain('Illustrative preview');
  expect(html).not.toContain('What to review first');
  expect(html).not.toContain('Evidence chain');
  expect(html).not.toContain('auth-entry-weave');
  expect(html).not.toContain('auth-entry-assurance');
  expect(html).not.toContain('What this step establishes');
 });
 it('uses two semantically distinct review paths below the uncluttered hero',()=>{
  const html=landingShell();
  expect(html).toContain('data-sign-in-label');
  expect(html.match(/class="ui-icon"/g)).toHaveLength(2);
  expect(html).toContain('Two types of analysis.<br>One report.');
  expect(html.match(/class="auth-entry-path-copy"/g)).toHaveLength(2);
  expect(html).toContain('data-reveal');
 });
 it('keeps design references in repository documentation rather than public product chrome',()=>{
  const html=landingShell();
  expect(html).not.toContain('woven.toyota');
  expect(html).not.toContain('Woven by Toyota');
  expect(html).not.toContain('fonts.google.com');
  expect(html).not.toContain('Google Fonts');
  expect(html).toContain('Scanner observations are not confirmed defects unless an authorized evidence-state transition says confirmed.');
 });
});
