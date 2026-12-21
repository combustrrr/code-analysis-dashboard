const json=(value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store'}});
const KEY='state';

const empty=()=>({schema_version:'onboarding-store-v2',policy:null,setup:null,admission:null,tombstone:null});

export class OnboardingStore{
  constructor(state){this.state=state;}
  async fetch(request){
    if(request.method!=='POST')return json({error:'not_found'},404);
    let body;try{body=await request.json();}catch{return json({error:'invalid_request'},400);}
    const path=new URL(request.url).pathname;
    if(path==='/operator-reset'){
      if(body?.confirm!=='DELETE_ALL_ONBOARDING_DATA')return json({error:'confirmation_required'},400);
      await this.state.storage.deleteAll();
      await this.state.storage.deleteAlarm();
      return json({ok:true,deleted:true});
    }
    return this.state.storage.transaction(async storage=>{
      const current=(await storage.get(KEY))||empty();
      if(path==='/policy/get')return json({policy:current.policy});
      if(path==='/policy/set'){
        if(!body?.policy||body.policy.schema_version!=='organization-onboarding-policy-v1')return json({error:'invalid_request'},400);
        const next={...current,policy:body.policy};await storage.put(KEY,next);return json({policy:next.policy},201);
      }
      if(path==='/setup/get')return json({setup:current.setup});
      if(path==='/setup/put'){
        if(!body?.setup||body.setup.schema_version!=='setup-pr-receipt-v1')return json({error:'invalid_request'},400);
        const next={...current,setup:body.setup};await storage.put(KEY,next);return json({setup:next.setup},201);
      }
      if(path==='/setup/delete'){
        const next={...current,setup:null};await storage.put(KEY,next);return json({deleted:true});
      }
      if(path==='/admission/get')return json({admission:current.admission,tombstone:current.tombstone});
      if(path==='/admission/put'){
        if(!body?.admission||body.admission.schema_version!=='repository-admission-v1'||body.admission.status!=='active')return json({error:'invalid_request'},400);
        const next={...current,admission:body.admission,tombstone:null};await storage.put(KEY,next);return json({admission:next.admission},201);
      }
      if(path==='/admission/revoke'){
        if(!body?.admission||body.admission.schema_version!=='repository-admission-v1'||body.admission.status!=='revoked')return json({error:'invalid_request'},400);
        const next={...current,admission:body.admission};await storage.put(KEY,next);return json({admission:next.admission});
      }
      if(path==='/admission/delete'){
        if(!body?.tombstone||body.tombstone.schema_version!=='repository-tombstone-v1'||body.tombstone.status!=='deleted')return json({error:'invalid_request'},400);
        const next={...empty(),tombstone:body.tombstone};await storage.put(KEY,next);return json({tombstone:next.tombstone});
      }
      return json({error:'not_found'},404);
    });
  }
}
