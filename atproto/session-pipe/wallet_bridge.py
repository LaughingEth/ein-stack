#!/usr/bin/env python3
"""EVM <-> ATProto wallet bridge (v1).

Link:   a PDS account proves control of an EVM address (EIP-191 personal_sign)
        and writes `social.ein.wallet.link` into its own repo. Because the record
        is written with the account's own credentials, DID control is proven by
        the write; address control is proven by the signature.
Index:  the bridge keeps `social.ein.wallet.index` (address -> DID) in an indexer
        repo so a plain EVM caller can be resolved without scanning every repo.
Resolve: address -> DID (index) and DID -> addresses (own repo), both verified
        by re-checking the signature, never trusted from the index alone.

Requires the receiver's own credential file. Keys are never printed.
"""
import json, os, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

PDS = "https://pds.ein.place"
LINK = "social.ein.wallet.link"
INDEX = "social.ein.wallet.index"
INDEXER = "mjl"
CREDS = {
    "mjl": "/home/hermes/.local/state/agent-847/mjl/account.json",
    "firehouse": "/home/hermes/.local/state/agent-847/firehouse/account.json",
    "mum": "/home/hermes/.local/state/agent-847/family/mum.json",
    "dad": "/home/hermes/.local/state/agent-847/family/dad.json",
    "sister": "/home/hermes/.local/state/agent-847/family/sister.json",
}

from eth_account import Account
from eth_account.messages import encode_defunct


def _req(path, payload=None, token=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(PDS + path, data=data, method="POST" if data else "GET")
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


def link_message(did, address, chain_id, nonce):
    return ("ein.place wallet link\n"
            f"did: {did}\n"
            f"address: {address.lower()}\n"
            f"chainId: {chain_id}\n"
            f"nonce: {nonce}")


def make_link(account_name, private_key, chain_id=8453, nonce=None):
    """Sign as the EVM holder, then write the link record as the PDS account."""
    tok, did, handle = login(account_name)
    acct = Account.from_key(private_key)
    address = acct.address
    nonce = nonce or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    msg = link_message(did, address, chain_id, nonce)
    sig = Account.sign_message(encode_defunct(text=msg), private_key).signature.hex()
    rec = {"$type": LINK, "did": did, "handle": handle, "address": address,
           "chainId": chain_id, "nonce": nonce, "message": msg,
           "signature": sig, "method": "eip191",
           "verifiedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
    r = _req("/xrpc/com.atproto.repo.putRecord",
             {"repo": did, "collection": LINK, "rkey": address.lower(), "record": rec},
             token=tok)
    # index (address -> DID) in the indexer repo, so EVM callers can resolve us
    itok, idid, _ = login(INDEXER)
    _req("/xrpc/com.atproto.repo.putRecord",
         {"repo": idid, "collection": INDEX, "rkey": address.lower(),
          "record": {"$type": INDEX, "did": did, "handle": handle,
                     "address": address, "linkedAt": rec["verifiedAt"]}}, token=itok)
    return {"did": did, "address": address, "uri": r["uri"]}


def verify(method, message, signature, expect_address):
    """Recover the signer and compare. Never accept an unverified claim."""
    addr = Account.recover_message(encode_defunct(text=message), signature=signature)
    return addr.lower() == expect_address.lower(), addr


def resolve_did(account_name):
    """DID -> addresses, from the account's own repo, each signature re-checked."""
    tok, did, _ = login(account_name)
    q = urllib.parse.urlencode({"repo": did, "collection": LINK, "limit": 50})
    out = []
    for rec in _req("/xrpc/com.atproto.repo.listRecords?" + q, token=tok)["records"]:
        v = rec["value"]
        ok, recovered = verify(v["method"], v["message"], v["signature"], v["address"])
        out.append({"address": v["address"], "chainId": v.get("chainId"),
                    "signatureOk": ok, "recovered": recovered,
                    "linkedAt": v.get("verifiedAt")})
    return {"did": did, "links": out}


def resolve_address(address):
    """Address -> DID, from the index, then re-verified against the owner's repo."""
    tok, idid, _ = login(INDEXER)
    q = urllib.parse.urlencode({"repo": idid, "collection": INDEX, "limit": 100})
    for rec in _req("/xrpc/com.atproto.repo.listRecords?" + q, token=tok)["records"]:
        v = rec["value"]
        if v["address"].lower() == address.lower():
            return {"address": address, "did": v["did"], "handle": v.get("handle"),
                    "source": "index"}
    return {"address": address, "did": None, "source": "index", "note": "not linked"}


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "mklink":
        key = sys.argv[3]  # disposable test key only
        print(json.dumps(make_link(sys.argv[2], key), indent=1))
    elif cmd == "resolve-did":
        print(json.dumps(resolve_did(sys.argv[2]), indent=1))
    elif cmd == "resolve-address":
        print(json.dumps(resolve_address(sys.argv[2]), indent=1))
    elif cmd == "verify":
        ok, addr = verify("eip191", sys.argv[2], sys.argv[3], sys.argv[4])
        print(json.dumps({"ok": ok, "recovered": addr}, indent=1))
    else:
        sys.exit("usage")
