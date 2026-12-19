"""Serialized repository-local scheduler and current Release publisher."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
from copy import deepcopy
from pathlib import Path
from urllib.parse import quote

from scripts.code_analysis import github_service as github
from scripts.code_analysis import release_manifest
from scripts.code_analysis.applicability import GROUPS as SCANNER_GROUPS
from scripts.code_analysis.audit_bundle import build_audit_bundle
from scripts.code_analysis.finding_trust import (
    FindingTrustError,
    bounded_observation_evidence_refs,
    effective_state,
    evaluation_time,
    historical_incomplete_trust,
    trust_for_read,
    validate_trust,
)
from scripts.code_analysis.hosted import accept, analysis_key, now, reconcile
from scripts.code_analysis.project_overview import build_project_overview
from scripts.code_analysis.pr_diff_ratchet import build_ratchet, exit_code as ratchet_exit_code
from scripts.code_analysis.projects import service_config, validate
from scripts.code_analysis.queue_contract import scanner_target
from scripts.code_analysis.report_assets import shard, verify_asset
from scripts.code_analysis.status_contract import (
    is_complete,
    is_not_run,
    is_replacement_eligible,
    is_report_incomplete,
    is_reusable,
)
from scripts.code_analysis.workspace_documents import build_workspace_documents

WORKFLOW = '.github/workflows/code-analysis-coordinator.yml'
GENERATED_WORKFLOW = '.github/workflows/11-source-analysis.yml'


def build_pr_diff_documents(config, index, report, documents, row):
    """Build exact PR diff evidence without treating a missing baseline as clean."""
    ratchet = ((((report.get('analysis_plan') or {}).get('policy') or {}).get('overrides') or {})
               .get('pr_diff_ratchet') or {})
    context = report.get('pr_context') or row.get('pr_context')
    if ratchet.get('enabled') is not True or not isinstance(context, dict):
        return None
    baseline_key = index.get('preferred_scan_key')
    baseline_findings = None
    if (isinstance(baseline_key, str) and re.fullmatch(r'[0-9a-f]{64}', baseline_key)
            and baseline_key != (report.get('scan_identity') or {}).get('key')):
        baseline_manifest = release_manifest.read(config, f'analysis-scans/{baseline_key}/manifest')
        baseline_identity = baseline_manifest.get('scan_identity') or {}
        baseline_targets = baseline_manifest.get('targets')
        if (baseline_identity.get('repo_id') == (report.get('scan_identity') or {}).get('repo_id')
                and baseline_identity.get('pr_number') == 0
                and baseline_identity.get('branch_name') == index.get('preferred_branch')
                and baseline_manifest.get('tooling_sha') == report.get('tooling_sha')
                and isinstance(baseline_targets, list) and len(baseline_targets) == 1):
            try:
                baseline_findings = load_report_documents(config, baseline_targets[0]).get('findings.json')
                if not isinstance(baseline_findings, list):
                    baseline_key = None
            except (ValueError, RuntimeError):
                baseline_key = None
        else:
            baseline_key = None
    scan_identity = report.get('scan_identity') or {}
    identity = {
        'repo_id': scan_identity.get('repo_id'),
        'repository': report.get('source_repository') or row.get('repository'),
        'branch_name': scan_identity.get('branch_name'),
        'pr_number': scan_identity.get('pr_number'),
        'head_sha': scan_identity.get('head_sha'),
        'base_sha': context.get('base_sha'),
        'scan_key': scan_identity.get('key'),
        'tooling_sha': report.get('tooling_sha'),
        'profile_digest': report.get('profile_digest'),
        'policy_digest': (((report.get('analysis_plan') or {}).get('policy') or {})
                          .get('source') or {}).get('digest'),
        'workflow_run_id': int(row.get('scan_run_id') or 0),
        'workflow_run_attempt': int(row.get('run_attempt') or 0),
    }
    document, sarif = build_ratchet(
        current_findings=documents.get('findings.json', []), baseline_findings=baseline_findings,
        identity=identity, mode=ratchet.get('mode', 'advisory'),
        severity_threshold=ratchet.get('severity_threshold', 'high'),
        exclude_paths=ratchet.get('exclude_paths', []), baseline_scan_key=baseline_key,
        report_complete=(report.get('status') in {'current', 'complete'}
                         and (report.get('publication_gate') or {}).get('satisfied') is True),
        exact_source=(report.get('analyzed_sha') == identity['head_sha']),
        provenance_complete=bool(report.get('tooling_sha') and identity['profile_digest']
                                 and identity['policy_digest']
                                 and identity['workflow_run_id'] and identity['workflow_run_attempt']),
        evaluated_at=str(report.get('report_generation_timestamp') or report.get('generated_at') or ''),
    )
    documents['pr-diff-ratchet.json'] = document
    documents['pr-diff-ratchet-sarif.json'] = sarif
    report['pr_diff_ratchet'] = {key: document[key] for key in (
        'schema_version', 'baseline_scan_key', 'evidence_state', 'evaluated_at', 'mode',
        'severity_threshold', 'summary', 'conclusion')}
    return document


def publish_pr_diff_feedback(config, published):
    """Ask the credential-owning Worker to revalidate and publish bounded PR feedback."""
    target = next((row for row in published.get('targets', [])
                   if row.get('pr_context') and row.get('storage_scope')), None)
    if not target:
        return None
    documents = load_report_documents(config, target)
    ratchet, sarif = documents.get('pr-diff-ratchet.json'), documents.get('pr-diff-ratchet-sarif.json')
    if not isinstance(ratchet, dict) or not isinstance(sarif, dict):
        return None
    # The credential-bound Worker validates the bounded per-result gate vocabulary,
    # threshold consistency, evidence state, and exact report identity. It does not
    # independently reproduce repository review decisions.
    wire_summary = {**ratchet['summary'], 'by_severity': {
        classification: {severity: count for severity, count in counts.items()
                         if severity != 'unknown'}
        for classification, counts in ratchet['summary']['by_severity'].items()
    }}
    wire_identity = {key: value for key, value in ratchet['identity'].items()
                     if key != 'repository'}
    payload = {
        'schema_version': 'pr-diff-feedback-v1',
        'repository': published.get('source_repository'),
        'repository_id': ratchet['identity']['repo_id'],
        'admission': published.get('admission'),
        'identity': wire_identity,
        'mode': ratchet['mode'],
        # The Worker must deploy before the promoted producer because the expanded
        # exact identity and evidence-state shapes intentionally fail closed while
        # their contracts differ.
        'evidence_state': ratchet['evidence_state'],
        'severity_threshold': ratchet['severity_threshold'],
        'summary': wire_summary,
        'sarif': sarif,
    }
    try:
        raw = github.cf_api(config, '/api/internal/pr-ratchet-feedback', method='POST',
                            data=json.dumps(payload, separators=(',', ':')).encode())
    except RuntimeError as error:
        if ratchet.get('mode') == 'advisory':
            return {'ratchet': ratchet, 'feedback': {
                'schema_version': 'pr-diff-feedback-result-v1', 'status': 'unavailable',
                'reason': str(error)[:500],
            }}
        raise
    result = json.loads(raw)
    if result.get('schema_version') != 'pr-diff-feedback-result-v1':
        raise RuntimeError('Worker did not confirm bounded PR feedback publication')
    return {'ratchet': ratchet, 'feedback': result}


def project_profile_digest(project):
    profile = {'enabled_scanners':sorted(project.get('enabled_scanners', [])),
               'deferred_channels':project.get('deferred_channels', {}),
               'native_feedback_enabled':False,
               'profile':project.get('profile', {})}
    return hashlib.sha256(json.dumps(profile, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def owns_active_request(row, intent):
    request_id = row.get('client_request_id')
    return bool(request_id and request_id == intent.get('request_id'))


def bind_requested_analysis_key(row, tooling_sha, config):
    """Bind an analysis key only after a durable request supplies scan identity."""
    if not (row.get('client_request_id') or row.get('request_id')):
        # Discovery is inventory, not authorization to execute. In particular,
        # never infer a canonical identity for an unrequested branch or PR.
        row.pop('analysis_key', None)
        return False
    key = analysis_key(row, tooling_sha, config)
    if row.get('analysis_key') != key:
        row.update(analysis_key=key, status='queued')
        row.pop('request_id', None)
        row.pop('scan_run_id', None)
    return True


def terminal_queue_request(state, published, request_id):
    """Recover a terminal queue owner even when inventory dropped its target row."""
    active = next((row for row in state.get('targets', [])
                   if row.get('client_request_id') == request_id), None)
    if active and active.get('status') in {'collected', 'cached'}:
        return active
    receipt = next((row for row in state.get('requests', [])
                    if row.get('request_id') == request_id), {})
    published_runs = [*published.get('targets', []), *published.get('recent_runs', [])]
    recent = next((run for run in published_runs
                   if (run.get('client_request_id') or run.get('request_id')) == request_id
                   and run.get('scan_run_id') and run.get('run_attempt')
                   and (not receipt.get('scan_run_id') or run.get('scan_run_id') == receipt.get('scan_run_id'))
                   and (not receipt.get('run_attempt') or run.get('run_attempt') == receipt.get('run_attempt'))), None)
    if not recent:
        return None
    return {**receipt, **recent, 'client_request_id': request_id,
            'status': 'collected',
            'execution_channels': receipt.get('execution_channels', recent.get('execution_channels', [])),
            'remaining_channels': receipt.get('remaining_channels', recent.get('remaining_channels', []))}


def channel_execution_plan(requested, cached_channels, run_again=False):
    cached={value.get('channel'):value for value in cached_channels}
    reused=[] if run_again else [channel for channel in requested if is_reusable(cached.get(channel,{}).get('status'))]
    execution=[channel for channel in requested if channel not in reused]
    for group in SCANNER_GROUPS.values():
        members=set(group).intersection(requested)
        if members and members.intersection(execution):
            reused=[channel for channel in reused if channel not in members]
            execution=[channel for channel in requested if channel not in reused]
    return execution,reused


def queue_attempt_execution_plan(requested, cached_channels, claimed_channels, run_again=False,
                                 same_request_evidence=False):
    """Bind one queue attempt to its claim and require evidence for prior channels."""
    _planned, reusable = channel_execution_plan(
        requested, cached_channels, run_again and not same_request_evidence
    )
    prior_channels = [channel for channel in requested if channel not in claimed_channels]
    if not set(prior_channels) <= set(reusable):
        raise ValueError('Partial queue claim lacks prior canonical publication evidence')
    return list(claimed_channels), prior_channels


def channel_lanes(channels):
    lanes=[]
    seen=set()
    for channel in channels:
        if channel in seen:
            continue
        group=next((list(values) for values in SCANNER_GROUPS.values() if channel in values),[channel])
        lane=[value for value in channels if value in group]
        lanes.append(lane)
        seen.update(lane)
    return lanes


def concurrent_execution_channels(channels):
    """Flatten trusted shared-producer groups into one concurrent workflow dispatch."""
    return [channel for lane in channel_lanes(channels) for channel in lane]


def has_completed_selected_channel(channel_rows, selected_channels):
    """Require retained completion evidence before a selected run may publish."""
    return any(is_complete(channel_rows.get(channel, {}).get('status'))
               for channel in selected_channels)


def producer_dispatch_id(request_id, channels):
    suffix=hashlib.sha256((request_id+':'+','.join(channels)).encode()).hexdigest()[:16]
    return request_id[:8]+'-'+suffix


def queued_selection(intent):
    """Return the canonical repository-qualified selection from a queued request."""
    if intent.get('schema_version') != 'analysis-request-v6':
        raise ValueError('Unsupported queued request schema')
    selection = intent.get('resolved_selection')
    if not isinstance(selection, dict):
        raise TypeError('Queued request selection is invalid')
    pr_context=intent.get('pr_context')
    expected_repository=pr_context.get('head_repository') if isinstance(pr_context,dict) else intent.get('source_repository')
    expected_repository_id=pr_context.get('head_repository_id') if isinstance(pr_context,dict) else intent.get('source_repository_id')
    if (selection.get('kind') != 'commit' or selection.get('ref') != intent.get('source_sha')
            or intent.get('target_sha') != intent.get('source_sha')
            or selection.get('repository') != expected_repository or selection.get('repository_id') != expected_repository_id
            or not isinstance(intent.get('requested_channels'), list)
            or not intent.get('requested_channels')):
        raise ValueError('Pinned request envelope is invalid')
    return json.dumps(selection)


def queued_target(intent, execution_channels=None):
    """Rebuild the canonical target while the checkout stays pinned separately."""
    claim = {
        'intent': intent,
        'workflow_provenance': intent.get('workflow_provenance'),
    }
    if execution_channels is not None:
        claim['claimed_channels'] = execution_channels
    return scanner_target(claim)


def load_projects(repository):
    repo = github.api_object('repos/' + repository)
    blob = github.api_object(f"repos/{repository}/contents/.github/code-analysis/projects.json?ref={quote(repo['default_branch'], safe='')}")
    document = validate(json.loads(base64.b64decode(blob['content'])))
    if repo['id'] != document['execution_repository']['id']:
        raise ValueError('Execution repository identity changed')
    revision = github.api_object(f"repos/{repository}/commits/{quote(repo['default_branch'], safe='')}")['sha']
    return repo, document, revision


def recover_expired_evidence(config, row):
    """Retry only conclusively absent/expired completed-run evidence, at most twice."""
    if row.get('evidence_retries', 0) >= 2:
        return False
    expected = github.hosted_report_artifact(row, row['scan_run_id'], row['run_attempt'])
    artifacts = github.pages(f"repos/{config['analysis_repository']}/actions/runs/{row['scan_run_id']}/artifacts", 'artifacts')
    usable = [a for a in artifacts if a['name'] == expected and not a.get('expired')]
    if usable:
        return False
    row['evidence_retries'] = row.get('evidence_retries', 0) + 1
    row['previous_producer'] = {'run_id':row.pop('scan_run_id'), 'attempt':row.pop('run_attempt')}
    row.pop('request_id', None)
    row.update(status='queued', recovery_reason='Completed producer evidence expired or is missing; bounded replacement queued')
    return True


def recover_completed_producer_run(config, row, runs):
    """Recover a completed producer whose dispatch receipt was lost.

    GitHub can accept a workflow dispatch while the state-release write is
    being retried.  In that window the producer still creates a durable,
    exact-named report artifact, but the next reconciliation has no
    ``scan_run_id`` to follow.  Match only completed source-workflow runs for
    the exact execution SHA and require the canonical report artifact before
    associating one with the target.
    """
    execution_sha = row.get('execution_sha')
    if not execution_sha or row.get('request_id') is None:
        return None
    candidates = sorted(
        (run for run in runs
         if run.get('status') == 'completed'
         and run.get('path') in {WORKFLOW,GENERATED_WORKFLOW}
         and (not row.get('dispatch_id') or run.get('display_title') == 'Source analysis ' + row['dispatch_id'])
         and run.get('head_sha') == execution_sha),
        key=lambda run: (run.get('created_at', ''), run.get('id', 0)),
        reverse=True,
    )
    for run in candidates:
        attempt = run.get('run_attempt', 1)
        expected = github.hosted_report_artifact(row, run['id'], attempt)
        artifacts = github.pages(
            f"repos/{config['analysis_repository']}/actions/runs/{run['id']}/artifacts",
            'artifacts',
        )
        if any(a.get('name') == expected and not a.get('expired') for a in artifacts):
            return run
    return None


def load_report_documents(config, entry):
    documents = {}
    storage_scope = entry.get('storage_scope')
    if not isinstance(storage_scope, str) or not re.fullmatch(r'analysis-scans/[0-9a-f]{64}', storage_scope):
        raise ValueError('Scan report storage scope is unavailable')
    for name, metadata in entry.get('assets', {}).items():
        content = github.read_storage(config, 'report', f"{storage_scope}/{name}")
        documents.update(verify_asset(name, content, metadata))
    return documents


def merge_channel_documents(previous, incoming, selected_channels):
    """Replace successful selected lanes while retaining healthy sibling evidence."""
    old_snapshot = previous.get('snapshot.json')
    new_snapshot = incoming.get('snapshot.json')
    old_report = previous.get('report.json', {})
    new_report = incoming.get('report.json', {})
    if not isinstance(old_snapshot, dict) or not isinstance(new_snapshot, dict):
        raise TypeError('Same-revision channel merge requires validated snapshot documents')
    selected = set(selected_channels)
    old_channels = {row['channel']:row for row in old_snapshot.get('analysis_channels', [])}
    new_channels = {row['channel']:row for row in new_snapshot.get('analysis_channels', [])}
    replace = {channel for channel in selected if is_replacement_eligible(new_channels.get(channel, {}).get('status'))}
    if not replace:
        raise ValueError('No selected scanner channel produced valid evidence for this revision')

    def families(snapshot, channel_rows, identities):
        observations = {row.get('observation_id'):row for row in snapshot.get('observations', [])}
        result = set()
        for identity in identities:
            row = channel_rows.get(identity, {})
            result.add(row.get('name', identity))
            result.update(observations[key].get('scanner_family') for key in row.get('observation_ids', [])
                          if key in observations and observations[key].get('scanner_family'))
        return result

    replaced_families = families(old_snapshot, old_channels, replace) | families(new_snapshot, new_channels, replace)
    old_observations = [row for row in old_snapshot.get('observations', [])
                        if row.get('scanner_family') not in replaced_families]
    new_observations = [row for row in new_snapshot.get('observations', [])
                        if row.get('scanner_family') in replaced_families]
    observations_by_id = {row['observation_id']:row for row in [*old_observations,*new_observations]}
    reused_evidence_ids = set()

    def readable_evidence(row):
        if row.get('evidence') is None:
            identity = str(row.get('stable_id') or row.get('id') or 'historical-row')
            return historical_incomplete_trust(identity, row.get('file')), False
        try:
            return deepcopy(trust_for_read(row)), True
        except FindingTrustError:
            identity = str(row.get('stable_id') or row.get('id') or 'historical-row')
            return historical_incomplete_trust(identity, row.get('file')), False

    def reconciled_evidence(base_row, current_row, merged_row):
        base, base_valid = readable_evidence(base_row)
        current, current_valid = readable_evidence(current_row) if current_row is not None else (base, base_valid)
        value = deepcopy(base if base_valid or not current_valid else current)
        support_basis = current if current_valid else value
        families = sorted(set(merged_row.get('supporting_scanner_families', []))) or ['Unknown']
        versions = set()
        for candidate, valid in ((base, base_valid), (current, current_valid)):
            if not valid:
                continue
            scanner = candidate['current_support']['scanner_identity']
            if set(scanner['scanner_families']).issubset(families):
                versions.update(scanner['scanner_versions'])
        support = support_basis['current_support']
        value['current_support'] = {
            'source_identity': deepcopy(support['source_identity']),
            'scanner_identity': {
                'scanner_families': families,
                'scanner_versions': sorted(versions),
                'tooling_sha': support['scanner_identity']['tooling_sha'],
                'profile_digest': support['scanner_identity']['profile_digest'],
            },
            'policy_identity': deepcopy(support['policy_identity']),
            'supporting_evidence_refs': bounded_observation_evidence_refs(
                merged_row.get('observation_ids', []),
                str(merged_row.get('stable_id') or merged_row.get('id') or 'historical-row')),
        }
        if current_valid and not current['gate_candidate']:
            value['gate_candidate'] = False
            value['gate_reasons'] = sorted({
                *[reason for reason in value['gate_reasons'] if reason != 'candidate'],
                *[reason for reason in current['gate_reasons'] if reason != 'candidate'],
            })
        prior_review_keys = {
            (transition['authorization']['evidence_ref'], transition['to_state'])
            for transition in value['transition_history']
            if transition['authorization']['kind'] == 'authorized_reviewer'
        }
        review_diverged = False
        if current_valid:
            for review in current['transition_history']:
                authorization = review['authorization']
                if authorization['kind'] != 'authorized_reviewer':
                    continue
                key = (authorization['evidence_ref'], review['to_state'])
                if key in prior_review_keys:
                    continue
                if review['from_state'] != value['state']:
                    review_diverged = True
                    break
                candidate = deepcopy(value)
                candidate['transition_history'].append(deepcopy(review))
                candidate['state'] = review['to_state']
                try:
                    value = validate_trust(candidate)
                except FindingTrustError:
                    review_diverged = True
                    break
                prior_review_keys.add(key)
        if review_diverged:
            value['gate_candidate'] = False
            value['gate_reasons'] = sorted({
                *[reason for reason in value['gate_reasons'] if reason != 'candidate'],
                'incomplete_evidence',
            })
        return validate_trust(value)

    def merge_findings(field):
        combined = {}
        for finding in old_snapshot.get(field, []):
            row = dict(finding)
            row['observation_ids'] = [value for value in row.get('observation_ids', [])
                                      if value in observations_by_id and observations_by_id[value].get('scanner_family') not in replaced_families]
            row['supporting_scanner_families'] = [value for value in row.get('supporting_scanner_families', []) if value not in replaced_families]
            if row['observation_ids'] or row['supporting_scanner_families']:
                retained_identity = row.get('stable_id',row.get('id'))
                row['evidence'] = reconciled_evidence(finding, None, row)
                combined[retained_identity] = row
                reused_evidence_ids.add(retained_identity)
        for finding in new_snapshot.get(field, []):
            if not set(finding.get('supporting_scanner_families', [])).intersection(replaced_families):
                continue
            identity = finding.get('stable_id',finding.get('id'))
            prior = combined.get(identity)
            if prior:
                # Preserve the prior lifecycle and reviewer decisions byte-for-byte.
                # Current scanner support is a separate projection that may change
                # during same-revision lane reconciliation.
                row = dict(finding)
                row['observation_ids'] = list(dict.fromkeys([
                    *prior.get('observation_ids', []), *finding.get('observation_ids', [])]))
                row['supporting_scanner_families'] = list(dict.fromkeys([
                    *prior.get('supporting_scanner_families', []),
                    *finding.get('supporting_scanner_families', [])]))
                row['evidence'] = reconciled_evidence(prior, finding, row)
                combined[identity] = row
                reused_evidence_ids.add(identity)
            else:
                row = dict(finding)
                row['evidence'] = reconciled_evidence(finding, None, row)
                combined[identity] = row
                reused_evidence_ids.discard(identity)
        return list(combined.values())

    channels=[]
    for identity in old_channels.keys() | new_channels.keys():
        old=old_channels.get(identity)
        new=new_channels.get(identity)
        if identity in replace:
            if new is None:
                raise ValueError(f'replacement channel {identity} is missing from incoming evidence')
            row=dict(new)
        elif identity in selected and new:
            row=dict(old or new)
            row['last_attempt_status']=new.get('status')
            row['last_attempt_reason']=new.get('reason')
        else:
            if old is None and new is None:
                raise ValueError(f'channel {identity} is missing from both evidence sets')
            retained = old if old is not None else new
            if retained is None:
                raise ValueError(f'channel {identity} has no retainable evidence')
            row=dict(retained)
        channels.append(row)
    channels.sort(key=lambda row:row['channel'])
    snapshot={**old_snapshot,**new_snapshot,
              'observations':sorted(observations_by_id.values(),key=lambda row:row['observation_id']),
              'canonical_findings':merge_findings('canonical_findings'),
              'ai_advisories':merge_findings('ai_advisories'),
              'analysis_channels':channels,'analysis_channel_count':len(channels)}
    snapshot['finding_count']=len(snapshot['canonical_findings'])+len(snapshot['ai_advisories'])
    snapshot['observation_count']=len(snapshot['observations'])
    gate_ids=list(dict.fromkeys([*old_snapshot.get('publication_gate',{}).get('channel_ids',[]),
                                *[channel for channel in replace if channel in new_channels]]))
    snapshot['publication_gate']={'policy':'static-evidence-v1','channel_ids':gate_ids,
                                 'satisfied':bool(gate_ids) and all(next((row['status'] for row in channels if row['channel']==channel),'')=='COMPLETED' for channel in gate_ids)}

    old_details = [detail for path, values in previous.items() if path.startswith('details/') and isinstance(values,list) for detail in values]
    new_details = [detail for path, values in incoming.items() if path.startswith('details/') and isinstance(values,list) for detail in values]
    details={row['id']:row for row in [*old_details,*new_details]}
    observations_by_id={row['observation_id']:row for row in snapshot['observations']}
    findings=[]
    all_canonical=[*snapshot['canonical_findings'],*snapshot['ai_advisories']]
    for finding in all_canonical:
        identity=finding['stable_id']
        detail=details.get(identity)
        if not detail:
            raise ValueError('Merged channel finding lacks its validated detail document')
        origins=[observations_by_id[oid] for oid in finding.get('observation_ids',[]) if oid in observations_by_id]
        row={'id':identity,'severity':finding.get('severity','UNKNOWN'),'file':finding.get('file',''),
             'line':finding.get('start_line',0),'message':detail.get('message',''),
             'category':finding.get('category') or finding.get('concept') or 'Uncategorized',
             'scanners':finding.get('supporting_scanner_families',[]),
             'rules':sorted({str(origin.get('rule','')) for origin in origins}),
             'observation_count':len(origins),
             'scanner_family_count':len(finding.get('supporting_scanner_families',[])),
             'evidence':finding.get('evidence'),
             'evidence_evaluated_at':new_report.get('report_generation_timestamp') or new_report.get('generated_at') or old_report.get('report_generation_timestamp') or old_report.get('generated_at'),
             'evidence_reused':identity in reused_evidence_ids, 'page':0}
        if finding.get('evidence_source') == 'AI_ADVISORY':
            row['provenance']='ai_agent'
        elif finding.get('evidence_source') == 'EXTERNAL_SARIF':
            row['provenance']='external_sarif'
        findings.append(row)
        details[identity]={**detail,**row,'origins':[{key:origin.get(key) for key in ('scanner_family','rule','file','start_line','raw_artifact','observation_id')} for origin in origins]}
    findings.sort(key=lambda row:(row.get('severity',''),row.get('file',''),row.get('line',0),row['id']))
    merged_documents={path:value for path,value in previous.items() if not (path.startswith(('details/', 'findings-pages/', 'finding-locators/')) or path in {'report.json', 'snapshot.json', 'findings.json', 'project-overview.json', 'coverage.json', 'findings-catalog.json'})}
    merged_documents.update({path:value for path,value in incoming.items() if path.startswith('source/')})
    for index,row in enumerate(findings):
        row['page']=index//100
    for start in range(0,len(findings),100):
        page=start//100
        merged_documents[f'details/{page}.json']=[details[row['id']] for row in findings[start:start+100] if row['id'] in details]
    severities={}
    for row in findings:severities[row.get('severity','UNKNOWN')]=severities.get(row.get('severity','UNKNOWN'),0)+1
    incomplete=[row for row in channels if is_report_incomplete(row.get('status'))
                or (is_not_run(row.get('status')) and not row.get('reason'))]
    evidence_state_counts={}
    source_classification_counts={}
    gate_candidate_count=0
    evidence_as_of=evaluation_time({**old_report,**new_report})
    for finding in findings:
        try:
            evidence=trust_for_read(finding)
        except FindingTrustError:
            evidence=historical_incomplete_trust(finding['id'],finding.get('file'))
        finding['evidence']=evidence
        details[finding['id']]['evidence']=evidence
        state=effective_state(evidence,now=evidence_as_of)
        classification=str(evidence.get('source_classification') or 'unknown')
        evidence_state_counts[state]=evidence_state_counts.get(state,0)+1
        source_classification_counts[classification]=source_classification_counts.get(classification,0)+1
        gate_candidate_count+=int(evidence.get('gate_candidate') is True)
    report={**old_report,**new_report,'finding_count':len(findings),'observation_count':len(snapshot['observations']),
            'finding_semantics':'scanner_observations_not_confirmed',
            'evidence_state_counts':evidence_state_counts,
            'source_classification_counts':source_classification_counts,
            'gate_candidate_count':gate_candidate_count,
            'channels':channels,'severities':severities,'status':'partial' if incomplete or selected-replace else 'complete'}
    merged_documents.update({'snapshot.json':snapshot,'report.json':report,'findings.json':findings,
                             'project-overview.json':build_project_overview(report,findings)})
    merged_documents.update(build_workspace_documents(report, findings))
    return merged_documents,report


def pr_overlay_key(project_id, context, target_sha, tooling_sha, workflow_definition_digest, profile_digest):
    identity=[str(project_id),context['number'],context.get('head_repository_id'),context['head_repository'],target_sha,
              context['base_sha'],tooling_sha,workflow_definition_digest,profile_digest]
    return hashlib.sha256(json.dumps(identity,separators=(',',':')).encode()).hexdigest()


def matching_pr_overlay(overlay, intent):
    overlay=overlay or {}
    context=intent.get('pr_context') or {}
    saved_context=overlay.get('pr_context') or {}
    return bool(context and overlay.get('status')=='complete'
                and overlay.get('project_id')==str(intent.get('project_id'))
                and overlay.get('head_sha')==intent.get('target_sha')
                and overlay.get('tooling_sha')==intent.get('tooling_sha')
                and (overlay.get('workflow_provenance') or {}).get('workflow_definition_digest')
                    ==(intent.get('workflow_provenance') or {}).get('workflow_definition_digest')
                and overlay.get('profile_digest')==intent.get('profile_digest')
                and saved_context.get('number')==context.get('number')
                and saved_context.get('head_repository')==context.get('head_repository')
                and saved_context.get('head_repository_id')==context.get('head_repository_id')
                and saved_context.get('base_sha')==context.get('base_sha'))


def build_pr_overlay(documents, report, row):
    context=row.get('pr_context')
    snapshot=documents.get('snapshot.json',{})
    channel=next((value for value in snapshot.get('analysis_channels',[]) if value.get('channel')=='coderabbit-ai-advisory'),None)
    if not context or not channel or not is_complete(channel.get('status')):
        raise ValueError('Pull-request overlay lacks validated CodeRabbit evidence and complete PR provenance')
    observations={value['observation_id']:value for value in snapshot.get('observations',[])}
    observation_ids=set(channel.get('observation_ids',[]))
    if not observation_ids.issubset(observations):
        raise ValueError('Pull-request overlay references missing validated observations')
    overlay_observations=[observations[key] for key in channel.get('observation_ids',[])]
    advisories=[value for value in snapshot.get('ai_advisories',[])
                if set(value.get('observation_ids',[])).intersection(observation_ids)]
    advisory_ids={value.get('stable_id') for value in advisories}
    findings=[value for value in documents.get('findings.json',[]) if value.get('id') in advisory_ids]
    detail_ids={value.get('id') for value in findings}
    details=[value for path,values in documents.items() if path.startswith('details/') and isinstance(values,list) for value in values if value.get('id') in detail_ids]
    workflow_provenance=report.get('workflow_provenance') or {}
    return {'schema_version':'analysis-pr-overlay-v1','overlay_key':pr_overlay_key(row['project_id'],context,row['head_sha'],report['tooling_sha'],workflow_provenance.get('workflow_definition_digest'),report['profile_digest']),
            'project_id':str(row['project_id']),'repository':row['repository'],'pr_context':context,
             'head_sha':row['head_sha'],'tooling_sha':report['tooling_sha'],'workflow_provenance':workflow_provenance,'profile_digest':report['profile_digest'],
            'checked_at':report.get('generated_at') or now(),'channel':channel,'observations':overlay_observations,
            'advisories':advisories,'findings':findings,'details':details,
            'status':'complete'}


def report_publication(config, state, report_release, document=None, required_request_id=''):
    """Publish one canonical scan report and update its bounded scan index."""
    index = release_manifest.read(config, report_release)
    requested_id = required_request_id or state.get('last_request_id')
    require_canonical_publication = bool(required_request_id)
    requests = state.get('requests', []) if isinstance(state.get('requests'), list) else []
    requested_receipt = next((row for row in reversed(requests)
                              if isinstance(row, dict) and row.get('request_id') == requested_id), None)
    requested_row = next((row for row in state.get('targets', [])
                          if requested_id and requested_id in {row.get('client_request_id'), row.get('request_id')}), None)
    active_scan_key = (((requested_row or {}).get('scan_identity')
                        or (requested_receipt or {}).get('scan_identity') or {}).get('key'))
    previous = (release_manifest.read(config, f'analysis-scans/{active_scan_key}/manifest')
                if isinstance(active_scan_key, str) and re.fullmatch(r'[0-9a-f]{64}', active_scan_key)
                else {})
    previous_targets = previous.get('targets', [])
    prior = {row['id']: row for row in previous_targets}
    prior_current = next((row for row in previous_targets
                          if row.get('id') == previous.get('current_target_id')
                          or row.get('canonical_target_id') == previous.get('current_target_id')), None)
    # Rebuild the public manifest from an explicit bounded contract.
    result = {
        'schema_version': 'analysis-report-v1',
        'project_id': str(state.get('project_id') or previous.get('project_id') or config.get('project_id', '')),
        'analysis_repository': state.get('analysis_repository') or previous.get('analysis_repository') or config.get('analysis_repository'),
        'source_repository': state.get('source_repository') or previous.get('source_repository') or config.get('source_repository'),
        'relationship': state.get('relationship') or previous.get('relationship'),
        'preferred_branch': state.get('preferred_branch') or previous.get('preferred_branch'),
        'last_request_id': state.get('last_request_id') or previous.get('last_request_id'),
        'admission': state.get('admission') or previous.get('admission'),
        'targets': [],
    }
    if isinstance(previous.get('current_overlay'), dict):
        result['current_overlay'] = previous['current_overlay']
    if state.get('publication_error') or previous.get('publication_error'):
        result['publication_error'] = state.get('publication_error') or previous.get('publication_error')
    result['requests'] = [{key: row[key] for key in (
        'request_id', 'target_id', 'head_sha', 'requested_channels', 'execution_channels',
        'remaining_channels', 'reused_channels', 'completed_channels', 'failed_channels',
        'status', 'scan_run_id', 'run_attempt', 'execution_sha', 'error', 'channel_statuses',
        'overlay_id', 'scanner_catalog', 'repo_profile', 'analysis_plan', 'source_capabilities',
        'scan_identity', 'admission') if key in row}
        for row in requests[-20:] if isinstance(row, dict)]
    pending = {}
    pending_exports = {}
    entries = []
    with tempfile.TemporaryDirectory(prefix='analysis-publication-') as directory:
        for row in state['targets']:
            entry = {**row}
            entry['lifecycle_status'] = ('collecting' if row.get('status') == 'collected' else
                                         'running' if row.get('status') == 'scanning' else
                                         row.get('status', 'queued'))
            old = prior.get(row['id'], {})
            if not old and prior_current and prior_current.get('original_target_id') == row.get('id'):
                old = prior_current
            for key in ('documents', 'assets', 'audit_bundle', 'analyzed_sha', 'collected_run', 'report_status',
                        'tooling_sha', 'workflow_provenance', 'scanner_catalog', 'repo_profile', 'analysis_plan', 'source_capabilities',
                        'execution_capabilities', 'profile_digest', 'requested_channels', 'execution_channels',
                        'reused_channels', 'channel_statuses', 'scan_identity', 'storage_scope'):
                if key in old:
                    entry[key] = old[key]
            if row.get('status') == 'collected' and old.get('collected_run') == f"{row.get('scan_run_id')}-{row.get('run_attempt')}":
                entry['status'] = old.get('report_status', 'partial')
                entry['lifecycle_status'] = 'completed_partial' if entry['status'] == 'partial' else 'completed'
            if row.get('status') == 'cached' and old.get('documents') and old.get('assets'):
                entry['status'] = old.get('report_status', old.get('status', 'partial'))
                entry['lifecycle_status'] = 'completed_partial' if entry['status'] == 'partial' else 'completed'
            if entry.get('analyzed_sha') and entry['analyzed_sha'] != row['head_sha']:
                entry['status'] = 'stale'
            run_key = f"{row.get('scan_run_id')}-{row.get('run_attempt')}"
            if row.get('status') == 'collected' and old.get('collected_run') != run_key:
                entry['lifecycle_status'] = 'collecting'
                attempt_channel_statuses=[]
                try:
                    destination = Path(directory) / row['id']
                    report = github.collect(config, row, destination)
                    latest = row if row.get('client_request_id') else next((x for x in github.discover(config) if x['id'] == row['id']), None)
                    if row['kind'] == 'commit' and not row.get('client_request_id'):
                        latest = github.resolve_selection(config, row['head_sha'], [])
                    if latest is None or not accept(latest, report):
                        raise ValueError('Target changed before publication')
                    documents = {}
                    for p in destination.rglob('*'):
                        if p.suffix == '.json':
                            documents[p.relative_to(destination).as_posix()] = json.loads(p.read_text(encoding='utf-8'))
                        elif p.suffix == '.md':
                            documents[p.relative_to(destination).as_posix()] = p.read_text(encoding='utf-8')
                    report.update(source_repository=state.get('source_repository'),profile_digest=row.get('profile_digest'),workflow_provenance=row.get('workflow_provenance'),requested_channels=row.get('requested_channels'),
                                  execution_channels=row.get('execution_channels',row.get('requested_channels')),
                                   scan_identity=row.get('scan_identity'),
                                   scanner_catalog=row.get('scanner_catalog'),
                                   repo_profile=row.get('repo_profile'),analysis_plan=row.get('analysis_plan'),
                                   source_capabilities=row.get('source_capabilities'),
                                   reused_channels=row.get('reused_channels',[]),
                                   request_id=row.get('client_request_id'),requested_selection=row.get('requested_selection'),
                                   pr_context=row.get('pr_context'))
                    attempt_channel_statuses=[dict(value) for value in report.get('channels',[]) if isinstance(value,dict)]
                    selected_channels=row.get('execution_channels',row.get('requested_channels',[]))
                    channel_rows={value.get('channel'):value for value in report.get('channels',[])}
                    valid_selected=has_completed_selected_channel(channel_rows, selected_channels)
                    if (selected_channels==['coderabbit-ai-advisory'] and row.get('pr_context')):
                        overlay=build_pr_overlay(documents,report,row)
                        overlay_manifest,overlay_blobs=shard({'pr-overlay.json':overlay})
                        pending.update(overlay_blobs)
                        result['current_overlay']={key:overlay[key] for key in (
                            'schema_version','overlay_key','project_id','repository','pr_context','head_sha',
                            'tooling_sha','workflow_provenance','profile_digest','checked_at','channel','status')}
                        result['current_overlay'].update(documents=overlay_manifest['documents'],assets=overlay_manifest['assets'],
                                                        client_request_id=row.get('client_request_id'),request_id=row.get('client_request_id'),
                                                        scan_run_id=row.get('scan_run_id'),run_attempt=row.get('run_attempt'))
                        entry.update(status='overlay_published',lifecycle_status='overlay_published',overlay_only=True,
                                     overlay_id=overlay['overlay_key'],overlay_status='complete',
                                     attempt_channel_statuses=attempt_channel_statuses,channel_statuses=report.get('channels',[]))
                        entries.append(entry)
                        continue
                    same_revision=(old.get('analyzed_sha')==report.get('analyzed_sha')
                                   and old.get('tooling_sha')==report.get('tooling_sha')
                                   and (old.get('workflow_provenance') or {}).get('workflow_definition_digest')==(report.get('workflow_provenance') or {}).get('workflow_definition_digest')
                                   and old.get('profile_digest')==report.get('profile_digest')
                                   and old.get('scanner_catalog')==report.get('scanner_catalog')
                                   and (old.get('repo_profile') or {}).get('digest')
                                       ==(report.get('repo_profile') or {}).get('digest')
                                   and (old.get('analysis_plan') or {}).get('digest')
                                       ==(report.get('analysis_plan') or {}).get('digest')
                                   and (old.get('source_capabilities') or {}).get('digest')
                                       ==(report.get('source_capabilities') or {}).get('digest'))
                    if same_revision:
                        documents,report=merge_channel_documents(load_report_documents(config,old),documents,selected_channels)
                        for channel in report.get('channels',[]):
                            if channel.get('channel') in row.get('reused_channels',[]):
                                channel['evidence_reused']=True
                        for channel in documents.get('snapshot.json',{}).get('analysis_channels',[]):
                            if channel.get('channel') in row.get('reused_channels',[]):
                                channel['evidence_reused']=True
                    elif not valid_selected:
                        raise ValueError('No selected scanner channel produced valid evidence; the previous current report is preserved')
                    build_pr_diff_documents(config,index,report,documents,row)
                    documents['report.json']=report
                    documents['project-overview.json']=build_project_overview(report,documents.get('findings.json',[]))
                    documents.update(build_workspace_documents(report, documents.get('findings.json',[])))
                    manifest, blobs = shard(documents)
                    pending.update(blobs)
                    export_name,export_data,export_meta=build_audit_bundle(report,documents.get('findings.json',[]),documents['project-overview.json'])
                    pending_exports[export_name]=export_data
                    entry['lifecycle_status'] = 'publishing'
                    entry.update(documents=manifest['documents'], assets=manifest['assets'],
                                 analyzed_sha=report['analyzed_sha'], collected_run=run_key,
                                 tooling_sha=report.get('tooling_sha'),workflow_provenance=report.get('workflow_provenance'),profile_digest=report.get('profile_digest'),
                                 scanner_catalog=report.get('scanner_catalog'),repo_profile=report.get('repo_profile'),
                                 analysis_plan=report.get('analysis_plan'),source_capabilities=report.get('source_capabilities'),
                                 scan_identity=report.get('scan_identity'),
                                 execution_capabilities=report.get('execution_capabilities'),
                                 requested_channels=report.get('requested_channels'),execution_channels=report.get('execution_channels'),
                                 reused_channels=report.get('reused_channels'),
                                  attempt_channel_statuses=attempt_channel_statuses,
                                 channel_statuses=report.get('channels',[]),
                                 status=report['status'], report_status=report['status'])
                    entry['audit_bundle']={**export_meta,'asset':export_name}
                    for key in ('generated_at', 'report_generation_timestamp', 'producer_runs', 'requested_selection', 'pr_context'):
                        if key in report:
                            entry[key] = report[key]
                    entry['lifecycle_status'] = 'completed_partial' if report['status'] == 'partial' else 'completed'
                    entry.pop('error', None)
                    # Findings are never projected back to source repositories.
                except (ValueError, RuntimeError) as error:
                    entry.update(status='failed', lifecycle_status='failed', error=str(error))
                    receipt=next((value for value in state.get('requests',[]) if value.get('request_id')==row.get('client_request_id')),None)
                    if receipt and attempt_channel_statuses:
                        statuses={value.get('channel'):value for value in receipt.get('channel_statuses',[])}
                        statuses.update({value.get('channel'):value for value in attempt_channel_statuses if value.get('channel') in row.get('execution_channels',[])})
                        receipt['channel_statuses']=list(statuses.values())
                    try:
                        if recover_expired_evidence(config, row):
                            entry['recovery_reason'] = row['recovery_reason']
                    except (ValueError, RuntimeError):
                        pass  # API failure does not prove evidence is absent.
            entries.append(entry)

        canonical_id = f"current:{config.get('project_id', state.get('project_id', 'unknown'))}"
        valid = [entry for entry in entries if not entry.get('overlay_only')
                 if entry.get('lifecycle_status') in {'completed', 'completed_partial'}
                 and entry.get('analyzed_sha') == entry.get('head_sha')
                 and entry.get('documents') and entry.get('assets')]
        requested_id = state.get('last_request_id')
        # Publication identity is owned by the accepted request receipt.  A
        # discovery row can retain an older canonical target id, so resolve the
        # replacement through both the request id and its immutable SHA/run.
        requested = next((entry for entry in valid
                          if requested_id and (
                              requested_id in {entry.get('client_request_id'), entry.get('request_id')}
                              or (requested_receipt
                                  and entry.get('head_sha') == requested_receipt.get('head_sha')
                                  and (not requested_receipt.get('scan_run_id')
                                       or entry.get('scan_run_id') == requested_receipt.get('scan_run_id')))
                          )), None)

        def newest(entry):
            return (entry.get('report_generation_timestamp') or entry.get('generated_at') or
                    entry.get('checked_at') or '', int(entry.get('scan_run_id') or 0),
                    int(entry.get('run_attempt') or 0))

        selected = requested or (max(valid, key=newest) if valid else None) or prior_current
        overlay_request = bool(requested_row and requested_row.get('pr_context')
                               and requested_row.get('execution_channels', requested_row.get('requested_channels'))
                                   == ['coderabbit-ai-advisory'])
        if require_canonical_publication and not overlay_request:
            if not isinstance(active_scan_key, str) or not re.fullmatch(r'[0-9a-f]{64}', active_scan_key):
                raise ValueError('Requested analysis-request-v6 publication is missing its canonical scan identity')
            selected_scan_key = (((requested or {}).get('scan_identity') or {}).get('key'))
            if requested is None or selected_scan_key != active_scan_key:
                failed = next((entry for entry in entries
                               if requested_id in {entry.get('client_request_id'), entry.get('request_id')}), None)
                reason = (failed or {}).get('error') or 'requested scan did not produce a validated canonical report'
                raise RuntimeError(f'Canonical scan publication failed: {reason}')
        if selected is not None:
            canonical = {**selected, 'id': canonical_id,
                         'canonical_target_id': canonical_id,
                         'original_target_id': selected.get('original_target_id', selected.get('id'))}
            if 'status' not in canonical and canonical.get('report_status'):
                canonical['status'] = canonical['report_status']
            result['targets'] = [canonical]
            result['current_target_id'] = canonical_id
            scan_key = (canonical.get('scan_identity') or {}).get('key')
            if isinstance(scan_key, str) and re.fullmatch(r'[0-9a-f]{64}', scan_key):
                result['scan_identity'] = canonical['scan_identity']
                result['storage_scope'] = f'analysis-scans/{scan_key}'
                canonical['storage_scope'] = result['storage_scope']
                scan_summary = {
                    'scan_key': scan_key,
                    'repo_id': canonical['scan_identity']['repo_id'],
                    'branch_name': canonical['scan_identity']['branch_name'],
                    'pr_number': canonical['scan_identity']['pr_number'],
                    'head_sha': canonical['scan_identity']['head_sha'],
                    'status': canonical.get('report_status') or canonical.get('status'),
                    'checked_at': result.get('checked_at') or canonical.get('generated_at') or now(),
                }
                previous_scans = index.get('available_scans', [])
                available = [row for row in previous_scans
                             if isinstance(row, dict) and row.get('scan_key') != scan_key]
                result['available_scans'] = ([scan_summary] + available)[:50]
            overlay=result.get('current_overlay')
            if (overlay and selected is not prior_current
                    and overlay.get('head_sha')!=selected.get('analyzed_sha')):
                result.pop('current_overlay',None)

        # Keep enough request/run history for activity polling without turning the
        # current manifest back into a per-target inventory.
        recent = list(previous.get('recent_runs', [])) if isinstance(previous.get('recent_runs'), list) else []
        for entry in sorted(valid, key=newest, reverse=True):
            recent.append({key: entry[key] for key in (
                'request_id', 'client_request_id', 'original_target_id', 'head_sha',
                'analyzed_sha', 'scan_run_id', 'run_attempt', 'execution_sha',
                'collected_run', 'report_status', 'lifecycle_status', 'checked_at',
                'execution_channels','attempt_channel_statuses')
                           if key in entry})
        for entry in entries:
            if entry.get('overlay_only'):
                recent.append({key:entry[key] for key in ('request_id','client_request_id','head_sha','analyzed_sha','scan_run_id','run_attempt','lifecycle_status','overlay_id','attempt_channel_statuses') if key in entry})
        deduped = []
        seen_runs = set()
        for run in reversed(recent):
            identity = (run.get('client_request_id') or run.get('request_id') or
                        run.get('collected_run') or run.get('analyzed_sha'))
            if not identity or identity in seen_runs:
                continue
            seen_runs.add(identity)
            deduped.append(run)
        result['recent_runs'] = list(reversed(deduped))[-10:]
        referenced = {name:meta for row in result['targets'] for name,meta in row.get('assets', {}).items()}
        referenced.update((result.get('current_overlay') or {}).get('assets',{}))
        referenced_exports={row.get('audit_bundle',{}).get('asset'):row.get('audit_bundle',{}) for row in result['targets'] if row.get('audit_bundle',{}).get('asset')}
        size = sum(meta['bytes'] for meta in referenced.values())+sum(meta.get('bytes',0) for meta in referenced_exports.values())
        storage_scope = result.get('storage_scope')
        if storage_scope is not None and (not isinstance(storage_scope, str) or not re.fullmatch(r'analysis-scans/[0-9a-f]{64}', storage_scope)):
            raise ValueError('Published report is missing its canonical scan scope')
        for name in referenced:
            if name in pending:
                if storage_scope is None:
                    raise ValueError('Report asset has no canonical scan scope')
                path = Path(directory) / name
                path.write_bytes(pending[name])
                github.cf_api(config, github.storage_path(config, 'report', f'{storage_scope}/{name}'),
                              method='POST', data=path.read_bytes(), content_type='application/gzip')
        for name in referenced_exports:
            if name in pending_exports:
                if storage_scope is None:
                    raise ValueError('Report export has no canonical scan scope')
                github.cf_api(config,github.storage_path(config,'report',f'{storage_scope}/{name}'),
                              method='POST',data=pending_exports[name],content_type='application/zip')
        result['metrics'] = {'compressed_bytes':size,
                             'queued':sum(r.get('status')=='queued' for r in result['targets']),
                             'scanning':sum(r.get('status')=='scanning' for r in result['targets']),
                             'published':sum(r.get('lifecycle_status') in {'completed','completed_partial'} for r in result['targets']),
                             'failed':sum(r.get('lifecycle_status') == 'failed' for r in entries),
                             # Include bounded, non-secret publication diagnostics
                             # in the job summary so a failed handoff is not
                             # indistinguishable from an empty report.
                             'report_errors':[{'target_id':r.get('id'),'reason':r.get('error')}
                                              for r in entries if r.get('error')][:20]}
        # Track a small bounded history of compressed storage usage for free-tier monitoring.
        history = previous.get('report_storage_history', [])
        try:
            # Append current point with timestamp; keep last 60 points (~rolling window via publisher cadence)
            history = [h for h in history if isinstance(h, dict) and 'compressed_bytes' in h and 'at' in h]
        except TypeError:
            history = []
        history.append({'at': now(), 'compressed_bytes': size})
        result['report_storage_history'] = history[-60:]
        result['checked_at'] = now()
        if storage_scope is None:
            if require_canonical_publication and not overlay_request:
                raise RuntimeError('Canonical scan publication did not produce a selectable scan index')
            return result
        release_manifest.write(config, f'{result["storage_scope"]}/manifest', result)
        current_scan_key = result['scan_identity']['key']
        current_branch = (result.get('scan_identity') or {}).get('branch_name')
        preferred_branch = result.get('preferred_branch')
        preferred_scan_key = index.get('preferred_scan_key')
        if current_branch == preferred_branch or not isinstance(preferred_scan_key, str):
            preferred_scan_key = current_scan_key
        scan_index = {
            'schema_version': 'analysis-scan-index-v1',
            'project_id': result['project_id'],
            'analysis_repository': result['analysis_repository'],
            'source_repository': result.get('source_repository'),
            'admission': result.get('admission'),
            'preferred_branch': preferred_branch,
            'preferred_scan_key': preferred_scan_key,
            'latest_scan_key': current_scan_key,
            'available_scans': result.get('available_scans', []),
            'checked_at': result['checked_at'],
        }
        release_manifest.write(config, report_release, scan_index)
    return result


def publish_and_persist_recovery(config, state, report_release, state_release, document=None,
                                 required_request_id=''):
    """Persist bounded recovery mutations before a publication failure escapes."""
    try:
        return report_publication(config, state, report_release, document, required_request_id)
    except (ValueError, RuntimeError):
        release_manifest.write(config, state_release, state)
        raise


def reconciliation_scope(projects, project_id, external_queue):
    """Limit a durable queue claim to the one project named by its v6 envelope."""
    configured = list(projects)
    if not external_queue:
        return configured
    selected = [project for project in configured
                if str(project.get('id', '')) == str(project_id)]
    if len(selected) != 1:
        raise ValueError('Queued request project is not uniquely configured')
    return selected


def selected_target_rows(rows, selected, external_queue):
    """Keep an admitted pinned target separate from a newer same-ID inventory row."""
    if external_queue or not any(row['id'] == selected['id'] for row in rows):
        return [row for row in rows if row['id'] != selected['id']] + [selected], True
    return rows, False


def request_requires_refresh(selection, project_id, selected_project_id, request_id,
                             last_request_id, external_queue):
    """Every fenced queue attempt rebinds publication, including recovery of one request."""
    return bool(selection and str(selected_project_id) == str(project_id)
                and (external_queue or request_id != last_request_id))


def reconcile_repository(repository, project_id='', selection='', request_id=''):
    _repo, document, execution_sha = load_projects(repository)
    queued_asset = None
    intent = {}
    attempt_channels = []
    external_queue = bool(os.environ.get('QUEUE_INTENT_ENVELOPE'))
    if external_queue:
        from scripts.code_analysis.queue_contract import (
            decode_queue_intent,
            validate_claimed_channels,
        )
        intent = decode_queue_intent(json.loads(os.environ['QUEUE_INTENT_ENVELOPE']))
        try:
            raw_attempt_channels = json.loads(os.environ['QUEUE_EXECUTION_CHANNELS'])
        except (KeyError, TypeError, json.JSONDecodeError) as error:
            raise ValueError('Queue execution channels are unavailable') from error
        attempt_channels = validate_claimed_channels(
            raw_attempt_channels, intent.get('requested_channels', [])
        )
        project_id = intent.get('project_id', '')
        selection = queued_selection(intent)
        request_id = intent.get('request_id', '')
        queued_asset = {'external': True}
    if queued_asset is None:
        # Direct/manual workflow inputs are recovery signals only. Only a durable,
        # previously accepted request asset is allowed to introduce scan work.
        project_id, selection, request_id = '', '', ''
    template = json.loads((Path(__file__).resolve().parents[2] / 'config/code-analysis/service.json').read_text(encoding='utf-8-sig'))
    runs = []
    for workflow in ('code-analysis-coordinator.yml',):
        runs.extend(github.pages(f'repos/{repository}/actions/workflows/{workflow}/runs','workflow_runs'))
    if external_queue:
        runs.append({'id':int(os.environ['GITHUB_RUN_ID']),'run_attempt':int(os.environ.get('GITHUB_RUN_ATTEMPT','1')),
                     'status':'completed','conclusion':'success','head_sha':os.environ['GITHUB_SHA'],
                     'display_title':'Analysis coordinator '+os.environ['GITHUB_RUN_ID']})
    runs = list({run['id']:run for run in runs}.values())
    running = sum(run['status'] != 'completed' for run in runs)
    by_id = {run['id']:run for run in runs}
    by_nonce = {run['display_title']:run for run in reversed(runs)}
    summaries = []
    stored = {}
    from scripts.code_analysis.repository_admission import projects_for_intent, service_config_for_intent
    candidate_projects = projects_for_intent(document, intent) if external_queue else document['projects']
    scoped_projects = reconciliation_scope(candidate_projects, project_id, external_queue)
    def runtime_config(project):
        if external_queue and project.get('admission'):
            return service_config_for_intent(document, intent, template)
        return service_config(document, project['id'], template)
    for project in scoped_projects:
        rel = 'analysis-state-' + project['id']
        config_tmp = runtime_config(project)
        config_tmp['launch_endpoint'] = template.get('launch_endpoint') or document.get('launch_endpoint')
        stored[project['id']] = (rel, release_manifest.read(config_tmp, rel))
    projects = sorted(scoped_projects, key=lambda p: not (str(p['id']) == str(project_id) and selection or any(r.get('manual_refresh') for r in stored[p['id']][1].get('targets', []))))
    for project in projects:
        config = runtime_config(project)
        config['source_workflow'] = WORKFLOW
        if external_queue:
            config['active_coordinator_run_id'] = int(os.environ['GITHUB_RUN_ID'])
        current=config['report_release']
        scan_index=release_manifest.read(config,current)
        selected_scan_key=((intent.get('scan_identity') or {}).get('key')
                           if queued_asset is not None and str(project['id']) == str(project_id)
                           else scan_index.get('preferred_scan_key'))
        current_manifest=(release_manifest.read(config,f'analysis-scans/{selected_scan_key}/manifest')
                          if isinstance(selected_scan_key,str) and re.fullmatch(r'[0-9a-f]{64}',selected_scan_key)
                          else {})
        admission = project.get('admission')
        if admission:
            source = {'id': admission['repository_id'], 'full_name': admission['repository'],
                      'private': bool(admission.get('repository_private'))}
        else:
            source = github.api_object('repos/' + config['source_repository'])
            if source['id'] != config['source_repository_id'] or source['private']:
                raise ValueError('Source repository identity/visibility changed')
        config['source_repository'] = source['full_name']
        release, old = stored[project['id']]
        rows = [] if admission else github.inventory(config, old)  # Admitted targets are already immutable and queue-fenced.
        selected = None
        if selection and str(project['id']) == str(project_id):
            selected = (queued_target(intent, attempt_channels) if external_queue
                        else github.resolve_selection(config, selection, rows))
            rows, retained_selected = selected_target_rows(rows, selected, external_queue)
            if retained_selected:
                manual = old.get('manual_target', {})
                rows = [r for r in rows if r['id'] not in {manual.get('id'), selected['id']}]
                old['manual_target'] = selected
                rows.append(selected)
        state = reconcile(old, rows, now())
        for row in state['targets']:
            if row.get('status') in {'queued','dispatching'} and not (row.get('client_request_id') or row.get('request_id')):
                row.update(status='superseded',error='Automatic discovery no longer launches scans; submit an explicit request.')
        state.update(project_id=project['id'], source_repository=source['full_name'],
                     analysis_repository=repository, relationship=project['relationship'],
                     preferred_branch=project['preferred_branch'], admission=admission)
        if request_requires_refresh(
                selection, project_id, project['id'], request_id,
                old.get('last_request_id'), external_queue):
            if selected is None:
                raise ValueError('selected target was not resolved')
            github.request_refresh(state, selected['id'])
            state['last_request_id'] = request_id
            accepted = next(r for r in state['targets'] if r['id'] == selected['id'])
            accepted['client_request_id'] = request_id
            accepted.pop('error', None)
            accepted['requested_selection'] = intent.get('selection', selected) if queued_asset is not None else selected
            if queued_asset is not None and intent.get('schema_version') == 'analysis-request-v6':
                accepted.update(requested_channels=intent['requested_channels'],pr_context=intent.get('pr_context'),
                                tooling_sha=intent['tooling_sha'],workflow_provenance=intent.get('workflow_provenance'),profile_digest=intent['profile_digest'],
                                scanner_catalog=intent.get('scanner_catalog'),repo_profile=intent.get('repo_profile'),
                                analysis_plan=intent.get('analysis_plan'),source_capabilities=intent.get('source_capabilities'),
                                 scan_identity=intent.get('scan_identity'),admission=intent.get('admission'),
                                analysis_key_components=intent['analysis_key'],run_again=intent.get('run_again',False))
                accepted['analysis_key'] = analysis_key(accepted, intent['tooling_sha'], config)
                requested=accepted['requested_channels']
                cached_target=next((target for target in current_manifest.get('targets',[])
                                    if target.get('original_target_id')==selected['id']
                                    and target.get('analyzed_sha')==selected['head_sha']
                                    and target.get('tooling_sha')==intent['tooling_sha']
                                    and (target.get('workflow_provenance') or {}).get('workflow_definition_digest')==(intent.get('workflow_provenance') or {}).get('workflow_definition_digest')
                                    and target.get('profile_digest')==intent['profile_digest']
                                    and target.get('scanner_catalog')==intent.get('scanner_catalog')
                                    and (target.get('repo_profile') or {}).get('digest')
                                        ==(intent.get('repo_profile') or {}).get('digest')
                                    and (target.get('analysis_plan') or {}).get('digest')
                                        ==(intent.get('analysis_plan') or {}).get('digest')
                                    and (target.get('source_capabilities') or {}).get('digest')
                                        ==(intent.get('source_capabilities') or {}).get('digest')),None)
                cached_status=list((cached_target or {}).get('channel_statuses',[]))
                overlay=current_manifest.get('current_overlay',{})
                if matching_pr_overlay(overlay,intent):
                    cached_status.append({'channel':'coderabbit-ai-advisory','status':'COMPLETED','evidence_reused':True})
                if external_queue:
                    execution,reused=queue_attempt_execution_plan(
                        requested,cached_status,attempt_channels,accepted['run_again'],
                        same_request_evidence=(cached_target or {}).get(
                            'client_request_id', (cached_target or {}).get('request_id')) == request_id)
                else:
                    execution,reused=channel_execution_plan(
                        requested,cached_status,accepted['run_again'])
                # One durable request owns the global slot. Dispatch every missing
                # producer lane in that one workflow so its jobs can fan out while
                # all lanes remain pinned to the same immutable source revision.
                execution_channels=concurrent_execution_channels(execution)
                accepted.update(execution_channels=execution_channels,remaining_channels=[],reused_channels=reused,
                                completed_channels=list(reused),failed_channels=[])
                if reused:
                    cached_by_id={value['channel']:value for value in cached_status}
                    accepted['channel_statuses']=[{**cached_by_id[channel],'evidence_reused':True} for channel in reused]
                if not execution:
                    accepted.update(status='cached',lifecycle_status='completed',execution_channels=[],remaining_channels=[],reused_channels=list(requested))
            state['requests'] = [r for r in state.get('requests', []) if r['request_id'] != request_id][-99:] + [{'request_id':request_id,'target_id':selected['id'],'head_sha':selected['head_sha'],'requested_channels':accepted.get('requested_channels',project['enabled_scanners']),'execution_channels':accepted.get('execution_channels',accepted.get('requested_channels',[])),'remaining_channels':accepted.get('remaining_channels',[]),'reused_channels':accepted.get('reused_channels',[]),'completed_channels':accepted.get('completed_channels',[]),'failed_channels':[],'selection':accepted.get('requested_selection'),'pr_context':accepted.get('pr_context'),'scanner_catalog':accepted.get('scanner_catalog'),'repo_profile':accepted.get('repo_profile'),'analysis_plan':accepted.get('analysis_plan'),'source_capabilities':accepted.get('source_capabilities'),'scan_identity':accepted.get('scan_identity'),'admission':intent.get('admission'),'channel_statuses':accepted.get('channel_statuses',[]),'status':'reused' if accepted.get('status')=='cached' else 'queued'}]
        state['targets'].sort(key=lambda row: not row.get('manual_refresh',False))
        for row in state['targets']:
            if not bind_requested_analysis_key(row, document['tooling_sha'], config):
                continue
            if row.get('request_id'):
                run = (by_id.get(row.get('scan_run_id'))
                       or by_nonce.get('Source analysis ' + row.get('dispatch_id',row['request_id']))
                       or recover_completed_producer_run(config, row, runs))
                if run and run['head_sha'] == row.get('execution_sha'):
                    row.update(scan_run_id=run['id'],run_attempt=run['run_attempt'],
                               status='collected' if run['status']=='completed' or (external_queue and owns_active_request(row,intent) and str(run['id'])==str(config['active_coordinator_run_id'])) else 'scanning',run_conclusion=run['conclusion'])
                continue  # Never retry a dispatch with an uncertain outcome.
            if row.get('status')=='cached':
                continue
            if not selection or str(project['id']) != str(project_id):
                continue
            request_id=row.get('client_request_id')
            # A queued envelope may unlock scheduling for this project, but it
            # must never revive a stale historical client request retained in
            # another target row. Only the exact accepted envelope owns the analysis.
            if not owns_active_request(row, intent):
                continue
            execution_channels=row.get('execution_channels',row.get('requested_channels',project['enabled_scanners']))
            dispatch_id=producer_dispatch_id(request_id,execution_channels)
            row.update(dispatch_id=dispatch_id,execution_sha=execution_sha,execution_channels=execution_channels)
            already_started=by_nonce.get('Source analysis '+dispatch_id)
            if already_started and already_started.get('head_sha')==execution_sha:
                row.update(request_id=request_id,scan_run_id=already_started['id'],run_attempt=already_started.get('run_attempt',1),
                           status='collected' if already_started['status']=='completed' else 'scanning',
                           run_conclusion=already_started.get('conclusion'))
                running+=already_started['status']!='completed'
                continue
            if running >= 1:
                continue
            row.update(profile_mode=project['profile']['mode'], project_id=project['id'],request_id=request_id,status='dispatching',
                       tooling_sha=document['tooling_sha'], execution_sha=execution_sha,
                       scanner_catalog=row.get('scanner_catalog'),repo_profile=row.get('repo_profile'),
                       analysis_plan=row.get('analysis_plan'),source_capabilities=row.get('source_capabilities'),
                       scan_identity=row.get('scan_identity'),
                       requested_channels=row.get('requested_channels',project['enabled_scanners']),
                       execution_channels=execution_channels,dispatch_id=dispatch_id,
                       reused_channels=row.get('reused_channels',[]))
            row.pop('manual_refresh',None)
            release_manifest.write(config,release,state)
            if external_queue:
                row.update(request_id=request_id,scan_run_id=int(os.environ['GITHUB_RUN_ID']),
                           run_attempt=int(os.environ.get('GITHUB_RUN_ATTEMPT','1')),status='collected')
                continue
            raise ValueError('Only Durable Object coordinator claims may start source analysis')
        release_manifest.write(config,release,state)
        for receipt in state.get('requests', []):
            selected_row = next((r for r in state['targets'] if r.get('client_request_id') == receipt['request_id'] and r['head_sha'] == receipt['head_sha']), None)
            if selected_row and selected_row.get('scan_run_id'):
                receipt.update({k:selected_row[k] for k in ('scan_run_id','run_attempt','execution_sha','status','error','execution_channels','remaining_channels','dispatch_id') if k in selected_row})
        required_request_id = (request_id if queued_asset is not None
                               and str(project['id']) == str(project_id) else '')
        published = publish_and_persist_recovery(
            config, state, current, release, document, required_request_id)
        feedback = publish_pr_diff_feedback(config, published)
        if feedback:
            published['pr_diff_ratchet_feedback'] = feedback['feedback']
            code = ratchet_exit_code(feedback['ratchet'])
            if code:
                reason = ('PR diff evidence is incomplete' if code == 2 else
                          f"PR diff ratchet found {feedback['ratchet']['summary']['blocking']} blocking net-new finding(s)")
                raise RuntimeError(reason)
        summaries.append(published['metrics'])
        # Keep the analysis durable until every selected lane reaches a terminal state.
        if queued_asset is not None and str(project['id'])==str(project_id):
            active_request=terminal_queue_request(state,published,request_id)
            if request_id and not active_request:
                completed_runs = [run for run in runs
                                  if run.get('status') == 'completed'
                                  and run.get('display_title', '').startswith('Source analysis ' + request_id[:8] + '-')]
                exact_run = next((run for run in completed_runs
                                  if any(target.get('collected_run') == f"{run['id']}-{run.get('run_attempt', 1)}"
                                         and target.get('analyzed_sha') == intent.get('target_sha')
                                         and target.get('tooling_sha') == intent.get('tooling_sha')
                                         and target.get('profile_digest') == intent.get('profile_digest')
                                         for target in published.get('targets', []))), None)
                if exact_run:
                    active_request = {'status':'collected', 'remaining_channels':[],
                                      'scan_run_id':exact_run['id'],
                                      'run_attempt':exact_run.get('run_attempt', 1),
                                      'execution_channels':attempt_channels}
            if active_request:
                receipt=next((row for row in state['requests'] if row.get('request_id')==request_id),None)
                if receipt:
                    if active_request.get('status')=='cached':
                        receipt.update(status='reused',target_id=published.get('current_target_id',receipt.get('target_id')))
                    else:
                        recent=next((run for run in published.get('recent_runs',[])
                                     if (run.get('client_request_id') or run.get('request_id'))==request_id
                                     and run.get('scan_run_id')==active_request.get('scan_run_id')
                                     and run.get('run_attempt')==active_request.get('run_attempt')),None)
                        attempt_rows={value.get('channel'):value for value in (recent or {}).get('attempt_channel_statuses',[])}
                        progress={value.get('channel'):value for value in receipt.get('channel_statuses',[])}
                        completed=set(receipt.get('completed_channels',[]))
                        failed=set(receipt.get('failed_channels',[]))
                        for channel in active_request.get('execution_channels',[]):
                            attempt=attempt_rows.get(channel,{})
                            status=attempt.get('status','FAILED')
                            progress[channel]={**attempt,'channel':channel,'status':status,
                                               'reason':attempt.get('reason') or (None if is_complete(status) else active_request.get('error') or 'Scanner lane did not produce valid evidence.')}
                            if is_complete(status):
                                completed.add(channel);failed.discard(channel)
                            else:
                                failed.add(channel);completed.discard(channel)
                        receipt.update(completed_channels=sorted(completed),failed_channels=sorted(failed),
                                       channel_statuses=list(progress.values()))
                        receipt.update(status='published' if completed else 'failed',target_id=published.get('current_target_id',receipt.get('target_id')))
                        overlay=published.get('current_overlay',{})
                        if overlay.get('client_request_id')==request_id and overlay.get('head_sha')==receipt.get('head_sha'):
                            receipt['overlay_id']=overlay.get('overlay_key')
                    scan_key=(intent.get('scan_identity') or {}).get('key')
                    if not isinstance(scan_key,str) or not re.fullmatch(r'[0-9a-f]{64}',scan_key):
                        raise ValueError('Completed request is missing its canonical scan key')
                    scan_manifest=release_manifest.read(config,f'analysis-scans/{scan_key}/manifest')
                    scan_manifest['requests'] = state['requests']
                    release_manifest.write(config,f'analysis-scans/{scan_key}/manifest',scan_manifest)
                if not external_queue and not active_request.get('remaining_channels') and active_request.get('status') in {'collected','cached'}:
                    queued_asset=None
        release_manifest.write(config,release,state)  # Persist bounded evidence recovery intents.
    return summaries


def main():
    result = reconcile_repository(os.environ['GITHUB_REPOSITORY'],os.environ.get('PROJECT_ID',''),
                                  os.environ.get('SELECTION',''),os.environ.get('REQUEST_ID',''))
    print(json.dumps(result))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as output:
            output.write('## Current analysis projects\n\n```json\n'+json.dumps(result,indent=2)+'\n```\n')


if __name__ == '__main__':
    main()
