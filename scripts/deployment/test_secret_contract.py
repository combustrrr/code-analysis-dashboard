import json
from unittest.mock import Mock, patch

from scripts.deployment.rotate_worker_api_token import PRODUCTION_WORKER_ORIGIN, rotate
from scripts.deployment.secret_contract import (
    contract_errors,
    load_manifest,
    provider_name_errors,
)


def test_repository_secret_contract_passes():
    assert contract_errors() == []


def test_manifest_has_dual_store_rotation_metadata():
    manifest = load_manifest()
    worker = next(entry for entry in manifest["secrets"] if entry["name"] == "WORKER_API_TOKEN")
    assert worker["dual_store"] == {
        "github_secret": "WORKER_API_TOKEN",
        "cloudflare_secret": "WORKER_API_TOKEN",
        "transition_secret": "WORKER_API_TOKEN_NEXT",
        "rotation_script": "scripts/deployment/rotate_worker_api_token.py",
    }


def test_provider_name_validation_reports_only_missing_names():
    manifest = load_manifest()
    repository = [{"name": entry["name"]} for entry in manifest["secrets"] if entry["store"] in {"github_repository", "dual_github_repository_cloudflare_worker"} and entry["required"]]
    environment = [{"name": entry["name"]} for entry in manifest["secrets"] if entry["store"] == "github_environment" and entry["required"]]
    worker = [{"name": entry["name"]} for entry in manifest["secrets"] if entry["store"] in {"cloudflare_worker", "dual_github_repository_cloudflare_worker"} and entry["required"]]
    worker_missing = [entry for entry in worker if entry["name"] != "WORKER_API_TOKEN"]

    def provider(*, billing_scope="byok-pr-agent", repository_variables=(), worker_names=worker):
        def run(command, **_kwargs):
            if command[0] == "npx":
                return Mock(stdout=json.dumps(worker_names))
            scope = command[command.index("--env") + 1] if "--env" in command else None
            billing_key = [{"name": "PR_AGENT_OPENAI_API_KEY"}] if scope == billing_scope else []
            if command[1] == "variable":
                observed = repository_variables if scope is None else []
            else:
                observed = repository if scope is None else environment if scope == "production" else []
                observed = [*observed, *billing_key]
            return Mock(stdout=json.dumps(observed))
        return run

    assert provider_name_errors(run=provider()) == []
    assert provider_name_errors(run=provider(billing_scope="absent")) == []
    assert provider_name_errors(run=provider(worker_names=worker_missing)) == [
        "Cloudflare Worker lacks required secret names: ['WORKER_API_TOKEN']",
    ]
    assert provider_name_errors(run=provider(repository_variables=[{"name": "SONAR_TOKEN"}])) == [
        "GitHub repository variables has secret names in the wrong scope: ['SONAR_TOKEN']",
    ]
    assert provider_name_errors(run=provider(billing_scope=None)) == [
        "GitHub repository secrets has secret names in the wrong scope: ['PR_AGENT_OPENAI_API_KEY']",
    ]
    assert provider_name_errors(run=provider(billing_scope="production")) == [
        "GitHub production environment has secret names in the wrong scope: ['PR_AGENT_OPENAI_API_KEY']",
    ]


def test_rotation_uses_stdin_and_preserves_transition_order():
    calls = []
    def run(command, **kwargs):
        calls.append((command, kwargs))
        return Mock(returncode=0)
    response = Mock(status=204)
    opener = Mock(return_value=response)
    with patch("scripts.deployment.rotate_worker_api_token._command", side_effect=lambda name: name):
        rotate("owner/repo", run=run, opener=opener, token="n" * 64)
    assert [call[0][-2:] for call in calls] == [
        ["put", "WORKER_API_TOKEN_NEXT"],
        ["--repo", "owner/repo"],
        ["put", "WORKER_API_TOKEN"],
        ["delete", "WORKER_API_TOKEN_NEXT"],
    ]
    for command, kwargs in calls[:3]:
        assert "n" * 64 not in command
        assert kwargs["input"] == "n" * 64 + "\n"
    assert calls[3][1]["input"] == "y\n"
    assert [call.args[0].full_url for call in opener.call_args_list] == [
        PRODUCTION_WORKER_ORIGIN + "/api/internal/rotation-probe",
        PRODUCTION_WORKER_ORIGIN + "/api/internal/rotation-probe",
    ]
