import {useState} from 'react';
import {AppShell} from './AppShell';
import {Repositories} from './Repositories';
import {useLaunchAuth} from './useLaunchAuth';
import {applicationEndpoint} from './repositoryReports';
import {RepositoryOnboarding} from './RepositoryOnboarding';
import {useOrganizationProjects} from './OrganizationProjects';

type Auth=ReturnType<typeof useLaunchAuth>;

export function ProjectsApp({viewerAuth}:{viewerAuth?:Auth}){
 const localAuth=useLaunchAuth(applicationEndpoint,!viewerAuth);const auth=viewerAuth||localAuth;
 const [revision,setRevision]=useState(0);
 const admitted=useOrganizationProjects(auth,revision);
 const refresh=()=>setRevision(value=>value+1);
 const role=auth.session?.organization_role;
 const canLaunch=auth.session?.is_platform_admin===true||role==='org_admin'||role==='developer';
 const canOnboard=auth.session?.is_platform_admin===true||(auth.session?.organization_role?auth.session.organization_role==='org_admin':auth.session?.capabilities?.onboard===true);
 return <AppShell auth={auth}>
   <main className="workspace-home"><Repositories auth={auth} admitted={admitted} top={auth.session&&canOnboard?<RepositoryOnboarding auth={auth} onClose={refresh}/>:undefined} analyze={canLaunch?project=><RepositoryOnboarding auth={auth} target={{installationId:project.installation_id,repositoryId:Number(project.id),repository:project.repository}}/>:undefined}/></main>
  </AppShell>;
}
