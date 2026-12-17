import {useEffect,useRef,useState,type MouseEvent} from 'react';
import type {useLaunchAuth} from './useLaunchAuth';
import {AppearanceToggle} from './Appearance';
import {GithubProviderIcon} from './GithubProviderIcon';
import {InstitutionalLockup} from './InstitutionalLockup';
import {parseAppRoute} from './appRoutes';
import {AUTH_ENTRY_BOUNDARIES,AUTH_ENTRY_DENIAL,AUTH_ENTRY_DESCRIPTION,AUTH_ENTRY_PATHS,AUTH_ENTRY_PRIMARY_ACTION,AUTH_ENTRY_SCOPE,AUTH_ENTRY_STORY_DESCRIPTION,AUTH_ENTRY_STORY_TITLE,AUTH_ENTRY_TITLE,AUTH_ENTRY_TRACK,AUTH_ENTRY_TRUST_DESCRIPTION,AUTH_ENTRY_TRUST_TITLE} from './authEntryCopy';
import {EVIDENCE_WEAVE_IDENTITY,EVIDENCE_WEAVE_LABEL,EVIDENCE_WEAVE_SHAPES,EVIDENCE_WEAVE_VIEWBOX} from './evidenceWeave';
import {setupLandingMotion} from './landingMotion';
import {readSessionHandle} from './authClient';
import './auth-entry.css';

type Auth=ReturnType<typeof useLaunchAuth>;

function requestedDestination(workspaceRequested:boolean){
 if(!workspaceRequested)return undefined;
 const route=parseAppRoute();
 if(route.kind==='project')return route.view==='issues'&&route.issue?'Issue evidence':'Project evidence';
 if(route.kind==='project-run')return'Run analysis';
 if(route.kind==='project-progress')return'Analysis status';
 if(route.kind==='settings')return'Settings';
 return'Project register';
}

export function EvidenceWeave(){
 return <div className="auth-entry-weave" aria-hidden="true"><svg viewBox={EVIDENCE_WEAVE_VIEWBOX} preserveAspectRatio="xMidYMid meet">{EVIDENCE_WEAVE_SHAPES.map((shape,index)=>{
  const key=`${shape.className}-${index}`;
  if('cx' in shape)return <circle key={key} className={shape.className} cx={shape.cx} cy={shape.cy} r={shape.r}/>;
  return <path key={key} className={shape.className} d={shape.d}/>;
 })}</svg><div className="weave-revision"><span>{EVIDENCE_WEAVE_LABEL}</span><strong>{EVIDENCE_WEAVE_IDENTITY}</strong></div></div>;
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
 const primaryLabel=auth.pending?'Signing in…':checking?'Verifying access…':signedIn?'Open evidence workbench':AUTH_ENTRY_PRIMARY_ACTION;
 const disabled=checking||(!signedIn&&!auth.available);
 const showGithubIcon=!signedIn&&!checking;
 const destination=requestedDestination(workspaceRequested);
 const canRetrySession=auth.state.status==='recoverable_error'&&auth.state.error.action==='RETRY'&&Boolean(readSessionHandle());
 const retry=()=>{onClearAccessError?.();(canRetrySession?auth.retry:auth.signIn)();};
 const scrollTo=(id:string)=>(event:MouseEvent<HTMLAnchorElement>)=>{event.preventDefault();document.getElementById(id)?.scrollIntoView({block:'start'});};
 useEffect(()=>rootRef.current?setupLandingMotion(rootRef.current):undefined,[]);
 return <main className="auth-entry" id="top" ref={rootRef}>
  <header className="auth-entry-header">
   <a className="auth-entry-product" href="#top" onClick={scrollTo('top')}><i aria-hidden="true"/><span><strong>Code Analysis Evidence Workbench</strong><small>Enterprise AppSec case file</small></span></a>
   <div className="auth-entry-nav-actions"><a href="#evidence-model" onClick={scrollTo('evidence-model')}>Evidence model</a><AppearanceToggle className="auth-entry-theme"/></div>
  </header>
  <section className="auth-entry-layout" aria-labelledby="auth-entry-title">
   <article className="auth-entry-action">
    <span className="auth-entry-kicker">GitHub-controlled authorization</span>
    <h1 id="auth-entry-title">{AUTH_ENTRY_TITLE}</h1>
    <p>{AUTH_ENTRY_DESCRIPTION}</p>
    {destination&&<div className="auth-entry-destination" aria-label="Requested destination"><span>Requested destination</span><strong>{destination}</strong><small>The protected route is preserved until access is verified.</small></div>}
    <div className="landing-actions"><button type="button" className="auth-entry-primary" onClick={primaryAction} disabled={disabled}>{showGithubIcon&&<GithubProviderIcon/>}{primaryLabel}</button><a className="auth-entry-secondary" href="#evidence-model" onClick={scrollTo('evidence-model')}>See how evidence is built</a></div>
    <span className="auth-entry-scope">{AUTH_ENTRY_SCOPE}</span>
    {workspaceRequested&&!accessError&&!auth.pending&&<p className="auth-entry-status" aria-live="polite">{accessPending?'Checking the protected destination…':'Sign in to continue to the protected destination.'}</p>}
    {!auth.available&&!auth.error&&<p className="auth-entry-status" aria-live="polite">GitHub sign-in is temporarily unavailable. Try again shortly.</p>}
    {(accessError||auth.error)&&!auth.pending&&<div className="auth-entry-error" role="alert"><strong>Access could not be established</strong><span>{accessError||auth.error}</span><button type="button" onClick={retry}>{canRetrySession?'Retry access check':'Start sign-in again'}</button></div>}
   </article>
   <aside className="auth-entry-chain" aria-labelledby="auth-entry-chain-title">
    <header><span>Evidence chain</span><h2 id="auth-entry-chain-title">From verified account to reviewable evidence.</h2></header>
    <EvidenceWeave/>
    <ol>{AUTH_ENTRY_BOUNDARIES.map(([term,description],index)=><li key={term}><span>{String(index+1).padStart(2,'0')}</span><div><strong>{term}</strong><p>{description}</p></div></li>)}</ol>
    <p className="auth-entry-denial">{AUTH_ENTRY_DENIAL}</p>
   </aside>
  </section>
  <section className="auth-entry-statement" id="evidence-model" data-reveal aria-labelledby="evidence-model-title">
   <EvidenceMarquee/>
   <div className="auth-entry-statement-grid"><h2 id="evidence-model-title">{AUTH_ENTRY_STORY_TITLE}</h2><p>{AUTH_ENTRY_STORY_DESCRIPTION}</p></div>
  </section>
  <section className="auth-entry-paths" aria-labelledby="review-paths-title">
   <header data-reveal><span>One evidence standard</span><h2 id="review-paths-title">Two review paths.<br/>One canonical record.</h2><p>Automation and advisory intelligence have different roles. The interface keeps those roles explicit while preserving the same source identity.</p></header>
   <div className="auth-entry-path-grid">{AUTH_ENTRY_PATHS.map(path=><article key={path.number} data-reveal><div className="auth-entry-path-visual" aria-hidden="true"><span/><i/><i/><i/></div><div className="auth-entry-path-copy"><span className="auth-entry-path-number">{path.number}</span><div><small>{path.eyebrow}</small><h3>{path.title}</h3><p>{path.description}</p></div></div></article>)}</div>
  </section>
  <section className="auth-entry-trust" data-reveal aria-labelledby="trust-title"><span>Evidence before assurance</span><div><h2 id="trust-title">{AUTH_ENTRY_TRUST_TITLE}</h2><p>{AUTH_ENTRY_TRUST_DESCRIPTION}</p><button type="button" className="auth-entry-primary" onClick={primaryAction} disabled={disabled}>{showGithubIcon&&<GithubProviderIcon/>}{primaryLabel}</button></div></section>
  <footer className="auth-entry-footer"><InstitutionalLockup className="auth-entry-institutions" href="#top" onClick={scrollTo('top')}/><span>Findings are scanner observations, not confirmed defects.</span></footer>
 </main>;
}
