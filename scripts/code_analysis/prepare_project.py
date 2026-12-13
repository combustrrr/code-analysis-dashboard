"""Load reviewed execution-repository settings into an isolated tooling checkout."""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.code_analysis.network_access import open_url
from scripts.code_analysis.process_access import required_executable
from scripts.code_analysis.projects import validate
from scripts.code_analysis.repository_admission import service_config_for_intent


def fetch(path):
    request = urllib.request.Request('https://api.github.com/' + path, headers={
        'Authorization': 'Bearer ' + os.environ['GH_TOKEN'], 'Accept': 'application/vnd.github+json',
        'User-Agent': 'code-analysis-project-loader'})
    with open_url(request, timeout=30, allowed_hosts={"api.github.com"}) as response:
        return json.load(response)


def trusted_configuration_revision(execution, target):
    import re
    revision = os.environ.get('GITHUB_SHA', '')
    if (not re.fullmatch(r'[a-f0-9]{40}', revision)
            or os.environ.get('GITHUB_REF') != 'refs/heads/' + execution['default_branch']
            or target.get('execution_sha') != revision):
        raise ValueError('Configuration must come from the exact trusted default-branch workflow revision')
    return revision


def main():
    import base64
    root = Path(__file__).resolve().parents[2]
    actual = subprocess.check_output([required_executable('git'), '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    if actual != os.environ['TOOLING_SHA']:
        raise ValueError('Checked-out tooling does not match requested revision')
    execution = fetch('repos/' + os.environ['GITHUB_REPOSITORY'])
    target = json.loads(os.environ['TARGET_JSON'])
    revision = trusted_configuration_revision(execution, target)
    blob = fetch(f"repos/{execution['full_name']}/contents/.github/code-analysis/projects.json?ref={revision}")
    document = validate(json.loads(base64.b64decode(blob['content'])))
    if document['execution_repository']['id'] != execution['id'] or document['tooling_sha'] != actual:
        raise ValueError('Execution repository or approved tooling identity mismatch')
    project_id = target['project_id']
    from scripts.code_analysis.queue_contract import decode_queue_intent
    intent = decode_queue_intent(target.get('queue_intent_envelope'))
    template = json.loads((root / 'config/code-analysis/service.json').read_text(encoding='utf-8-sig'))
    if str(intent.get('project_id')) != str(project_id):
        raise ValueError('Producer project differs from the accepted request')
    config = service_config_for_intent(document, intent, template)
    admission = intent.get('admission')
    source = config['source_repository'] if admission else fetch('repos/' + config['source_repository'])
    if admission:
        if (config['source_repository_id'] != admission['repository_id']
                or config['source_repository'] != admission['repository']):
            raise ValueError('Admitted source repository identity changed')
    elif source['id'] != config['source_repository_id'] or source['private']:
        raise ValueError('Source repository identity or visibility changed')
    source_name = source if isinstance(source, str) else source['full_name']
    if target['repository'].lower() != source_name.lower():
        raise ValueError('Selected target is outside the configured source')
    # The dashboard producer is bound to its named reviewed profile. Never run a
    # repository harness against another project simply because Python is detected.
    expected = os.environ.get('EXPECTED_PROFILE', 'code-analysis-dashboard')
    if expected in {'portable', 'code-analysis-dashboard'} and config['profile'].get('mode') != expected:
        raise ValueError('This producer requires the Code Analysis Dashboard profile')
    configured_profile = {key: value for key, value in config['profile'].items() if key != 'mode'}
    if expected == 'agentic-soc' and configured_profile != template['profile']:
        raise ValueError('Configured commands require a matching reviewed scanner workflow adapter')
    # The tooling commit can predate its protected registry promotion. Every later
    # step in this isolated checkout must read the same approved project snapshot.
    (root / '.github/code-analysis/projects.json').write_text(json.dumps(document), encoding='utf-8')
    (root / 'config/code-analysis/service.json').write_text(json.dumps(config), encoding='utf-8')


if __name__ == '__main__':
    main()
