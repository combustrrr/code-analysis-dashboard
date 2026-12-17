import {useEffect,useRef} from 'react';
import type {useLaunchAuth} from './useLaunchAuth';
import {readSessionHandle} from './authClient';
import {AppearanceToggle} from './Appearance';
import {GithubProviderIcon} from './GithubProviderIcon';
import {InstitutionalLockup} from './InstitutionalLockup';
import './auth.css';

type Auth=ReturnType<typeof useLaunchAuth>;

function copyFor(auth:Auth,accessPending:boolean){
 if(auth.stage==='redirecting')return{title:'Opening GitHub',detail:'Continue securely on GitHub to confirm your identity.'};
 if(auth.stage==='exchanging')return{title:'Confirming GitHub access',detail:'GitHub is confirming your identity and collaborator access.'};
 if(auth.stage==='verifying'||accessPending)return{title:'Verifying GitHub access',detail:'GitHub is confirming your identity and repository access.'};
 return{title:'Sign-in interrupted',detail:auth.error||'GitHub sign-in could not be completed.'};
}

export function AuthTransition({auth,accessError,accessPending=false,onClearAccessError}:{auth:Auth;accessError?:string;accessPending?:boolean;onClearAccessError?:()=>void}){
 const copy=copyFor(auth,accessPending),failed=Boolean(accessError||auth.error)&&!auth.pending&&!accessPending;
 const active=auth.stage==='redirecting'?0:1;
 const steps=[['GitHub','Confirm identity'],['Verify access','Derive repository scope'],['Open Projects','Reveal approved evidence']] as const;
 const retryButton=useRef<HTMLButtonElement>(null);
 useEffect(()=>{if(failed)retryButton.current?.focus();},[failed]);
 const canRetrySession=auth.state.status==='recoverable_error'&&auth.state.error.action==='RETRY'&&Boolean(readSessionHandle());
 const retry=()=>{onClearAccessError?.();(canRetrySession?auth.retry:auth.signIn)();};
 const homeHref=import.meta.env.BASE_URL||'./';
 return <main className="auth-transition auth-entry">
  <header className="auth-entry-header auth-transition-header">
   <a className="auth-entry-product" href={homeHref}><i aria-hidden="true"/><span><strong>Code Analysis Evidence Workbench</strong><small>Enterprise AppSec case file</small></span></a>
   <div className="auth-entry-nav-actions"><span className="auth-transition-header-state">Secure handoff</span><AppearanceToggle className="auth-entry-theme"/></div>
  </header>
  <section className="auth-transition-panel" aria-labelledby="auth-transition-title">
   <article className="auth-transition-copy">
    <span className="auth-entry-kicker">GitHub-controlled authorization</span>
    <span className="auth-transition-provider" aria-hidden="true"><GithubProviderIcon/> GitHub</span>
    <div className="auth-transition-message" role={failed?'alert':'status'} aria-live={failed?'assertive':'polite'} aria-atomic="true"><h1 id="auth-transition-title">{failed?'Sign-in interrupted':copy.title}</h1><p>{failed?(accessError||auth.error):copy.detail}</p></div>
    {!failed&&<div className="auth-transition-live"><i aria-hidden="true"/><span>{steps[active][1]}</span></div>}
    {failed&&<button ref={retryButton} type="button" className="auth-entry-primary" onClick={retry}>{canRetrySession?'Retry access check':'Start sign-in again'}</button>}
   </article>
   <aside className="auth-transition-progress" aria-label="Authorization handoff">
    <header><span>Secure handoff</span><strong>Credentials stay with GitHub.</strong></header>
    {!failed&&<ol className="auth-transition-steps" aria-label="Sign-in progress">{steps.map(([step,detail],index)=><li key={step} className={index<active?'is-complete':index===active?'is-active':''} aria-current={index===active?'step':undefined}><i aria-hidden="true">{index<active?'✓':String(index+1).padStart(2,'0')}</i><div><strong>{step}</strong><span>{detail}</span></div></li>)}</ol>}
    <p className="auth-transition-note"><span aria-hidden="true">◇</span><small>GitHub handles your credentials. The workbench receives only an opaque, short-lived application session.</small></p>
   </aside>
  </section>
  <footer className="auth-entry-footer auth-transition-footer"><InstitutionalLockup className="auth-entry-institutions" href={homeHref}/><span>Repository evidence remains hidden until access is verified.</span></footer>
 </main>;
}
