import trustLabLogo from './assets/trustlab-logo-landing.webp';
import mphasisLogo from './assets/mphasis-logo-landing.webp';
import {AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PATHS,AUTH_ENTRY_PRIMARY_ACTION,AUTH_ENTRY_SCOPE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_TITLE,AUTH_ENTRY_TRACK,AUTH_ENTRY_TRUST_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE} from './authEntryCopy';
import {GITHUB_ICON_PATH} from './iconPaths';

function githubIcon(){return `<svg class="ui-icon" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="${GITHUB_ICON_PATH}"/></svg>`;}

function evidenceMarquee(){
 const group=`<div class="auth-entry-track-group">${AUTH_ENTRY_TRACK.map(label=>`<span>${label}</span>`).join('')}</div>`;
 return `<div class="auth-entry-marquee-frame"><div class="auth-entry-marquee" aria-hidden="true"><div class="auth-entry-track">${group}${group}</div></div><button type="button" class="auth-entry-marquee-toggle" data-marquee-toggle="">Pause motion</button></div>`;
}

function reviewPaths(){
 return AUTH_ENTRY_PATHS.map(path=>`<article data-reveal><div class="auth-entry-path-visual" aria-hidden="true"><span></span><i></i><i></i><i></i></div><div class="auth-entry-path-copy"><span class="auth-entry-path-number">${path.number}</span><div><small>${path.eyebrow}</small><h3>${path.title}</h3><p>${path.description}</p></div></div></article>`).join('');
}

export function landingShell(){
 return `<main class="auth-entry landing-page" id="top">
  <header class="auth-entry-header landing-nav">
   <a class="auth-entry-product" href="#top"><i aria-hidden="true"></i><span><strong>Code Analysis Evidence Workbench</strong><small>Enterprise AppSec case file</small></span></a>
   <div class="auth-entry-nav-actions"><a href="#product-tour">Evidence model</a><div class="appearance-toggle auth-entry-theme" role="group" aria-label="Color theme"><button type="button" data-theme-value="dark">Dark</button><button type="button" data-theme-value="light">Light</button></div></div>
  </header>
  <section class="auth-entry-layout landing-hero" aria-labelledby="landing-title">
   <article class="auth-entry-action landing-copy">
    <span class="auth-entry-kicker">GitHub-controlled authorization</span>
    <h1 id="landing-title">${AUTH_ENTRY_TITLE}</h1>
    <p>${AUTH_ENTRY_DESCRIPTION}</p>
    <div class="landing-actions"><button type="button" class="auth-entry-primary" data-sign-in data-idle-label="${AUTH_ENTRY_PRIMARY_ACTION}">${githubIcon()}<span data-sign-in-label>${AUTH_ENTRY_PRIMARY_ACTION}</span></button><a class="auth-entry-secondary" href="#product-tour">Explore the evidence model</a></div>
    <span class="auth-entry-scope">${AUTH_ENTRY_SCOPE}</span>
    <div class="landing-status" aria-live="polite" aria-atomic="true"></div>
   </article>
  </section>
  <section class="auth-entry-statement" id="product-tour" data-reveal aria-labelledby="product-tour-title">
   ${evidenceMarquee()}
   <div class="auth-entry-statement-grid"><h2 id="product-tour-title">${AUTH_ENTRY_STORY_TITLE}</h2><p>${AUTH_ENTRY_STORY_DESCRIPTION}</p></div>
  </section>
  <section class="auth-entry-paths" aria-labelledby="review-paths-title">
   <header data-reveal><span>One evidence standard</span><h2 id="review-paths-title">Two review paths.<br>One canonical record.</h2><p>Automation and advisory intelligence have different roles. The interface keeps those roles explicit while preserving the same source identity.</p></header>
   <div class="auth-entry-path-grid">${reviewPaths()}</div>
  </section>
  <section class="auth-entry-trust" data-reveal aria-labelledby="trust-title"><span>Evidence before assurance</span><div><h2 id="trust-title">${AUTH_ENTRY_TRUST_TITLE}</h2><p>${AUTH_ENTRY_TRUST_DESCRIPTION}</p><button type="button" class="auth-entry-primary" data-sign-in data-idle-label="${AUTH_ENTRY_PRIMARY_ACTION}">${githubIcon()}<span data-sign-in-label>${AUTH_ENTRY_PRIMARY_ACTION}</span></button></div></section>
   <footer class="auth-entry-footer"><span class="institutional-marks auth-entry-institutions" role="group" aria-label="Institutional contributors"><span class="institutional-mark institutional-mark-trustlab"><img src="${trustLabLogo}" width="124" height="78" alt="IIT Bombay Trust Lab"></span><span class="institutional-marks-separator" aria-hidden="true"></span><span class="institutional-mark institutional-mark-mphasis"><img src="${mphasisLogo}" width="212" height="66" alt="Mphasis"></span></span><span class="auth-entry-credits"><span>Findings are scanner observations, not confirmed defects.</span><span>Visual reference: <a href="https://woven.toyota/en/" target="_blank" rel="noreferrer">Woven by Toyota</a> (inspiration only) · Typefaces via <a href="https://fonts.google.com/" target="_blank" rel="noreferrer">Google Fonts</a></span></span></footer>
 </main>`;
}
