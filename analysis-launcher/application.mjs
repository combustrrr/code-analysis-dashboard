export {detectedProfile, validatePortableProfile} from './profile-policy.mjs';
import {onboardingApi} from './onboarding-api.mjs';
import {admissionApi} from './admission-api.mjs';
import {repositoryApi} from './repository-api.mjs';

export async function applicationApi(request,env,session,helpers,executionContext){
  return await onboardingApi(request,env,session,helpers,executionContext)||await admissionApi(request,env,session,helpers,executionContext)||await repositoryApi(request,env,session,helpers,executionContext);
}
