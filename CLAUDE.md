# Claude Code review instructions

Review the exact pull-request head and treat this repository's deterministic checks as
authoritative. Report actionable findings with file and line references, explain the
failure mode, and distinguish confirmed defects from suggestions.

Preserve the repository's credential boundaries. Never request, print, copy, or modify
secrets, deployment credentials, publication credentials, scanner credentials, or
Worker tokens. Do not merge, deploy, push, alter branch protection, or change workflow
permissions. Claude review is advisory evidence and does not replace required checks or
maintainer approval.
