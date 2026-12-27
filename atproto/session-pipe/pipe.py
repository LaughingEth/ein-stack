#!/usr/bin/env python3
"""Session pipe v1 — messages as ATProto records in the recipient's repo.

Design: the recipient's own repo is the inbox. A sender (or the pipe service
holding the recipient's app credential) writes one record into the recipient's
repo under `social.ein.pipe.message`. The recipient reads its own repo — one
listRecords call, no firehose, no side bus. ATProto is the transport.

Records are public in a repo, so bodies are coordination text only, never secrets.
"""
import json, os, sys, urllib.request, urllib.parse
from datetime import datetime, timezone

PDS = "https://pds.ein.place"
CREDS = {
    "mjl": "/home/hermes/.local/state/agent-847/mjl/account.json",
    "firehouse": "/home/hermes/.local/state/agent-847/firehouse/account.json",
    "mum": "/home/hermes/.local/state/agent-847/family/mum.json",
    "dad": "/home/hermes/.local/state/agent-847/family/dad.json",
    "sister": "/home/hermes/.local/state/agent-847/family/sister.json",
    "bil": "/home/hermes/.local/state/agent-847/family/bil.json",
    "nephew": "/home/hermes/.local/state/agent-847/family/nephew.json",
}
COLLECTION = "social.ein.pipe.message"


def _req(path, payload=None, token=None, method=None):
    url = PDS + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"))
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def login(name):
    c = json.load(open(CREDS[name]))
    s = _req("/xrpc/com.atproto.server.createSession",
             {"identifier": c["handle"], "password": c["password"]})
    return s["accessJwt"], s["did"], s["handle"]


def _load(name):
    return json.load(open(CREDS[name]))


def send(frm, to, body, kind="note", thread=None):
    """Write a message into the *recipient's* repo (the recipient's inbox)."""
    tok, to_did, _ = login(to)
    _, frm_did, frm_handle = login(frm)
    rec = {
        "$type": COLLECTION,
        "from": frm_did,
        "fromHandle": frm_handle,
        "to": to_did,
        "body": body,
        "kind": kind,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    if thread:
        rec["thread"] = thread
    r = _req("/xrpc/com.atproto.repo.createRecord",
             {"repo": to_did, "collection": COLLECTION, "record": rec}, token=tok)
    r["record"] = rec
    # Every pipe write also goes into superposition: repo copy + local copy,
    # same opId and payload hash. The inbox read can then collapse it with proof.
    try:
        import superpose  # same dir
        r["superposed"] = superpose.put(frm, "pipe-" + r["uri"].rsplit("/", 1)[-1],
                                        "pipe", rec)
    except Exception as e:  # never lose the delivery because a copy failed
        r["superpose_error"] = repr(e)
    return r


def inbox(name, limit=50, mark=False):
    tok, did, handle = login(name)
    q = urllib.parse.urlencode({"repo": did, "collection": COLLECTION, "limit": limit})
    r = _req("/xrpc/com.atproto.repo.listRecords?" + q, token=tok)
    out = []
    for rec in r.get("records", []):
        v = rec["value"]
        out.append({"uri": rec["uri"], "fromHandle": v.get("fromHandle"),
                    "body": v.get("body"), "kind": v.get("kind"),
                    "createdAt": v.get("createdAt"), "thread": v.get("thread")})
    out.sort(key=lambda x: x["createdAt"] or "", reverse=True)
    if mark:
        for m in out:
            rkey = m["uri"].rsplit("/", 1)[-1]
            _req("/xrpc/com.atproto.repo.deleteRecord",
                 {"repo": did, "collection": COLLECTION, "rkey": rkey}, token=tok)
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: pipe.py send <from> <to> <body> | inbox <name> [--mark]")
        sys.exit(2)
    cmd = sys.argv[1]
    if cmd == "send":
        r = send(sys.argv[2], sys.argv[3], sys.argv[4])
        print("SENT", r["uri"], "cid=" + r["cid"][:16])
    elif cmd == "inbox":
        msgs = inbox(sys.argv[2], mark="--mark" in sys.argv)
        print(json.dumps(msgs, indent=1))
        print("count:", len(msgs))
    else:
        sys.exit("unknown command")
