# Review repository scope

This repository provides the AegisSQL industrial-track source for review at [JasonJT23/AegisSQL](https://github.com/JasonJT23/AegisSQL). Its component names are Policy-Independent Dependency Grounding (PIDG) and Schema-Constrained Dependency Guard (SCDG).

## Available and external assets

- The source includes PIDG training code and supervision, SCDG, SQL API and database interfaces, tests, configuration templates, and five offline examples.
- The original industrial PIDG CE seed42 adapter is not included and has no confirmed public download URL in this repository. Obtain the original adapter from its authors or train a new adapter using the documented recipe. Research seed43 is not a substitute.
- Base-model weights, SQL API credentials and a restricted OceanBase service are external prerequisites. The base revision still requires confirmation against the recorded hashes.
- A project-wide license has not been selected; see `LICENSE_PENDING.md`. Model, benchmark and third-party material retain their original terms. Source notices and provenance are retained.
- This checkout does not establish real GPU inference/training, API-provider compatibility, restricted OceanBase integration, or reproduction of every historical E1–E4 table. Offline examples use explicit PIDG/SQL fixtures and real SQLite authorization.

`PROVENANCE.csv` records original project-relative source paths and hashes, current repository paths and hashes, and transformations. Code comments and explanatory docstrings were removed from this review copy; model-facing prompts and training data were preserved. Historical source identifiers in provenance describe lineage, not public component names. Only the required SFT loss-helper import closure is included; the public PIDG trainer enables cross-entropy only.

Original per-request outputs and caches are not included. Small new synthetic cases produce fresh outputs locally. Historical tables should only be claimed reproducible after the corresponding data/config/model and complete evaluation protocol are provided and tested.
