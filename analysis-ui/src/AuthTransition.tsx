import {useEffect,useRef} from 'react';
import type {useLaunchAuth} from './useLaunchAuth';
import {readSessionHandle} from './authClient';
import {AppearanceToggle} from './Appearance';
import {GithubProviderIcon} from './GithubProviderIcon';
import {InstitutionalMarks} from './InstitutionalMarks';
import './auth.css';

type Auth=ReturnType<typeof useLaunchAuth>;

function copyFor(auth:Auth,accessPending:boolean){
 if(auth.stage==='redirecting')return{title:'Opening GitHub',detail:'Continue to GitHub to confirm your identity.'};
 if(auth.stage==='exchanging')return{title:'Confirming your GitHub account',detail:'GitHub is confirming your identity and repository permissions.'};
 if(auth.stage==='verifying'||accessPending)return{title:'Checking repository access',detail:'We are verifying which repositories this account can open.'};
 return{title:'Sign-in was interrupted',detail:auth.error||'GitHub sign-in could not be completed.'};
}

export function AuthTransition({auth,accessError,accessPending=false,onClearAccessError}:{auth:Auth;accessError?:string;accessPending?:boolean;onClearAccessError?:()=>void}){
 const copy=copyFor(auth,accessPending),failed=Boolean(accessError||auth.error)&&!auth.pending&&!accessPending;
 const active=auth.stage==='redirecting'?0:1;
 const steps=[['GitHub','Confirm your identity'],['Repository access','Check your permissions'],['Projects','Open your workspace']] as const;
 const retryButton=useRef<HTMLButtonElement>(null);
 useEffect(()=>{if(failed)retryButton.current?.focus();},[failed]);
 const canRetrySession=auth.state.status==='recoverable_error'&&auth.state.error.action==='RETRY'&&Boolean(readSessionHandle());
 const retry=()=>{onClearAccessError?.();(canRetrySession?auth.retry:auth.signIn)();};
 const homeHref=import.meta.env.BASE_URL||'./';
 return <main className="auth-transition auth-entry">
  <header className="auth-entry-header auth-transition-header">
   <a className="auth-entry-product" href={homeHref}><i aria-hidden="true"/><span><strong>Code Analysis</strong><small>Application security review</small></span></a>
   <div className="auth-entry-nav-actions"><span className="auth-transition-header-state">{failed?'Sign-in stopped':'Signing in securely'}</span><AppearanceToggle className="auth-entry-theme"/></div>
  </header>
  <section className="auth-transition-panel" aria-labelledby="auth-transition-title">
   <article className="auth-transition-copy">
    <span className="auth-entry-kicker">Secure access through GitHub</span>
    <span className="auth-transition-provider" aria-hidden="true"><GithubProviderIcon/> GitHub</span>
    <div className="auth-transition-message" role={failed?'alert':'status'} aria-live={failed?'assertive':'polite'} aria-atomic="true"><h1 id="auth-transition-title">{failed?'Sign-in was interrupted':copy.title}</h1><p>{failed?(accessError||auth.error):copy.detail}</p></div>
    {!failed&&<div className="auth-transition-live"><i aria-hidden="true"/><span>{steps[active][1]}</span></div>}
    {failed&&<button ref={retryButton} type="button" className="auth-entry-primary" onClick={retry}>{canRetrySession?'Check access again':'Sign in again'}</button>}
   </article>
   <aside className="auth-transition-progress" aria-label={failed?'Sign-in stopped':'Sign-in status'}>
    <header><span>{failed?'Sign-in stopped':'Sign-in progress'}</span><strong>Your credentials stay with GitHub.</strong></header>
    {!failed&&<ol className="auth-transition-steps" aria-label="Sign-in progress">{steps.map(([step,detail],index)=><li key={step} className={index<active?'is-complete':index===active?'is-active':''} aria-current={index===active?'step':undefined}><i aria-hidden="true">{index<active?'✓':String(index+1).padStart(2,'0')}</i><div><strong>{step}</strong><span>{detail}</span></div></li>)}</ol>}
    <p className="auth-transition-note"><span aria-hidden="true">◇</span><small>GitHub handles sign-in. This page receives only an opaque, short-lived application session.</small></p>
   </aside>
  </section>
  <footer className="auth-entry-footer auth-transition-footer"><InstitutionalMarks className="auth-entry-institutions"/><span>Reports remain hidden until access is verified.</span></footer>
 </main>;
}
