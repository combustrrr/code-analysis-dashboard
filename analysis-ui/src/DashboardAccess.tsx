import {useEffect,useState,type ReactNode} from 'react';
import {DashboardApiError,pendingAuthDestination,restoreAuthDestination,useLaunchAuth} from './useLaunchAuth';
import {applicationEndpoint,setReportSession} from './repositoryReports';
import {isWorkspaceRoute,navigateAppHash,routeHash} from './appRoutes';
import {JourneyState} from './JourneyState';

export function DashboardAccess({children,publicFallback}:{children:(auth?:ReturnType<typeof useLaunchAuth>)=>ReactNode;publicFallback?:(auth:ReturnType<typeof useLaunchAuth>,accessError?:string,accessPending?:boolean,workspaceRequested?:boolean,clearAccessError?:()=>void)=>ReactNode}) {
 const auth=useLaunchAuth(applicationEndpoint);
 // Repository deployments are known to require GitHub access at build time.
 // Start OAuth immediately instead of blocking first paint on a config round trip.
 const [required,setRequired]=useState<boolean|undefined>(()=>import.meta.env.VITE_APPLICATION_MODE==='repositories'?true:undefined);
 const [verified,setVerified]=useState<string>();
 const [error,setError]=useState('');
 const [workspaceRequested,setWorkspaceRequested]=useState(()=>isWorkspaceRoute()||Boolean(pendingAuthDestination()?.includes('#/')));
 useEffect(()=>{if(!applicationEndpoint||required!==undefined)return;let active=true;
  fetch(applicationEndpoint+'/api/public/config',{cache:'no-store'}).then(async r=>{if(!r.ok)throw new Error('Access configuration unavailable.');return r.json();}).then(c=>{if(active)setRequired(c.require_login===true||c.require_report_login===true);}).catch(()=>{if(active)setError('Could not verify dashboard access. Reload to retry.');});return()=>{active=false;};
 },[required]);
 useEffect(()=>{const update=()=>setWorkspaceRequested(isWorkspaceRoute());window.addEventListener('hashchange',update);return()=>window.removeEventListener('hashchange',update);},[]);
 useEffect(()=>{setVerified(undefined);setReportSession(undefined);if(!required||!auth.session)return;
  let active=true,rechecking=false;const token=auth.session.token;
  const verify=async(recheck=false)=>{if(recheck&&rechecking)return;if(recheck)rechecking=true;try{if(recheck||!auth.verified)await auth.api('session');if(active){setReportSession(token);setVerified(token);setError('');}}catch(e){if(!active)return;const revoked=e instanceof DashboardApiError&&['session_invalid','viewer_not_authorized'].includes(e.code||'');if(revoked){setReportSession(undefined);setVerified(undefined);setError(e.message);restoreAuthDestination();auth.signOut();}else if(!recheck){setReportSession(undefined);setVerified(undefined);setError(e instanceof Error?e.message:'GitHub access could not be verified.');}else{setError('Access verification is temporarily unavailable. Your session remains active while the service retries.');}}finally{if(recheck)rechecking=false;}};
  const denied=()=>{void verify(true);};
  let lastVerified=Date.now();
  const recheck=()=>{if(!document.hidden&&Date.now()-lastVerified>=5*60*1000){lastVerified=Date.now();void verify(true);}};
  void verify();const timer=window.setInterval(recheck,5*60*1000);document.addEventListener('visibilitychange',recheck);window.addEventListener('focus',recheck);window.addEventListener('analysis-access-denied',denied);
  return()=>{active=false;clearInterval(timer);document.removeEventListener('visibilitychange',recheck);window.removeEventListener('focus',recheck);window.removeEventListener('analysis-access-denied',denied);setReportSession(undefined);};
 },[required,auth.session?.token,auth.verified]);
 useEffect(()=>{if(!auth.session||verified!==auth.session.token)return;try{const restored=restoreAuthDestination();if(sessionStorage.getItem('analysis-workspace-requested')==='true'){sessionStorage.removeItem('analysis-workspace-requested');if(!isWorkspaceRoute())navigateAppHash(routeHash({kind:'projects'}));setWorkspaceRequested(true);}else if(restored)setWorkspaceRequested(isWorkspaceRoute());}catch{}},[auth.session?.token,verified]);
 if(!applicationEndpoint)return children(auth.available?auth:undefined);
 if(required===false)return children();
 if(auth.session&&verified===auth.session.token)return <>{children({...auth,signOut:()=>{setReportSession(undefined);setVerified(undefined);auth.signOut();}})}</>;
 if(publicFallback)return <>{publicFallback(auth,error,required===true&&!!auth.session&&verified!==auth.session.token&&!error,workspaceRequested,()=>setError(''))}</>;
 const accessError=error||auth.error;
 return <JourneyState size="route" eyebrow={accessError?'Access needs attention':auth.pending?'GitHub authorization':'Protected workspace'} title={accessError?'The workspace could not be opened':auth.pending?'Continuing with GitHub':'Establish access before evidence is shown'} description={accessError||'Sign in with an authorized GitHub account to review configured projects, current reports, and scanner evidence.'} mode={accessError?'error':auth.pending||required===undefined?'loading':'ready'} steps={['GitHub','Access','Workspace']} activeStep={0} action={<button type="button" className="landing-button landing-button-primary" disabled={required!==true||auth.pending} onClick={auth.signIn}>{auth.pending?'Signing in…':accessError?'Try sign-in again':'Sign in with GitHub'}</button>} detail={required===undefined&&!accessError?'Checking the access configuration before sign-in is enabled.':undefined}/>;
}
