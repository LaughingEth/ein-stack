# social.ein.vault.entry — pointer, not a payload

A vault record is **identity**: which vault, which title, which content hash,
who may decrypt. The secret itself never enters a repo, and note text only
enters as an EIN-wrapped blob reference (`blob`).

Rules:

1. **No plaintext secrets, no key material, no passwords** in any field.
2. `contentHash` is the entry's identity; recompute it from the payload at read
   time — never trust the stored value alone.
3. Off-mesh transport of the payload is by `blob` (EIN-wrapped). No cryptography
   outside the EIN wrap.
4. `public: false` by default. A pointer that leaks titles is still a leak.
5. `kind: secret` entries are never mirrored to public repos; `kind: note` may be,
   when the note itself is publishable.

Mapping: `vault.py md-put` writes the payload into the KDBX entry; this record
writes the pointer into the user's repo. Same content, two homes, one hash.
