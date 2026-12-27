# ein-stack (mirror source)

Everything of ours that lives on Tangled, plus our ATProto and IMD software.
**Corpus excluded by design.** What is required for reproducibility is the
**names lists**, not the corpus.

## Layout
- `atproto/session-pipe/` — session pipe, superposition, wallet bridge, hosting (p$t)
- `atproto/lexicons/` — record shapes we publish
- `names/` — reserved-handle list (reproducibility input)
- `imd/` — IMD integration notes and manifests

## Reproducibility gate
A build is admitted only if: open licence · reproducible artefact hash · tests pass
from the repo alone. See `GATE.md`.

## Status
Private mirror. Public release waits on licence decision (owner) and 0.0.
