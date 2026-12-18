import assert from 'node:assert/strict';
import test from 'node:test';

import {projectPortfolioTool,validUpstreamUrl} from './scanner-portfolio.mjs';

const entry={
  tool_id:'fixture',tool:'Fixture',kind:'deterministic_scanner',channel:'fixture',
  license_spdx:'MIT',upstream_url:'https://example.test/tool',attribution_notice:'Fixture',state:'active',
  engine_type:'deterministic',setup_mode:'zero_config_direct',target_domain:'security_sast',
  project_scope:'universal_any_repo',usage_tier:'free_oss',project_scope_targets:[],capabilities:['repository'],
};

test('scanner portfolio projection accepts only credential-free HTTPS upstream URLs',()=>{
  assert.equal(validUpstreamUrl(entry.upstream_url),true);
  assert.equal(validUpstreamUrl('javascript:alert(1)'),false);
  assert.equal(validUpstreamUrl('https://user:secret@example.test/tool'),false);
  assert.equal(validUpstreamUrl('https:///ambiguous-host'),false);
  assert.equal(validUpstreamUrl('https://evil.com\\.good.com/tool'),false);
  assert.equal(validUpstreamUrl('https://example.test:/tool'),false);
  assert.equal(projectPortfolioTool(entry).upstream_url,entry.upstream_url);
  assert.throws(()=>projectPortfolioTool({...entry,upstream_url:'javascript:alert(1)'}),/invalid upstream_url/);
});
