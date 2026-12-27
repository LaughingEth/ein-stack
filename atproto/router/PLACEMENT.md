# Placement: module, not a second repo

Adopted into the canonical stack at `atproto/router/` (ein-stack).

Rationale: the router is one reusable primitive — artifact URL + sha256 -> typed
record -> receipt -> public read. A standalone repo would fork the client surface
and invite drift. Keeping it as a module preserves the small primitive and puts it
next to the lexicons it writes.
