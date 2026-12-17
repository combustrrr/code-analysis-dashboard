import React, {lazy, Suspense, useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './document.css';
import {AppearanceProvider} from './Appearance';
import {DashboardAccess} from './DashboardAccess';
import {LandingPage} from './LandingPage';
import {AuthTransition} from './AuthTransition';
import {isWorkspaceRoute, parseAppRoute, routeHash} from './appRoutes';
import type {useLaunchAuth} from './useLaunchAuth';

const loadWorkspaceApp=()=>import('./WorkspaceApp');
const WorkspaceApp=lazy(()=>loadWorkspaceApp().then(module=>({default:module.WorkspaceApp})));
const loadProjectsApp=()=>import('./ProjectsApp');
const ProjectsApp=lazy(()=>loadProjectsApp().then(module=>({default:module.ProjectsApp})));
type Auth=ReturnType<typeof useLaunchAuth>;

try{document.documentElement.dataset.motion=localStorage.getItem('analysis-motion')==='reduced'?'reduced':'system';}catch{document.documentElement.dataset.motion='system';}

function openWorkspace(){
 try{sessionStorage.setItem('analysis-workspace-requested','true');}catch{}
 location.hash=routeHash({kind:'projects'});
}

function PublicLanding({auth,accessError,accessPending,workspaceRequested}:{auth:Auth;accessError?:string;accessPending?:boolean;workspaceRequested?:boolean}){
 if(auth.state.status!=='anonymous'||accessPending)return <AuthTransition auth={auth} accessError={accessError} accessPending={accessPending}/>;
 return <LandingPage auth={auth} accessError={accessError} accessPending={accessPending} workspaceRequested={workspaceRequested} onStart={openWorkspace}/>;
}

function Authenticated({auth}:{auth:Auth}){
 if(!isWorkspaceRoute())return <AuthenticatedHome auth={auth}/>;
 return <WorkspaceRoute auth={auth}/>;
}

function AuthenticatedHome({auth}:{auth:Auth}){
 useEffect(()=>{history.replaceState(null,'',routeHash({kind:'projects'}));},[]);
 return <Suspense fallback={<main className="workspace-loading" role="status">Opening project register...</main>}><ProjectsApp viewerAuth={auth}/></Suspense>;
}

function WorkspaceRoute({auth}:{auth:Auth}){
 const [kind,setKind]=useState(()=>parseAppRoute().kind);
 useEffect(()=>{const update=()=>{const parsed=parseAppRoute(),canonical=routeHash(parsed),recognized=/^#\/(projects(?:\/|$)|settings(?:\/|\?|$))/.test(location.hash);if(recognized&&location.hash!==canonical)history.replaceState(null,'',canonical);setKind(parsed.kind)};update();window.addEventListener('hashchange',update);return()=>window.removeEventListener('hashchange',update);},[]);
 return <Suspense fallback={<main className="workspace-loading" role="status">Opening workspace...</main>}>{kind==='projects'?<ProjectsApp viewerAuth={auth}/>:<WorkspaceApp viewerAuth={auth}/>}</Suspense>;
}

createRoot(document.getElementById('root')!).render(
 <AppearanceProvider>
  <DashboardAccess publicFallback={(auth,accessError,accessPending,workspaceRequested)=><PublicLanding auth={auth} accessError={accessError} accessPending={accessPending} workspaceRequested={workspaceRequested}/>}>{auth=><Authenticated auth={auth!}/>}</DashboardAccess>
 </AppearanceProvider>
);
