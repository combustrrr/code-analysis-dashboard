import {resolveScannerPolicy} from './scanner-policy.mjs';
import {isDefaultScanner} from './scanner-defaults.mjs';
import {SCANNER_PORTFOLIO} from './scanner-portfolio.mjs';
import {SCANNER_GROUPS} from './target-registry.mjs';

const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);

async function sha256(value) {
  const bytes=new TextEncoder().encode(value);
  const digest=await crypto.subtle.digest('SHA-256',bytes);
  return [...new Uint8Array(digest)].map(byte=>byte.toString(16).padStart(2,'0')).join('');
}

export async function resolveOperatorPolicy(input) {
  if(!object(input)||!Array.isArray(input.channels)||input.channels.length>256||
      input.channels.some(row=>!object(row)||typeof row.id!=='string')){
    throw new TypeError('Operator policy input is invalid or oversized.');
  }
  const channels=input.channels.map(row=>({
    ...row,
    default_selected:row.selectable===true&&row.default_selected!==false&&isDefaultScanner(row.id),
  }));
  for(const group of SCANNER_GROUPS){
    const members=channels.filter(row=>group.includes(row.id));
    if(members.some(row=>row.selectable)&&!members.every(row=>row.selectable)){
      for(const member of members){
        member.selectable=false;
        member.default_selected=false;
        if(member.status==='READY'){
          member.status='SETUP_REQUIRED';
          member.reason='Every channel in this shared producer lane must be selectable.';
        }
      }
    }
  }
  return resolveScannerPolicy({
    text:input.policy_text,
    present:input.policy_present===true,
    channels,
    portfolio:SCANNER_PORTFOLIO,
    mandatory_channels:Array.isArray(input.mandatory_channels)?input.mandatory_channels:[],
    groups:SCANNER_GROUPS,
    organization:{
      revision:0,
      private_repo_usage_tiers:['free_oss','copyleft','public_oss_only','commercial_or_byok'],
      ai_default_enabled:true,
    },
    repository_private:input.repository_private===true,
    sha256,
  });
}
