import {
  CodeOutlined,
  CoverageOutlined,
  FilePdfOutlined,
  FolderOpenOutlined,
  LogoutOutlined,
  OverviewOutlined,
  PlayCircleOutlined,
  SettingOutlined,
  UserOutlined,
} from './icons';
import {useEffect,useRef,useState,type MouseEvent as ReactMouseEvent,type ReactNode} from 'react';
import {navigateAppHash,parseAppRoute,routeHash,type ProjectView} from './appRoutes';
import {InstitutionalMarks} from './InstitutionalMarks';
import type {useLaunchAuth} from './useLaunchAuth';
import {message} from './ui';
import {organizationInitials,roleLabel} from './organizationCopy';
import './shell-styles.css';
import './organization-experience.css';

type Auth=ReturnType<typeof useLaunchAuth>;

const projectViews:{key:ProjectView;label:string;shortLabel:string;icon:ReactNode}[]=[
  {key:'overview',label:'Overview',shortLabel:'Overview',icon:<OverviewOutlined/>},
  {key:'issues',label:'Observations',shortLabel:'Observations',icon:<CodeOutlined/>},
  {key:'coverage',label:'Coverage',shortLabel:'Coverage',icon:<CoverageOutlined/>},
  {key:'report',label:'Exports',shortLabel:'Exports',icon:<FilePdfOutlined/>},
];
const mobileProjectViews=projectViews.filter(item=>item.key!=='report');

export function AppShell({auth,children,status,canRun}:{auth?:Auth;children:ReactNode;status?:ReactNode;canRun?:boolean}){
 const [mobileMenuOpen,setMobileMenuOpen]=useState(false);
 const mobileMoreButtonRef=useRef<HTMLButtonElement>(null);
 const mobileMoreMenuRef=useRef<HTMLDivElement>(null);
 const route=parseAppRoute();
 const configuredProjects=auth?.session?.registry?.projects.length;
 const projectId=route.kind==='project'||route.kind==='project-run'||route.kind==='project-progress'?route.projectId:route.kind==='settings'?route.projectId:undefined;
 const selectedProject=auth?.session?.registry?.projects.find(project=>String(project.id)===projectId);
 const repository=selectedProject?.source_repository;
 const repositoryName=repository||'Code Analysis';
 const activeOrganization=auth?.session?.active_organization;
 const activeView=route.kind==='project'?route.view:route.kind==='project-run'||route.kind==='project-progress'?'run':undefined;
 const canWrite=canRun??auth?.session?.capabilities?.write===true;
 const canManageMembers=Boolean(auth?.session?.active_organization_id)&&(auth?.session?.is_platform_admin||auth?.session?.organization_role==='org_admin');
 const settingsAllowed=auth?.session?.is_platform_admin===true||auth?.session?.organization_role!=='viewer';
 const mobileSettingsAllowed=settingsAllowed;
 const target=route.kind==='project'||route.kind==='project-run'||route.kind==='project-progress'||route.kind==='settings'?route.target:undefined;
 const projectHref=(view:ProjectView)=>projectId?routeHash({kind:'project',projectId,target,view}):routeHash({kind:'projects'});
 const follow=(destination:string,after?:()=>void)=>(event:ReactMouseEvent<HTMLAnchorElement>)=>{if(event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;event.preventDefault();after?.();navigateAppHash(destination);};
 const projectNavigation=projectId&&<>
  <span className="shell-nav-label">Project review</span>
  {projectViews.map(item=>{const destination=projectHref(item.key);return <a key={item.key} aria-label={item.label} title={item.label} className={activeView===item.key?'active':''} aria-current={activeView===item.key?'page':undefined} href={destination} onClick={follow(destination)}>{item.icon}<span>{item.label}</span></a>})}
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
 useEffect(()=>{if(!auth?.session)message.destroy();},[auth?.session]);
 const closeMobileMenu=()=>setMobileMenuOpen(false);
 const signOut=()=>{message.destroy();auth?.signOut();};
 return <div className={`application-shell${route.kind==='projects'?' projects-shell':''}`}>
  <aside className="shell-header" aria-label="Security review workspace">
   <div className="shell-product"><i aria-hidden="true"/><span><strong>Code Analysis</strong><small>Observations and coverage</small></span></div>
    <InstitutionalMarks className="shell-brand"/>
   <nav className="shell-links" aria-label="Workspace navigation">
    <a aria-label="Projects" title="Projects" className={route.kind==='projects'?'active':''} aria-current={route.kind==='projects'?'page':undefined} href={routeHash({kind:'projects'})} onClick={follow(routeHash({kind:'projects'}))}><FolderOpenOutlined/><span>Projects</span></a>
    {projectNavigation}
    <span className="shell-nav-divider" aria-hidden="true"/>
    {projectId&&canWrite&&<a aria-label="Run analysis" title="Run analysis" className={activeView==='run'?'active':''} aria-current={activeView==='run'?'page':undefined} href={routeHash({kind:'project-run',projectId,target})} onClick={follow(routeHash({kind:'project-run',projectId,target}))}><PlayCircleOutlined/><span>Run analysis</span></a>}
    {auth?.session?.is_platform_admin&&<a aria-label="Administration" title="Administration" className={route.kind==='admin-organizations'?'active':''} aria-current={route.kind==='admin-organizations'?'page':undefined} href={routeHash({kind:'admin-organizations'})} onClick={follow(routeHash({kind:'admin-organizations'}))}><SettingOutlined/><span>Administration</span></a>}
    {canManageMembers&&<a aria-label="Members and roles" title="Members and roles" className={route.kind==='organization-members'?'active':''} aria-current={route.kind==='organization-members'?'page':undefined} href={routeHash({kind:'organization-members'})} onClick={follow(routeHash({kind:'organization-members'}))}><UserOutlined/><span>Members</span></a>}
    {settingsAllowed&&<a aria-label="Settings" title="Settings" className={route.kind==='settings'?'active':''} aria-current={route.kind==='settings'?'page':undefined} href={routeHash({kind:'settings',section:'overview',projectId,target})} onClick={follow(routeHash({kind:'settings',section:'overview',projectId,target}))}><SettingOutlined/><span>Settings</span></a>}
   </nav>
   <div className="shell-actions">{auth?.session&&<a className="shell-organization" title={`${activeOrganization?.name||'Organization access'}${auth.session.organization_role?` · ${roleLabel(auth.session.organization_role)}`:''} — switch organization`} aria-label={`${activeOrganization?.name||'Organization access'}, ${roleLabel(auth.session.organization_role)||'select organization'}. Switch organization`} href={routeHash({kind:'organization-selector'})} onClick={follow(routeHash({kind:'organization-selector'}))}><i className="shell-organization-mark" aria-hidden="true" data-initials={organizationInitials(activeOrganization?.name)}/><span className="shell-organization-text"><strong>{activeOrganization?.name||'Organization access'}</strong>{' '}<small>{roleLabel(auth.session.organization_role)||'Select organization'}</small></span></a>}<span className="shell-user" title={auth?.session?.login}><UserOutlined/><span>{auth?.session?.login||`${configuredProjects??0} projects`}</span></span>{auth?.session&&<button type="button" className="shell-native-button" aria-label="Sign out" title="Sign out" onClick={signOut}><LogoutOutlined/><span>Sign out</span></button>}</div>
  </aside>
  <header className="shell-mobile-target"><i aria-hidden="true"/><strong>{repositoryName}</strong><span>{projectId?(activeView==='run'?'Run':projectViews.find(item=>item.key===activeView)?.shortLabel||'Workspace'):'Projects'}</span></header>
  {status&&<div className="shell-status">{status}</div>}
  {children}
  <nav className={`shell-mobile-nav${projectId?'':' shell-mobile-nav-global'}`} aria-label={projectId?'Project navigation':'Workspace navigation'}>{projectId?mobileProjectViews.map(item=>{const destination=projectHref(item.key);return <a key={item.key} onClick={follow(destination,closeMobileMenu)} className={activeView===item.key?'active':''} aria-current={activeView===item.key?'page':undefined} href={destination}>{item.icon}<span>{item.shortLabel}</span></a>}):<><a onClick={follow(routeHash({kind:'projects'}),closeMobileMenu)} className={route.kind==='projects'?'active':''} aria-current={route.kind==='projects'?'page':undefined} href={routeHash({kind:'projects'})}><FolderOpenOutlined/><span>Projects</span></a>{mobileSettingsAllowed&&<a onClick={follow(routeHash({kind:'settings',section:'overview'}),closeMobileMenu)} className={route.kind==='settings'?'active':''} aria-current={route.kind==='settings'?'page':undefined} href={routeHash({kind:'settings',section:'overview'})}><SettingOutlined/><span>Settings</span></a>}</>}<button ref={mobileMoreButtonRef} type="button" className={mobileMenuOpen||activeView==='report'?'active':''} aria-expanded={mobileMenuOpen} aria-controls="mobile-workspace-menu" aria-label={activeView==='report'?'More workspace destinations, Exports selected':'More workspace destinations'} onClick={()=>setMobileMenuOpen(value=>{if(!value)message.destroy();return!value;})}><span className="shell-more-glyph" aria-hidden="true">•••</span><span>More</span></button></nav>
  {mobileMenuOpen&&<div ref={mobileMoreMenuRef} id="mobile-workspace-menu" className="shell-mobile-more" aria-label="More workspace destinations"><a onClick={follow(routeHash({kind:'projects'}),closeMobileMenu)} href={routeHash({kind:'projects'})}><FolderOpenOutlined/>Projects</a>{canManageMembers&&<a onClick={follow(routeHash({kind:'organization-members'}),closeMobileMenu)} href={routeHash({kind:'organization-members'})}><UserOutlined/>Members</a>}{projectId&&<a onClick={follow(projectHref('report'),closeMobileMenu)} className={activeView==='report'?'active':''} aria-current={activeView==='report'?'page':undefined} href={projectHref('report')}><FilePdfOutlined/>Exports</a>}{projectId&&canWrite&&<a onClick={follow(routeHash({kind:'project-run',projectId,target}),closeMobileMenu)} href={routeHash({kind:'project-run',projectId,target})}><PlayCircleOutlined/>Run analysis</a>}{settingsAllowed&&<a onClick={follow(routeHash({kind:'settings',section:'overview',projectId,target}),closeMobileMenu)} href={routeHash({kind:'settings',section:'overview',projectId,target})}><SettingOutlined/>Settings</a>}{auth?.session&&<button type="button" onClick={()=>{closeMobileMenu();signOut();}}><LogoutOutlined/>Sign out</button>}</div>}
 </div>;
}
