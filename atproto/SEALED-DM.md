# Sealed DMs on a public firehose

The public firehose is a *pointer* network, not a payload network. Split the
message and both problems go away at once:

    pointer record  (social.ein.pipe.sealed)   → firehose, small, replicated everywhere
    EIN-wrapped blob (einh1_… / IPFS CID)      → DHT, content-addressed, fetch-from-anyone

## What the wire sees

| Visible | Hidden |
|---|---|
| `to` DID, optional `from` DID | message text |
| `alg: ein-wrap/1`, blobRef | attachments, subjects |
| `createdAt`, `thread` (opaque hash) | any content the wrap protects |
| size (optional, rounded) | — |

Privacy claim, stated honestly: **content private, metadata public.** Sealed
sender (omit `from`), size rounding, and delay batching are the mitigations for
the metadata; none of them is applied yet.

## Why this rearchitects the firehose

Today a relay must carry every event it wants readers to see. With this split,
the PDS only has to serve *pointers* — a few hundred bytes per message — and the
ciphertext lives where content addressing already scales:

1. **No dedicated hardware for the payload path.** Whoever holds a blob can serve
   it; DHT/IPFS peers replicate by hash, not by subscription.
2. **Complement, not replacement.** The Bluesky/Blacksky firehoses keep carrying
   public posts; ours carries sealed pointers. A reader subscribes to both and a
   message is complete only when pointer + blob resolve.
3. **Censorship shape changes.** A pointer can be refused by a PDS; the blob
   cannot be un-published, only un-replicated. That asymmetry is the point.
4. **Verification is free.** The pointer commits to the blob hash, so a recipient
   never trusts a peer — it hashes what it fetched.

## Non-negotiables

- **Only EIN-wrapped cryptography** (`alg: ein-wrap/1`). No ad-hoc schemes, no
  custom primitives, no plaintext fallback.
- The PDS never sees a key and never stores plaintext.
- A missing blob is a *held* message, not a lost one: pointer remains, fetch retries.

## Status (2026-12-27)

- Lexicon `social.ein.pipe.sealed` written: pointer-only, `alg` constrained.
- Blob store and wrap/unwrap path **not built yet**; `ein-wrap/1` implementation
  lives in the estate's wrap work, which must be used rather than re-invented.
- Nothing here is a privacy claim until a wrap round-trip is demonstrated.
