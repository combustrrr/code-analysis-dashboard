import proposalCatalog from '../config/code-analysis/proposal-tool-catalog.json' with {type:'json'};

const CATEGORIZATION_FIELDS=['engine_type','setup_mode','target_domain','project_scope','usage_tier'];
const TEXT_FIELDS=['tool_id','tool','kind','channel','license_spdx','upstream_url','attribution_notice','state','activation_requirements'];

export function validUpstreamUrl(value){
  if(typeof value!=='string')return false;
  const candidate=value.trim();
  const authority=candidate.slice('https://'.length).split(/[/?#]/,1)[0];
  if(!/^https:\/\/[^/]/i.test(candidate)||/[\\\u0000-\u0020\u007f]/.test(candidate)||authority.endsWith(':'))return false;
  try{const parsed=new URL(candidate);return parsed.protocol==='https:'&&Boolean(parsed.hostname)&&!parsed.username&&!parsed.password;}
  catch{return false;}
}

export function projectPortfolioTool(row){
  const value=Object.fromEntries(TEXT_FIELDS.filter(key=>typeof row[key]==='string').map(key=>[key,row[key]]));
  for(const key of CATEGORIZATION_FIELDS){
    const allowed=proposalCatalog.categorization_schema[key];
    if(!Array.isArray(allowed)||!allowed.includes(row[key]))throw new Error(`Scanner portfolio ${row.tool_id||'entry'} has invalid ${key}.`);
    value[key]=row[key];
  }
  if(!validUpstreamUrl(value.upstream_url))throw new Error(`Scanner portfolio ${row.tool_id||'entry'} has an invalid upstream_url.`);
  value.project_scope_targets=Array.isArray(row.project_scope_targets)?row.project_scope_targets.filter(item=>typeof item==='string'):[];
  value.capabilities=Array.isArray(row.capabilities)?row.capabilities.filter(item=>typeof item==='string'):[];
  return value;
}

const proposals=proposalCatalog.portfolio.map(projectPortfolioTool);
const platform=(proposalCatalog.platform_tools||[]).map(projectPortfolioTool);
const ids=new Set();
for(const row of [...proposals,...platform]){
  if(!/^[a-z0-9][a-z0-9_.-]{0,127}$/.test(row.tool_id||'')||ids.has(row.tool_id))throw new Error('Scanner portfolio tool identities must be unique and bounded.');
  ids.add(row.tool_id);
}

export const SCANNER_PORTFOLIO=Object.freeze({
  schema_version:'scanner-portfolio-v1',
  catalog_version:proposalCatalog.catalog_version,
  proposal_count:proposals.length,
  platform_count:platform.length,
  tools:Object.freeze([...proposals,...platform].map(Object.freeze)),
});

export function portfolioTool(toolId){return SCANNER_PORTFOLIO.tools.find(row=>row.tool_id===toolId);}
