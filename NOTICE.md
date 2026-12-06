# Source provenance

PIDG SFT, SCDG preprocessing/schema validation/read-privilege checks and the recovery FSM derive from the existing industrial implementation. Public module/class names and English documentation now follow the paper. These files are renamed/adapted copies, not byte-identical copies. `PROVENANCE.csv` records original relative source paths, source hashes, release paths, release hashes and transformations.

The SFT import closure retains auxiliary helpers, while the public PIDG trainer enables only cross-entropy. The COUNT rewrite helper was extracted without private database settings. New package orchestration, small examples and validation tools are provided separately from historical experimental evidence.

Training messages derive from the frozen positive dataset; their bytes and order are unchanged. Source hashes are recorded in `data/pidg_train.manifest.json`. Upstream model and benchmark redistribution conditions remain to be confirmed. No model weights, credentials, private gateway or account mappings are bundled.
