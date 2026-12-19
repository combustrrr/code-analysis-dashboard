import React, {Component,lazy, Suspense, useEffect, useState,type ErrorInfo,type ReactNode} from 'react';
import {createRoot} from 'react-dom/client';
import './document.css';
import {AppearanceProvider} from './Appearance';
import {DashboardAccess} from './DashboardAccess';
import {LandingPage} from './LandingPage';
import {AuthTransition} from './AuthTransition';
import {JourneyState} from './JourneyState';
import {isWorkspaceRoute,navigateAppHash,parseAppRoute,routeHash} from './appRoutes';
import type {useLaunchAuth} from './useLaunchAuth';

const loadWorkspaceApp=()=>import('./WorkspaceApp');
const WorkspaceApp=lazy(()=>loadWorkspaceApp().then(module=>({default:module.WorkspaceApp})));
const loadProjectsApp=()=>import('./ProjectsApp');
const ProjectsApp=lazy(()=>loadProjectsApp().then(module=>({default:module.ProjectsApp})));
const OrganizationSelector=lazy(()=>import('./OrganizationSelector').then(module=>({default:module.OrganizationSelector})));
const AdministrationOrganizations=lazy(()=>import('./AdministrationOrganizations').then(module=>({default:module.AdministrationOrganizations})));
const OrganizationMembers=lazy(()=>import('./OrganizationMembers').then(module=>({default:module.OrganizationMembers})));
type Auth=ReturnType<typeof useLaunchAuth>;

class ApplicationErrorBoundary extends Component<{children:ReactNode},{failed:boolean}> {
 state={failed:false};
 static getDerivedStateFromError(){return{failed:true}}
 componentDidCatch(_error:Error,_info:ErrorInfo){/* The recovery screen intentionally avoids rendering error or bundle details. */}
 render(){return this.state.failed?<JourneyState size="route" mode="error" eyebrow="View unavailable" title="This application view could not be loaded" description="The current route is preserved, but the application stopped before the view could be presented. Reload this exact route to retry with the current application." steps={['Route','Application','View']} activeStep={1} action={<button type="button" className="journey-state-retry" onClick={()=>location.reload()}>Reload current view</button>}/>:this.props.children}
}

try{document.documentElement.dataset.motion=localStorage.getItem('analysis-motion')==='reduced'?'reduced':'system';}catch{document.documentElement.dataset.motion='system';}

function openWorkspace(){
 try{sessionStorage.setItem('analysis-workspace-requested','true');}catch{}
 navigateAppHash(routeHash({kind:'projects'}));
}

function PublicLanding({auth,accessError,accessPending,workspaceRequested,clearAccessError}:{auth:Auth;accessError?:string;accessPending?:boolean;workspaceRequested?:boolean;clearAccessError?:()=>void}){
 if(auth.state.status!=='anonymous'||accessPending)return <AuthTransition auth={auth} accessError={accessError} accessPending={accessPending} onClearAccessError={clearAccessError}/>;
 return <LandingPage auth={auth} accessError={accessError} accessPending={accessPending} workspaceRequested={workspaceRequested} onClearAccessError={clearAccessError} onStart={openWorkspace}/>;
}

function Authenticated({auth}:{auth:Auth}){
 if(!isWorkspaceRoute())return <AuthenticatedHome auth={auth}/>;
 return <WorkspaceRoute auth={auth}/>;
}

function AuthenticatedHome({auth}:{auth:Auth}){
 useEffect(()=>{navigateAppHash(routeHash({kind:'projects'}),{replace:true});},[]);
 return <Suspense fallback={<JourneyState size="route" eyebrow="Opening projects" title="Preparing your evidence workspace" description="The verified session is ready. The project register is being opened without exposing a previous user's evidence." steps={['Session','Projects','Workspace']} activeStep={1}/>}><ProjectsApp viewerAuth={auth}/></Suspense>;
}

function WorkspaceRoute({auth}:{auth:Auth}){
 const [kind,setKind]=useState(()=>parseAppRoute().kind);
 useEffect(()=>{const update=()=>{const parsed=parseAppRoute(),canonical=routeHash(parsed),recognized=/^#\/(projects(?:\/|$)|settings(?:\/|\?|$))/.test(location.hash);if(recognized&&location.hash!==canonical)navigateAppHash(canonical,{replace:true,preserveScroll:true});setKind(parsed.kind)};update();window.addEventListener('hashchange',update);return()=>window.removeEventListener('hashchange',update);},[]);
 return <Suspense fallback={<JourneyState size="route" eyebrow="Opening workspace" title="Preparing the selected evidence view" description="The protected route is preserved while the application view loads." steps={['Route','Context','View']} activeStep={1}/>} >{kind==='organization-selector'?<OrganizationSelector auth={auth}/>:kind==='admin-organizations'?<AdministrationOrganizations auth={auth}/>:kind==='organization-members'?<OrganizationMembers auth={auth}/>:kind==='projects'?<ProjectsApp viewerAuth={auth}/>:<WorkspaceApp viewerAuth={auth}/>}</Suspense>;
}

createRoot(document.getElementById('root')!).render(
 <ApplicationErrorBoundary>
  <AppearanceProvider>
   <DashboardAccess publicFallback={(auth,accessError,accessPending,workspaceRequested,clearAccessError)=><PublicLanding auth={auth} accessError={accessError} accessPending={accessPending} workspaceRequested={workspaceRequested} clearAccessError={clearAccessError}/>}>{auth=><Authenticated auth={auth!}/>}</DashboardAccess>
  </AppearanceProvider>
 </ApplicationErrorBoundary>
);
