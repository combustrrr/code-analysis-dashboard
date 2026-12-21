import './workspace.css';
import './responsive-workspace.css';
import './projects-light.css';
import {AppShell} from './AppShell';
import {Repositories} from './Repositories';
import {useLaunchAuth} from './useLaunchAuth';
import {applicationEndpoint} from './repositoryReports';
import {RepositoryOnboarding} from './RepositoryOnboarding';
import {OrganizationProjects} from './OrganizationProjects';

type Auth=ReturnType<typeof useLaunchAuth>;

export function ProjectsApp({viewerAuth}:{viewerAuth?:Auth}){
 const localAuth=useLaunchAuth(applicationEndpoint,!viewerAuth);const auth=viewerAuth||localAuth;
 const canOnboard=auth.session?.is_platform_admin===true||(auth.session?.organization_role?auth.session.organization_role==='org_admin':auth.session?.capabilities?.onboard===true);
 return <AppShell auth={auth}>
   <main className="workspace-home">{auth.session&&canOnboard&&<RepositoryOnboarding auth={auth}/>}{auth.session&&<OrganizationProjects auth={auth}/>}<Repositories auth={auth}/></main>
  </AppShell>;
}
