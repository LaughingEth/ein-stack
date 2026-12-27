#!/usr/bin/env python3
"""Superposition wrapper for session pipe records.

Write fans out (repo record + local brick copy, same opId + content hash).
Read collapses: gather copies, verify hashes, record the observation.
Divergence is never resolved silently — it stays `open` and is reported.
"""
import hashlib, json, os, sys, urllib.request
from datetime import datetime, timezone

PDS = "https://pds.ein.place"
COLLECTION = "social.ein.superpose"
STORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store")
CREDS = {
    "mjl": "/home/hermes/.local/state/agent-847/mjl/account.json",
    "firehouse": "/home/hermes/.local/state/agent-847/firehouse/account.json",
}


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def h(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def _req(path, payload=None, token=None):
    url = PDS + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def login(name):
    c = json.load(open(CREDS[name]))
    s = _req("/xrpc/com.atproto.server.createSession",
             {"identifier": c["handle"], "password": c["password"]})
    return s["accessJwt"], s["did"]


def put(owner, op_id, kind, payload):
    """Fan the write out to both copies. Same opId, same payload hash."""
    tok, did = login(owner)
    payload_hash = h(payload)
    os.makedirs(STORE, exist_ok=True)
    op = {"opId": op_id, "kind": kind, "payloadHash": payload_hash, "payload": payload,
          "copies": ["repo", "store", "brick"], "state": "open",
          "writtenAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
    with open(os.path.join(STORE, op_id + ".json"), "w") as f:
        json.dump(op, f, sort_keys=True, indent=1)
    # Third copy: the brick. Named by our hash, so the filename is the check.
    brick_dir = os.path.join(STORE, "bricks")
    os.makedirs(brick_dir, exist_ok=True)
    brick_path = os.path.join(brick_dir, payload_hash + ".brick")
    import gzip
    with gzip.open(brick_path, "wt") as f:
        f.write(json.dumps({"format": "einbrick/1", "opId": op_id,
                            "sha256": payload_hash, "payload": payload}, sort_keys=True))
    r = _req("/xrpc/com.atproto.repo.putRecord",
             {"repo": did, "collection": COLLECTION, "rkey": op_id, "record": op}, token=tok)
    return {"opId": op_id, "payloadHash": payload_hash, "uri": r["uri"], "cid": r["cid"]}


def observe(owner, op_id):
    """Collapse: verify every copy agrees, then record the observation."""
    tok, did = login(owner)
    q = "/xrpc/com.atproto.repo.getRecord?repo=%s&collection=%s&rkey=%s" % (did, COLLECTION, op_id)
    rec = _req(q, token=tok)["value"]
    copies = {"repo": h(rec["payload"])}
    local_path = os.path.join(STORE, op_id + ".json")
    if os.path.exists(local_path):
        local = json.load(open(local_path))
        copies["store"] = h(local["payload"])
    brick_path = os.path.join(STORE, "bricks", rec["payloadHash"] + ".brick")
    if os.path.exists(brick_path):
        import gzip
        with gzip.open(brick_path, "rt") as f:
            brick = json.load(f)
        copies["brick"] = h(brick["payload"])
    agree = len(set(copies.values())) == 1
    if not agree:
        return {"opId": op_id, "state": "open", "collapsed": False,
                "conflict": copies, "payload": None,
                "note": "copies disagree — left superposed for the owner to resolve"}
    observed = dict(rec)
    observed["state"] = "observed"
    observed["observedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    observed["observedCopies"] = sorted(copies)
    _req("/xrpc/com.atproto.repo.putRecord",
         {"repo": did, "collection": COLLECTION, "rkey": op_id, "record": observed}, token=tok)
    return {"opId": op_id, "state": "observed", "collapsed": True,
            "payloadHash": copies["repo"], "copies": copies, "payload": rec["payload"]}


if __name__ == "__main__":
    if sys.argv[1] == "put":
        print(json.dumps(put(sys.argv[2], sys.argv[3], sys.argv[4], json.loads(sys.argv[5])), indent=1))
    elif sys.argv[1] == "observe":
        print(json.dumps(observe(sys.argv[2], sys.argv[3]), indent=1))
    else:
        sys.exit("usage: superpose.py put|observe ...")
