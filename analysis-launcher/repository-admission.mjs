const SHA=/^[a-f0-9]{40}$/i,DIGEST=/^[a-f0-9]{64}$/;
const NAME=/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const lexical=(left,right)=>String(left).localeCompare(String(right),'en');
const stable=value=>Array.isArray(value)?`[${value.map(stable).join(',')}]`:value&&typeof value==='object'?`{${Object.keys(value).sort(lexical).map(key=>`${JSON.stringify(key)}:${stable(value[key])}`).join(',')}}`:JSON.stringify(value);
export const admissionScopeKey=async(installationId,repositoryId)=>sha256([installationId,repositoryId]);
export const admissionTenantId=(installationId,repositoryId)=>`ghapp-${installationId}-${repositoryId}`;
export async function sha256(value){return[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(typeof value==='string'?value:stable(value))))].map(byte=>byte.toString(16).padStart(2,'0')).join('');}

export function admissionStoreKey(installationId,repositoryId){
 if(!Number.isSafeInteger(installationId)||installationId<=0||!Number.isSafeInteger(repositoryId)||repositoryId<=0)throw new TypeError('Invalid repository admission scope');
 return`repository:${installationId}:${repositoryId}`;
}

export async function createAdmission({installation,repository,actor,policy,profile,setup,generation=1}){
 const scope_key=await admissionScopeKey(installation.id,repository.id),tenant_id=admissionTenantId(installation.id,repository.id),at=new Date().toISOString();
 const mode=['advisory','enforcing'].includes(setup?.pr_diff_ratchet_mode)?setup.pr_diff_ratchet_mode:'off',base={schema_version:'repository-admission-v1',status:'active',scope_key,tenant_id,installation_id:installation.id,installation_account_id:installation.account.id,installation_account:installation.account.login,repository_id:repository.id,repository:repository.full_name,repository_private:repository.private===true,default_branch:repository.default_branch,generation,policy_revision:Number(policy.revision||0),pr_diff_ratchet_mode:mode,profile_digest:profile.digest,setup_receipt_digest:await sha256(setup),admitted_at:at,admitted_by:{id:actor.id,login:actor.login},revoked_at:null,revoked_by:null,revocation_reason:null};
 return{...base,digest:await sha256(base)};
}

export async function revokeAdmission(current,actor,reason='Repository access was revoked by an administrator.'){
 const base={...current,status:'revoked',generation:Number(current.generation||0)+1,revoked_at:new Date().toISOString(),revoked_by:{id:actor.id,login:actor.login},revocation_reason:String(reason).slice(0,500)};delete base.digest;
 return{...base,digest:await sha256(base)};
}

export async function createTombstone(current,actor){
 const base={schema_version:'repository-tombstone-v1',status:'deleted',scope_key:current.scope_key,tenant_id:current.tenant_id,installation_id:current.installation_id,repository_id:current.repository_id,generation:Number(current.generation||0)+1,deleted_at:new Date().toISOString(),deleted_by:{id:actor.id,login:actor.login}};
 return{...base,digest:await sha256(base)};
}

export function validAdmission(value,{active=false}={}){
 if(!value||value.schema_version!=='repository-admission-v1'||!['active','revoked'].includes(value.status)||active&&value.status!=='active'||!DIGEST.test(value.scope_key||'')||!DIGEST.test(value.digest||'')||!/^ghapp-[1-9][0-9]*-[1-9][0-9]*$/.test(value.tenant_id||'')||!Number.isSafeInteger(value.installation_id)||value.installation_id<=0||!Number.isSafeInteger(value.repository_id)||value.repository_id<=0||!NAME.test(value.repository||'')||typeof value.default_branch!=='string'||!value.default_branch||value.default_branch.length>255||/\p{Cc}/u.test(value.default_branch)||!Number.isSafeInteger(value.generation)||value.generation<=0||!['off','advisory','enforcing',undefined].includes(value.pr_diff_ratchet_mode)||!DIGEST.test(value.profile_digest||'')||!DIGEST.test(value.setup_receipt_digest||''))return false;
 return true;
}

export async function verifyAdmission(value,{active=false}={}){
 if(!validAdmission(value,{active}))return false;
 const expectedScope=await admissionScopeKey(value.installation_id,value.repository_id),base={...value};delete base.digest;
 return value.scope_key===expectedScope&&value.tenant_id===admissionTenantId(value.installation_id,value.repository_id)&&value.digest===await sha256(base);
}

export function validateTargetSelection(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>!['kind','ref'].includes(key))||!['default','branch','pr','commit'].includes(value.kind))return null;
 if(value.kind==='default')return value.ref===undefined||value.ref===''?{kind:'default',ref:''}:null;
 if(typeof value.ref!=='string'||!value.ref||value.ref.length>255||/[\u0000-\u001f\u007f]/.test(value.ref))return null;
 if(value.kind==='commit'&&!SHA.test(value.ref)||value.kind==='pr'&&!/^[1-9][0-9]*$/.test(value.ref))return null;
 return{kind:value.kind,ref:value.kind==='commit'?value.ref.toLowerCase():value.ref};
}

export function publicAdmission(value){
 if(!value)return null;
 return Object.fromEntries(Object.entries(value).filter(([key])=>!['setup_receipt_digest'].includes(key)));
}
