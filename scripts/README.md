# Analysis Service Scripts

Python implementation for discovery, scanner execution, normalization, provenance,
publication, workflow generation, and verification.

Administrative registration utilities live separately in `deployment/`; they are not
part of scanner execution or Worker runtime.

`code_analysis/` intentionally keeps stable top-level compatibility entry points
because GitHub Actions and trusted profiles invoke these paths directly. The logical
layers are documented in `code_analysis/README.md` and `config/code-analysis/service-layout.json`;
do not physically move a script without updating every workflow, profile, test, and
immutable source reference in the same change.

Use the package modules from the repository root. Generated workflows 11 and 12 must
be produced by `generate_source_workflow.py`, not edited manually.

`code_analysis/maintenance_health.py` evaluates the versioned maintenance policy using
GitHub metadata only. It is operational monitoring code: it does not execute analyzed
source and must never receive scanner, vendor, or publication credentials.

`code_analysis/configure_sonar_new_code.py` is a protected provider-governance helper,
not a scanner. It performs the documented two-step SonarQube Cloud new-code update,
verifies the bounded result, restores the previous values after a partial failure, and
emits only secret-free operational evidence.
