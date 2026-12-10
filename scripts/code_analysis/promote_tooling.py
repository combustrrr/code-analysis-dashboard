"""Promote validated default-branch tooling through a protected, narrowly scoped PR."""
import base64
import json
import os
import re
import subprocess
from pathlib import Path

from scripts.code_analysis import github_service as github
from scripts.code_analysis.executable_surface import identity, relevant
from scripts.code_analysis.portfolio_audit import build as build_portfolio_audit
from scripts.code_analysis.process_access import required_executable
from scripts.code_analysis.scanner_catalog import identity as scanner_catalog_identity

PROJECTS_FILE='.github/code-analysis/projects.json'
AUDIT_JSON='docs/current/portfolio-gap-audit.json'
AUDIT_MD='docs/current/PORTFOLIO_GAP_AUDIT.md'
FILES=(PROJECTS_FILE,AUDIT_JSON,AUDIT_MD)
PREFIX='tooling-rollout/'

def replacement(files,candidate,workflow_definition,scanner_catalog):
    if not re.fullmatch('[a-f0-9]{40}',candidate):raise ValueError('Immutable tooling required')
    old=json.loads(files[PROJECTS_FILE])['tooling_sha']
    if not re.fullmatch('[a-f0-9]{40}',old):raise ValueError('Invalid previous tooling')
    document=json.loads(files[PROJECTS_FILE])
    document['tooling_sha']=candidate
    document['workflow_definition']=workflow_definition
    document['scanner_catalog']=scanner_catalog
    channels=sorted(scanner_catalog['baseline_channels']+scanner_catalog['extension_channels'])
    for project in document['projects']:
        project['enabled_scanners']=channels
    audit,_,markdown=build_portfolio_audit(projects_document=document)
    result={
        PROJECTS_FILE:json.dumps(document,indent=2)+"\n",
        AUDIT_JSON:json.dumps(audit,indent=2,ensure_ascii=False)+"\n",
        AUDIT_MD:markdown,
    }
    if old not in files[PROJECTS_FILE]:raise ValueError('Managed wrappers disagree with approved tooling')
    return result

def contents(repo,ref):
    return {p:base64.b64decode(github.api_object(f'repos/{repo}/contents/{p}?ref={ref}')['content']).decode('utf-8') for p in FILES}

def api_repo(repo,path,body=None,method=None):
    return github.api_object(f'repos/{repo}/{path}',body,method=method) if method else github.api_object(f'repos/{repo}/{path}',body)

def main():
    repo=os.environ['GITHUB_REPOSITORY'];candidate=os.environ['GITHUB_SHA']
    api=lambda path,body=None,method=None:api_repo(repo,path,body,method)
    meta=github.api_object('repos/'+repo);branch=meta['default_branch']
    current=api('git/ref/heads/'+branch)['object']['sha']
    if current!=candidate:
        print('Default branch advanced; next reconciliation will validate the new revision.');return
    files=contents(repo,current);configured=json.loads(files[FILES[0]]);old=configured['tooling_sha']
    workflow_definition=identity(Path.cwd(), current, ref=current)
    scanner_catalog=scanner_catalog_identity(Path.cwd(),ref=current)
    git = required_executable('git')
    changed=subprocess.check_output([git,'diff','--name-only',old,current],text=True).splitlines()
    configured_definition=configured.get('workflow_definition') or {}
    definition_current=(configured_definition.get('digest')==workflow_definition['digest']
                        and configured_definition.get('workflows')==workflow_definition['workflows'])
    catalog_current=configured.get('scanner_catalog')==scanner_catalog
    configured_channels=sorted(scanner_catalog['baseline_channels']+scanner_catalog['extension_channels'])
    membership_current=all(project.get('enabled_scanners')==configured_channels
                           for project in configured['projects'])
    if not any(relevant(p) for p in changed) and definition_current and catalog_current and membership_current:
        print('Active tooling already contains the current scanner implementation.');return
    pulls=github.pages(f'repos/{repo}/pulls?state=open')
    pending=[p for p in pulls if p['head']['ref'].startswith(PREFIX) and p['head']['repo'] and p['head']['repo']['full_name']==repo]
    if pending:
        pr=pending[0];head=pr['head']['sha'];pin=pr['head']['ref'][len(PREFIX):]
        if not re.fullmatch('[a-f0-9]{40}',pin):raise ValueError('Unrecognized rollout branch')
        # The candidate must remain an ancestor of the trusted default branch.
        subprocess.run([git,'merge-base','--is-ancestor',pin,current],check=True)
        actual=contents(repo,head);expected=replacement(files,pin,workflow_definition,scanner_catalog)
        changed_files=github.pages(f'repos/{repo}/pulls/{pr["number"]}/files')
        if {p['filename'] for p in changed_files}!=set(FILES) or actual!=expected:
            raise ValueError('Rollout no longer matches exact managed files; review required')
        detail=api(f'pulls/{pr["number"]}')
        comparison=api(f'compare/{current}...{head}')
        if comparison.get('behind_by',0)>0 or detail.get('mergeable_state')=='behind':
            api(f'pulls/{pr["number"]}/update-branch',{'expected_head_sha':head},'PUT')
            print('Updated rollout branch; fresh checks required.');return
        checks=github.pages(f'repos/{repo}/commits/{head}/check-runs','check_runs')
        passed=any(c['name']=='Scanner compatibility' and c.get('app',{}).get('slug')=='github-actions' and c['head_sha']==head and c['conclusion']=='success' for c in checks)
        if not passed:
            print('Rollout PR awaits exact-head Scanner compatibility.');return
        if detail.get('mergeable_state')!='clean':
            print('Rollout is waiting for remaining branch-protection checks.');return
        result=api(f'pulls/{pr["number"]}/merge',{'sha':head,'merge_method':'squash'},'PUT')
        if not result.get('merged'):raise ValueError('Protected rollout merge was not accepted')
        print('Promoted validated tooling:',pin)
        return
    changed=replacement(files,current,workflow_definition,scanner_catalog)
    tree=api('git/commits/'+current)['tree']['sha']
    newtree=api('git/trees',{'base_tree':tree,'tree':[{'path':p,'mode':'100644','type':'blob','content':v} for p,v in changed.items()]})
    commit=api('git/commits',{'message':'Promote validated scanner tooling '+current[:12],'tree':newtree['sha'],'parents':[current]})
    ref=PREFIX+current
    api('git/refs',{'ref':'refs/heads/'+ref,'sha':commit['sha']})
    pr=api('pulls',{'title':'Promote validated scanner tooling '+current[:12],'head':ref,'base':branch,'body':'Update only managed execution tooling pins to '+current+'. Default-branch scanner tests and canaries passed before proposing this change. Automatic adoption requires exact-head Scanner compatibility and all branch protections.'})
    print('Created protected tooling rollout:',pr['html_url'])

if __name__=='__main__':main()
