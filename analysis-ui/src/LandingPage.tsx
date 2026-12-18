import {useEffect,useRef,useState,type MouseEvent} from 'react';
import type {useLaunchAuth} from './useLaunchAuth';
import {AppearanceToggle} from './Appearance';
import {GithubProviderIcon} from './GithubProviderIcon';
import {InstitutionalMarks} from './InstitutionalMarks';
import {parseAppRoute} from './appRoutes';
import {AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PATHS,AUTH_ENTRY_PRIMARY_ACTION,AUTH_ENTRY_SCOPE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_TITLE,AUTH_ENTRY_TRACK,AUTH_ENTRY_TRUST_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE} from './authEntryCopy';
import {setupLandingMotion} from './landingMotion';
import {readSessionHandle} from './authClient';
import './auth-entry.css';

type Auth=ReturnType<typeof useLaunchAuth>;

function requestedDestination(workspaceRequested:boolean){
 if(!workspaceRequested)return undefined;
 const route=parseAppRoute();
 if(route.kind==='project')return route.view==='issues'&&route.issue?'Observation details':'Project report';
 if(route.kind==='project-run')return'Run analysis';
 if(route.kind==='project-progress')return'Analysis status';
 if(route.kind==='settings')return'Settings';
 return'Projects';
}

export function EvidenceMarquee(){
 const [paused,setPaused]=useState(false);
 return <div className="auth-entry-marquee-frame" data-paused={paused||undefined}><div className="auth-entry-marquee" aria-hidden="true"><div className="auth-entry-track">{[0,1].map(copy=><div className="auth-entry-track-group" key={copy}>{AUTH_ENTRY_TRACK.map(label=><span key={label}>{label}</span>)}</div>)}</div></div><button type="button" className="auth-entry-marquee-toggle" data-marquee-toggle="" onClick={()=>setPaused(value=>!value)}>{paused?'Resume motion':'Pause motion'}</button></div>;
}

export function LandingPage({auth,onStart,onClearAccessError,accessError,accessPending=false,workspaceRequested=false}:{auth:Auth;onStart:()=>void;onClearAccessError?:()=>void;accessError?:string;accessPending?:boolean;workspaceRequested?:boolean}){
 const rootRef=useRef<HTMLElement>(null);
 const signedIn=Boolean(auth.session)&&!accessError;
 const checking=auth.pending||(workspaceRequested&&accessPending);
 const beginSignIn=()=>{onClearAccessError?.();auth.signIn();};
 const primaryAction=signedIn?onStart:beginSignIn;
 const primaryLabel=auth.pending?'Signing in…':checking?'Verifying access…':signedIn?'Open security workspace':AUTH_ENTRY_PRIMARY_ACTION;
 const disabled=checking||(!signedIn&&!auth.available);
 const showGithubIcon=!signedIn&&!checking;
 const destination=requestedDestination(workspaceRequested);
 const canRetrySession=auth.state.status==='recoverable_error'&&auth.state.error.action==='RETRY'&&Boolean(readSessionHandle());
 const retry=()=>{onClearAccessError?.();(canRetrySession?auth.retry:auth.signIn)();};
 const scrollTo=(id:string)=>(event:MouseEvent<HTMLAnchorElement>)=>{event.preventDefault();document.getElementById(id)?.scrollIntoView({block:'start'});};
 useEffect(()=>rootRef.current?setupLandingMotion(rootRef.current):undefined,[]);
 return <main className="auth-entry" id="top" ref={rootRef}>
  <header className="auth-entry-header">
   <a className="auth-entry-product" href="#top" onClick={scrollTo('top')}><i aria-hidden="true"/><span><strong>Code Analysis</strong><small>Application security review</small></span></a>
   <div className="auth-entry-nav-actions"><a href="#product-tour" onClick={scrollTo('product-tour')}>How it works</a><AppearanceToggle className="auth-entry-theme"/></div>
  </header>
  <section className="auth-entry-layout" aria-labelledby="auth-entry-title">
   <article className="auth-entry-action">
    <span className="auth-entry-kicker">Secure access through GitHub</span>
    <h1 id="auth-entry-title">{AUTH_ENTRY_TITLE}</h1>
    <p>{AUTH_ENTRY_DESCRIPTION}</p>
    {destination&&<div className="auth-entry-destination" aria-label="Requested destination"><span>Continue to</span><strong>{destination}</strong><small>This destination opens only after GitHub confirms access.</small></div>}
    <div className="landing-actions"><button type="button" className="auth-entry-primary" onClick={primaryAction} disabled={disabled}>{showGithubIcon&&<GithubProviderIcon/>}{primaryLabel}</button><a className="auth-entry-secondary" href="#product-tour" onClick={scrollTo('product-tour')}>See how reports work</a></div>
    <span className="auth-entry-scope">{AUTH_ENTRY_SCOPE}</span>
    {workspaceRequested&&!accessError&&!auth.pending&&<p className="auth-entry-status" aria-live="polite">{accessPending?'Checking your access…':'Sign in to continue.'}</p>}
    {!auth.available&&!auth.error&&<p className="auth-entry-status" aria-live="polite">GitHub sign-in is temporarily unavailable. Try again shortly.</p>}
    {(accessError||auth.error)&&!auth.pending&&<div className="auth-entry-error" role="alert"><strong>We could not open your workspace</strong><span>{accessError||auth.error}</span><button type="button" onClick={retry}>{canRetrySession?'Check access again':'Sign in again'}</button></div>}
   </article>
  </section>
  <section className="auth-entry-statement" id="product-tour" data-reveal aria-labelledby="product-tour-title">
   <EvidenceMarquee/>
   <div className="auth-entry-statement-grid"><h2 id="product-tour-title">{AUTH_ENTRY_STORY_TITLE}</h2><p>{AUTH_ENTRY_STORY_DESCRIPTION}</p></div>
  </section>
  <section className="auth-entry-paths" aria-labelledby="review-paths-title">
   <header data-reveal><span>One review record</span><h2 id="review-paths-title">Two types of analysis.<br/>One report.</h2><p>Automated scanners and AI advice serve different purposes. The report labels each clearly and ties both to the same revision.</p></header>
   <div className="auth-entry-path-grid">{AUTH_ENTRY_PATHS.map(path=><article key={path.number} data-reveal><div className="auth-entry-path-visual" aria-hidden="true"><span/><i/><i/><i/></div><div className="auth-entry-path-copy"><span className="auth-entry-path-number">{path.number}</span><div><small>{path.eyebrow}</small><h3>{path.title}</h3><p>{path.description}</p></div></div></article>)}</div>
  </section>
  <section className="auth-entry-trust" data-reveal aria-labelledby="trust-title"><span>Coverage limits</span><div><h2 id="trust-title">{AUTH_ENTRY_TRUST_TITLE}</h2><p>{AUTH_ENTRY_TRUST_DESCRIPTION}</p><button type="button" className="auth-entry-primary" onClick={primaryAction} disabled={disabled}>{showGithubIcon&&<GithubProviderIcon/>}{primaryLabel}</button></div></section>
  <footer className="auth-entry-footer"><InstitutionalMarks className="auth-entry-institutions"/><div className="auth-entry-credits"><span>Scanner observations are not confirmed defects unless an authorized evidence-state transition says confirmed.</span></div></footer>
 </main>;
}
