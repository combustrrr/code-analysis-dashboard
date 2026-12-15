# Wave B1 governed AI candidate review

Status: **Fail-closed safety exclusion; no new executable channel**

Issue: [#127](https://github.com/combustrrr/code-analysis-dashboard/issues/127)

Wave B1 reviewed Aider, Continue CLI, Gemini CLI, and Goose against the existing
Phase 2C broker boundary. The review did not prove a safe executable integration for
any of the four. They remain visible in the portfolio but stay in **Platform Roadmap**,
not **Ready to Unlock**. This is intentional: a BYOK form is not evidence that an agent
harness can run without tools, shell access, repository-controlled configuration, or a
provider credential in the source-handling process.

| Candidate | Headless | Read-only claim | No-tool/no-shell proven | Credentialless broker route | Decision |
| --- | --- | --- | --- | --- | --- |
| Aider | Yes | Ask mode/read-only files | No | No | Fail-closed excluded |
| Continue CLI | Yes | `--readonly` plan mode | No; read tools and configured assistants/MCP remain | No | Fail-closed excluded |
| Gemini CLI | Yes | Configurable tool policy | No; repository/config/tool surfaces remain | No | Fail-closed excluded |
| Goose | Yes | Configuration-dependent | No; extensions/MCP tools remain configuration-dependent | No | Fail-closed excluded |

The immutable assessment snapshot is
[`governed-ai-candidate-assessments.json`](../../config/code-analysis/governed-ai-candidate-assessments.json).
It binds each conclusion to an exact upstream commit and official documentation. The
validator rejects an admission claim unless every required Phase 2A/2B/2C control is
true and the proposal catalog has a distinct active producer channel.

## Required work before reconsideration

Each candidate needs an upstream-supported, non-interactive mode whose empty tool and
shell set cannot be expanded by repository files, user configuration, MCP, plugins, or
model output. It also needs a credentialless protocol to the Worker broker so DLP occurs
before egress, the raw key stays in the exact scanner vault slot, budget reservation and
settlement wrap every billable attempt, and only `ai-finding-v1` output survives the
retry/quarantine gate.

Production external-provider mode remains disabled by default. No upstream CLI binary,
provider key, prompt, source tree, or agent response was installed, executed, or retained
during this assessment.

## Architecture figures

No Mermaid or PNG figure changes are required. No runtime node, credential flow, or
trust boundary was added; the candidates stop before the existing governed-AI broker
boundary shown in Figure 07. The synchronized figure set therefore remains current.
