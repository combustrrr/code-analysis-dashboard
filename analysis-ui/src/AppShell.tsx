import {
  CodeOutlined,
  CoverageOutlined,
  FilePdfOutlined,
  FolderOpenOutlined,
  LogoutOutlined,
  PlayCircleOutlined,
  SettingOutlined,
  UserOutlined,
} from './icons';
import {useEffect,useRef,useState,type ReactNode} from 'react';
import {parseAppRoute,routeHash,type ProjectView} from './appRoutes';
import {InstitutionalLockup} from './InstitutionalLockup';
import type {useLaunchAuth} from './useLaunchAuth';

type Auth=ReturnType<typeof useLaunchAuth>;

const projectViews:{key:ProjectView;label:string;shortLabel:string;icon:ReactNode}[]=[
  {key:'issues',label:'Findings',shortLabel:'Findings',icon:<CodeOutlined/>},
  {key:'coverage',label:'Coverage',shortLabel:'Coverage',icon:<CoverageOutlined/>},
  {key:'report',label:'Exports',shortLabel:'Exports',icon:<FilePdfOutlined/>},
];

export function AppShell({auth,children,status,canRun}:{auth?:Auth;children:ReactNode;status?:ReactNode;canRun?:boolean}){
 const [mobileMenuOpen,setMobileMenuOpen]=useState(false);
 const mobileMoreButtonRef=useRef<HTMLButtonElement>(null);
 const mobileMoreMenuRef=useRef<HTMLDivElement>(null);
 const route=parseAppRoute();
 const configuredProjects=auth?.session?.registry?.projects.length;
 const projectId=route.kind==='project'||route.kind==='project-run'||route.kind==='project-progress'?route.projectId:route.kind==='settings'?route.projectId:undefined;
 const selectedProject=auth?.session?.registry?.projects.find(project=>String(project.id)===projectId);
 const repository=selectedProject?.source_repository;
 const repositoryName=repository||'Evidence workbench';
 const activeView=route.kind==='project'?(route.view==='overview'?'issues':route.view):route.kind==='project-run'||route.kind==='project-progress'?'run':undefined;
 const canWrite=canRun??auth?.session?.capabilities?.write===true;
 const target=route.kind==='project'||route.kind==='project-run'||route.kind==='project-progress'||route.kind==='settings'?route.target:undefined;
 const projectHref=(view:ProjectView)=>projectId?routeHash({kind:'project',projectId,target,view}):routeHash({kind:'projects'});
 const projectNavigation=projectId&&<>
  <span className="shell-nav-label">Review evidence</span>
  {projectViews.map(item=><a key={item.key} aria-label={item.label} title={item.label} className={activeView===item.key?'active':''} aria-current={activeView===item.key?'page':undefined} href={projectHref(item.key)}>{item.icon}<span>{item.label}</span></a>)}
 </>;
 useEffect(()=>{
  if(!mobileMenuOpen)return;
  const closeForOutside=(event:Event)=>{
   const node=event.target;
   if(!(node instanceof Node)||mobileMoreButtonRef.current?.contains(node)||mobileMoreMenuRef.current?.contains(node))return;
   setMobileMenuOpen(false);
  };
  const closeForKey=(event:KeyboardEvent)=>{
   if(event.key!=='Escape')return;
   setMobileMenuOpen(false);
   requestAnimationFrame(()=>mobileMoreButtonRef.current?.focus());
  };
  document.addEventListener('pointerdown',closeForOutside);
  document.addEventListener('focusin',closeForOutside);
  window.addEventListener('keydown',closeForKey);
  return()=>{document.removeEventListener('pointerdown',closeForOutside);document.removeEventListener('focusin',closeForOutside);window.removeEventListener('keydown',closeForKey);};
 },[mobileMenuOpen]);
 useEffect(()=>setMobileMenuOpen(false),[route.kind,projectId,activeView,target]);
 const closeMobileMenu=()=>setMobileMenuOpen(false);
 return <div className={`application-shell${route.kind==='projects'?' projects-shell':''}`}>
  <aside className="shell-header" aria-label="Evidence workbench">
   <div className="shell-product"><i aria-hidden="true"/><span><strong>Evidence Workbench</strong><small>AppSec case file</small></span></div>
   <InstitutionalLockup className="shell-brand" href={routeHash({kind:'projects'})}/>
   <nav className="shell-links" aria-label="Workspace navigation">
    <a aria-label="Projects" title="Projects" className={route.kind==='projects'?'active':''} aria-current={route.kind==='projects'?'page':undefined} href={routeHash({kind:'projects'})}><FolderOpenOutlined/><span>Projects</span></a>
    {projectNavigation}
    <span className="shell-nav-divider" aria-hidden="true"/>
    {projectId&&canWrite&&<a aria-label="Run analysis" title="Run analysis" className={activeView==='run'?'active':''} aria-current={activeView==='run'?'page':undefined} href={routeHash({kind:'project-run',projectId,target})}><PlayCircleOutlined/><span>Run analysis</span></a>}
    <a aria-label="Settings" title="Settings" className={route.kind==='settings'?'active':''} aria-current={route.kind==='settings'?'page':undefined} href={routeHash({kind:'settings',section:'overview',projectId,target})}><SettingOutlined/><span>Settings</span></a>
   </nav>
   <div className="shell-actions"><span className="shell-user"><UserOutlined/><span>{auth?.session?.login||`${configuredProjects??0} projects`}</span></span>{auth?.session&&<button type="button" className="shell-native-button" aria-label="Sign out" title="Sign out" onClick={auth.signOut}><LogoutOutlined/><span>Sign out</span></button>}</div>
  </aside>
  <header className="shell-mobile-target"><i aria-hidden="true"/><strong>{repositoryName}</strong><span>{projectId?(activeView==='run'?'Run':projectViews.find(item=>item.key===activeView)?.shortLabel||'Evidence'):'Projects'}</span></header>
  {status&&<div className="shell-status">{status}</div>}
  {children}
  <nav className={`shell-mobile-nav${projectId?'':' shell-mobile-nav-global'}`} aria-label={projectId?'Project navigation':'Workspace navigation'}>{projectId?projectViews.map(item=><a key={item.key} onClick={closeMobileMenu} className={activeView===item.key?'active':''} aria-current={activeView===item.key?'page':undefined} href={projectHref(item.key)}>{item.icon}<span>{item.shortLabel}</span></a>):<><a onClick={closeMobileMenu} className={route.kind==='projects'?'active':''} aria-current={route.kind==='projects'?'page':undefined} href={routeHash({kind:'projects'})}><FolderOpenOutlined/><span>Projects</span></a><a onClick={closeMobileMenu} className={route.kind==='settings'?'active':''} aria-current={route.kind==='settings'?'page':undefined} href={routeHash({kind:'settings',section:'overview'})}><SettingOutlined/><span>Settings</span></a></>}<button ref={mobileMoreButtonRef} type="button" className={mobileMenuOpen?'active':''} aria-expanded={mobileMenuOpen} aria-controls="mobile-workspace-menu" aria-label="More workspace destinations" onClick={()=>setMobileMenuOpen(value=>!value)}><span className="shell-more-glyph" aria-hidden="true">•••</span><span>More</span></button></nav>
  {mobileMenuOpen&&<div ref={mobileMoreMenuRef} id="mobile-workspace-menu" className="shell-mobile-more" aria-label="More workspace destinations"><a onClick={closeMobileMenu} href={routeHash({kind:'projects'})}><FolderOpenOutlined/>Projects</a>{projectId&&canWrite&&<a onClick={closeMobileMenu} href={routeHash({kind:'project-run',projectId,target})}><PlayCircleOutlined/>Run analysis</a>}<a onClick={closeMobileMenu} href={routeHash({kind:'settings',section:'overview',projectId,target})}><SettingOutlined/>Settings</a>{auth?.session&&<button type="button" onClick={()=>{closeMobileMenu();auth.signOut();}}><LogoutOutlined/>Sign out</button>}</div>}
 </div>;
}
