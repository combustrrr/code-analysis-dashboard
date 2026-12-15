import {decodeAuthError,decodeBootstrap,type AuthBootstrap,type AuthError} from './authContract';

const AUTH_REQUEST_TIMEOUT_MS=12_000;
const bootstrapRequests=new Map<string,Promise<AuthBootstrap>>();

export function validBootstrapEndpoint(endpoint?:string){
  try{const value=new URL(endpoint||'');return value.protocol==='https:'&&value.pathname==='/'&&!value.search&&!value.hash&&!value.username&&!value.password?value.origin:undefined;}
  catch{return undefined;}
}

export async function authFetch(input:RequestInfo|URL,init:RequestInit={}){
  const controller=new AbortController(),timer=window.setTimeout(()=>controller.abort(),AUTH_REQUEST_TIMEOUT_MS);
  try{return await fetch(input,{...init,signal:controller.signal});}
  catch(reason){
    if(controller.signal.aborted)throw Object.assign(new Error('The access check took too long. Retry to continue.'),{authError:{code:'AUTH_TIMEOUT',message:'The access check took too long. Retry to continue.',recoverable:true,action:'RETRY' as const}});
    throw reason;
  }finally{window.clearTimeout(timer);}
}

async function legacyBootstrapFor(origin:string,handle:string,legacyLogin=''){
  const headers={Authorization:`Bearer ${handle}`},[sessionResponse,registryResponse]=await Promise.all([authFetch(`${origin}/api/session`,{cache:'no-store',credentials:'omit',headers}),authFetch(`${origin}/api/projects`,{cache:'no-store',credentials:'omit',headers})]),sessionValue=await sessionResponse.json().catch(()=>({})) as {login?:string;user_id?:number;role?:'read'|'write'|'admin';capabilities?:{read:boolean;write:boolean;admin:boolean}},registryValue=await registryResponse.json().catch(()=>({}));
  if(!sessionResponse.ok)throw Object.assign(new Error(),{authError:decodeAuthError(sessionValue,sessionResponse.status)});if(!registryResponse.ok)throw Object.assign(new Error(),{authError:decodeAuthError(registryValue,registryResponse.status)});
  return decodeBootstrap({schema_version:'auth-bootstrap-v1',session:{handle,login:sessionValue.login||legacyLogin,user_id:sessionValue.user_id??0,role:sessionValue.role||'read',capabilities:sessionValue.capabilities||{read:true,write:false,admin:false},verified_at:new Date().toISOString()},registry:registryValue});
}

async function requestBootstrap(origin:string,handle:string,legacyLogin=''){
  const headers={Authorization:`Bearer ${handle}`},response=await authFetch(`${origin}/api/bootstrap`,{cache:'no-store',credentials:'omit',headers}),value:unknown=await response.json().catch(()=>({}));
  if(response.ok)return decodeBootstrap(value);
  if(response.status!==404)throw Object.assign(new Error(),{authError:decodeAuthError(value,response.status)});
  return legacyBootstrapFor(origin,handle,legacyLogin);
}

export function preloadAuthenticatedBootstrap(endpoint:string,handle:string){
  const origin=validBootstrapEndpoint(endpoint);
  if(!origin||!/^[A-Za-z0-9_-]{43}$/.test(handle))return undefined;
  const key=`${origin}\u0000${handle}`;
  let request=bootstrapRequests.get(key);
  if(!request){
    request=requestBootstrap(origin,handle).catch(reason=>{bootstrapRequests.delete(key);throw reason;});
    bootstrapRequests.set(key,request);
    if(bootstrapRequests.size>2)bootstrapRequests.delete(bootstrapRequests.keys().next().value!);
  }
  return request;
}

export function bootstrapFor(origin:string,handle:string,legacyLogin=''){
  return preloadAuthenticatedBootstrap(origin,handle)||requestBootstrap(origin,handle,legacyLogin);
}

export function clearBootstrapPrefetch(handle?:string){
  for(const key of bootstrapRequests.keys())if(!handle||key.endsWith(`\u0000${handle}`))bootstrapRequests.delete(key);
}

export type {AuthError};
