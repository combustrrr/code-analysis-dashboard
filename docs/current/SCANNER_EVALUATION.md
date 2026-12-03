# Additive scanner evaluation

Status: **Wave 1 measured; Wave 2 evaluation required for catalog 2026.12.1**

On 2026-12-02, the six new credentialless adapters were executed twice against the
seeded corpus and once against the held-out corpus on Windows/Python 3.12. The exact
pins, sanitized native output, and normalized findings were used. All six passed the
promotion thresholds: seeded recall 1.0, zero held-out findings, reproducible finding
identities, and no credentials.

| Channel | Pin | Seeded findings | Held-out findings | Peak RSS | Slowest run |
| --- | --- | ---: | ---: | ---: | ---: |
| `ext-pip-audit` | 2.10.1 | 37 | 0 | 177.3 MiB | 11.34 s |
| `ext-detect-secrets` | 1.5.0 | 1 | 0 | 48.5 MiB | 0.72 s |
| `ext-yamllint` | 1.38.0 | 1 | 0 | 33.9 MiB | 0.26 s |
| `ext-actionlint` | 1.7.12 | 1 | 0 | 43.1 MiB | 0.18 s |
| `ext-shellcheck` | 0.11.0 | 2 | 0 | 35.9 MiB | 0.12 s |
| `ext-retirejs` | 6.1.2 | 7 | 0 | 225.3 MiB | 1.72 s |

These measurements validate adapter behavior on a bounded corpus; they are not a
population-wide precision estimate. Resource values are host-specific regression
evidence. The job contract limits network use to package installation and advisory
databases; this run recorded the policy but did not packet-capture destinations.

## Wave 2 additive candidates

Catalog `2026.12.1` adds evaluation cases for eight independent engines: mypy 2.4.1,
Pylint 4.1.5, deptry 0.25.1, basedpyright 1.40.2, Oxlint 1.96.0, Biome 2.6.10,
Knip 6.50.0, and lockfile-lint 5.1.1. They cover Python type and quality analysis,
Python and JavaScript dependency hygiene, independent JavaScript/TypeScript parsers,
and lockfile transport/registry policy. Overlap is an intended corroboration signal.

These candidates are not production-adopted merely because they are registered. The
same seeded/held-out harness must prove recall, zero held-out findings, repeatable
identities, bounded resources, exact pins, and no credentials on hosted Linux before
the protected tooling promotion updates project membership. Windows Application
Control may block downloaded native executables, so hosted Linux is the authoritative
native-binary compatibility environment; that limitation must not be converted into a
passing local result.

The harness is the reproducible evidence source. A candidate is rolled back or withheld
when any threshold fails, a parser loses determinism, credentials become necessary,
the exact pin cannot be installed, native evidence exceeds its bound, or license review
changes. New corpora must add cases without weakening existing expectations.
