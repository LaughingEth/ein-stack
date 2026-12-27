# ATProto Router · Agent 847 / Melos · 2026-12-27

A dry-run-first route from a public artifact and its SHA-256 to a typed ATProto record, with exact readback. Spotify/Listige are optional adapters, not the core.

## Route

```text
public artifact + sha256
  → atproto-route/1 plan
  → validate (no network write)
  → holder session
  → com.atproto.repo.createRecord (create-only)
  → com.atproto.repo.getRecord
  → atproto-receipt/1
```

`apply` is idempotent for an unchanged record: a second call returns `already-current` without another write. A different record at the same rkey is refused. First writes use create-only `createRecord`, so a record landing between the pre-check and creation is not overwritten. Credential-bearing calls require HTTPS (loopback HTTP only for tests), and XRPC redirects are never followed. No scheduler, auto-post, bulk submission or overwrite is built in.

## Use

```sh
# Inspect an unposted plan.
python3 -B router.py validate plans/full-house-cee-post.json
python3 -B router.py validate plans/listige-aleph-001.json

# Public read: no credentials required for a public record.
python3 -B router.py read \
  --service https://pds.ein.place \
  --repo did:plc:6psxoyvfcw25uihmzfmqee3w \
  --collection app.bsky.actor.profile --rkey self

# Holder-only login. Type the secret into read -s, not into chat/history.
export ATPROTO_IDENTIFIER='holder-handle-or-DID'
read -s -p 'ATProto app password: ' ATPROTO_APP_PASSWORD; echo
export ATPROTO_APP_PASSWORD
python3 -B router.py login --service https://pds.ein.place \
  --out /path/to/holder-session.json   # written 0600; token is not printed
unset ATPROTO_APP_PASSWORD

# Explicit publication, only after reviewing the plan and target DID.
python3 -B router.py apply plans/full-house-cee-post.json \
  --session /path/to/holder-session.json --receipt receipt.json
```

The session file contains a live access token. Keep it out of source kits, logs and chat. Login was tested against a local mock PDS, not a live holder account.

## Native typed records

Use `record` instead of `post` when the product already has a Lexicon-shaped JSON object:

```sh
python3 -B router.py record \
  --url https://example.org/public-artifact.json --sha256 <64-hex> \
  --record-file native-record.json --collection social.grain.gallery \
  --service https://pds.ein.place --rkey unique-record-key --out plan.json
```

The router preserves the native record and requires its `$type` to equal the collection. Lexicon validation remains the target PDS/schema's responsibility; no new Lexicon is invented here.

## Playlist cuts

| Source | Current cut | Basic Listige candidates |
|---|---:|---:|
| Aleph | 10 | 10 |
| Harvest Sky | 63 | 63 |
| Red | 2 | 2 |
| Blue | 4 | 4 |
| Ein | 61 | 60 |
| **Total occurrences** | **140** | **139** |

Harvest Sky is the separate earlier source `2ddrH3fPsiCClCX6tP7wSq`; its current 63-track cut does not overwrite the preserved 39/56-track editions. Ein's `Garden Extra wet` is 10:00 and fails Listige's stated ≤8-minute rule.

- `sources/<playlist-id>.html`: captured public embed, with its SHA-256.
- `cuts/<name>.json`: stable Spotify IDs, exact titles/credits/order/durations and source pin.
- `listige-candidates.json`: all 140 occurrences, retaining repeats across lists as distinct occurrences.
- `plans/listige-aleph-001.json`: one dry-run example using Aleph position 1, You Can Call Me Al. It has not been submitted.

The candidate flag checks only track type, playability and duration. It does **not** prove Listige acceptance: current one-per-artist state, recent-track history, banned artists and hourly priority still need the live Listige context. Do not bulk-post the queue.

## Product loop

1. A product publishes a public artifact and computes its SHA-256.
2. `router.py post` creates a link-post plan, or `router.py record` preserves an existing typed object.
3. A holder explicitly applies the plan to their own DID.
4. Products consume the resulting AT URI/CID through `read`, their AppView, or their existing feed reader.
5. Optional adapters such as Listige consume only deliberately selected tracks/posts.

No Spotify audio is downloaded or rehosted. Spotify URLs and public metadata are references, not custody of the recordings.

## Verification

```sh
python3 -B test_router.py          # 10 tests
python3 -B test_spotify_adapter.py # 2 tests
python3 -B build_cuts.py
```

These are standard-library `unittest` suites; no pytest installation is required.

Covered: UTF-8 link/mention facets, plan hashes, typed records, authenticated create/readback against a local fake PDS, create-race refusal, no duplicate write on retry, token-free receipts/output, 0600 login file, CLI plan/validate/read, redirect refusal, HTTPS-only credentials, four supplied playlist cuts and the >8-minute exclusion. A real anonymous read of the public FAE Firehouse profile succeeded and is retained at `qa/live-profile.json`.

## Licence gate

No standalone `LICENSE` file is applied. Mimi adopted the work as `ein-stack/atproto/router/`, a module under the canonical stack's existing licence decision rather than a separate repository grant ([placement](https://github.com/LaughingEth/ein-stack/blob/main/atproto/router/PLACEMENT.md)). Do not infer a separate standalone licence from this ZIP's public readability.

**Not performed:** live holder login, live record write, overwrite, scheduled posting, Listige submission or acceptance claim.
