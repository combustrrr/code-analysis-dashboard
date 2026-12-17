import trustLabLogo from './assets/trustlab-logo-landing.webp';
import mphasisLogo from './assets/mphasis-logo-landing.webp';
import {AUTH_ENTRY_BOUNDARIES,AUTH_ENTRY_DENIAL,AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PATHS,AUTH_ENTRY_SCOPE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_TITLE,AUTH_ENTRY_TRUST_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE} from './authEntryCopy';

function evidenceWeave(){
 return `<div class="auth-entry-weave" aria-hidden="true"><svg viewBox="0 0 760 760" preserveAspectRatio="xMidYMid slice"><path class="weave-path weave-path-a" d="M-30 94 C170 94 136 250 332 250 S480 406 790 406"/><path class="weave-path weave-path-b" d="M-30 182 C168 182 162 332 352 332 S514 492 790 492"/><path class="weave-path weave-path-c" d="M-30 270 C144 270 186 414 382 414 S548 578 790 578"/><circle cx="332" cy="250" r="8"/><circle cx="352" cy="332" r="8"/><circle cx="382" cy="414" r="8"/><circle class="weave-terminal" cx="654" cy="492" r="12"/></svg></div>`;
}

function reviewPaths(){
 return AUTH_ENTRY_PATHS.map(path=>`<article data-reveal><div class="auth-entry-path-visual" aria-hidden="true"><span></span><i></i><i></i><i></i></div><div class="auth-entry-path-copy"><span class="auth-entry-path-number">${path.number}</span><div><small>${path.eyebrow}</small><h3>${path.title}</h3><p>${path.description}</p></div></div></article>`).join('');
}

export function landingShell(){
 return `<main class="auth-entry landing-page" id="top">
  <header class="auth-entry-header landing-nav">
   <a class="auth-entry-product" href="#top"><i aria-hidden="true"></i><span><strong>Code Analysis Evidence Workbench</strong><small>Enterprise AppSec case file</small></span></a>
   <div class="auth-entry-nav-actions"><a href="#evidence-model">Evidence model</a><div class="appearance-toggle auth-entry-theme" role="group" aria-label="Color theme"><button type="button" data-theme-value="dark">Dark</button><button type="button" data-theme-value="light">Light</button></div></div>
  </header>
  <section class="auth-entry-layout landing-hero" aria-labelledby="landing-title">
   ${evidenceWeave()}
   <article class="auth-entry-action landing-copy">
    <span class="auth-entry-kicker">GitHub-controlled authorization</span>
    <h1 id="landing-title">${AUTH_ENTRY_TITLE}</h1>
    <p>${AUTH_ENTRY_DESCRIPTION}</p>
    <div class="landing-actions"><button type="button" class="auth-entry-primary" data-sign-in>Sign in with GitHub</button><a class="auth-entry-secondary" href="#evidence-model">See how evidence is built</a></div>
    <span class="auth-entry-scope">${AUTH_ENTRY_SCOPE}</span>
    <div class="landing-status" aria-live="polite" aria-atomic="true"></div>
   </article>
   <aside class="auth-entry-chain landing-proof" aria-labelledby="landing-chain-title">
    <header><span>Evidence chain</span><h2 id="landing-chain-title">From verified account to reviewable evidence.</h2></header>
    <ol>${AUTH_ENTRY_BOUNDARIES.map(([term,description],index)=>`<li><span>${String(index+1).padStart(2,'0')}</span><div><strong>${term}</strong><p>${description}</p></div></li>`).join('')}</ol>
    <p class="auth-entry-denial">${AUTH_ENTRY_DENIAL}</p>
   </aside>
  </section>
  <section class="auth-entry-statement" id="evidence-model" data-reveal aria-labelledby="evidence-model-title">
   <div class="auth-entry-track" aria-hidden="true"><span>Repository</span><span>Target</span><span>Revision</span><span>Evidence</span></div>
   <div class="auth-entry-statement-grid"><h2 id="evidence-model-title">${AUTH_ENTRY_STORY_TITLE}</h2><p>${AUTH_ENTRY_STORY_DESCRIPTION}</p></div>
  </section>
  <section class="auth-entry-paths" aria-labelledby="review-paths-title">
   <header data-reveal><span>One evidence standard</span><h2 id="review-paths-title">Two review paths.<br>One canonical record.</h2><p>Automation and advisory intelligence have different roles. The interface keeps those roles explicit while preserving the same source identity.</p></header>
   <div class="auth-entry-path-grid">${reviewPaths()}</div>
  </section>
  <section class="auth-entry-trust" data-reveal aria-labelledby="trust-title"><span>Evidence before assurance</span><div><h2 id="trust-title">${AUTH_ENTRY_TRUST_TITLE}</h2><p>${AUTH_ENTRY_TRUST_DESCRIPTION}</p><button type="button" class="auth-entry-primary" data-sign-in>Open the evidence workbench</button></div></section>
  <footer class="auth-entry-footer"><a class="institutional-lockup auth-entry-institutions" href="#top" aria-label="Trust Lab and Mphasis"><img class="institutional-lockup-trustlab" src="${trustLabLogo}" width="124" height="78" alt="" aria-hidden="true"><span class="institutional-lockup-separator" aria-hidden="true"></span><img class="institutional-lockup-mphasis" src="${mphasisLogo}" width="212" height="66" alt="" aria-hidden="true"></a><span>Findings are scanner observations, not confirmed defects.</span></footer>
 </main>`;
}
