const json=(value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store'}});
const KEY='state';

const empty=()=>({schema_version:'onboarding-store-v1',policy:null,setup:null});

export class OnboardingStore{
  constructor(state){this.state=state;}
  async fetch(request){
    if(request.method!=='POST')return json({error:'not_found'},404);
    let body;try{body=await request.json();}catch{return json({error:'invalid_request'},400);}
    const path=new URL(request.url).pathname;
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
      return json({error:'not_found'},404);
    });
  }
}
