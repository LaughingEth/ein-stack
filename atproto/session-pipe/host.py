#!/usr/bin/env python3
"""Hosting: an EVM wallet signs in, gets a permanent DID, and mints its p$t.

Two classes, one bridge:
  hosted  — EVM-only user. Wallet login -> account created on our PDS (permanent
            did:plc) -> wallet.link written -> p$t minted (required).
  native  — existing ATProto DID. Links an EVM address; p$t is optional.

p$t = `social.ein.hosting.token`: the proof-of-tenancy for a hosted account.
The account's own key stays with the PDS user; the bridge never keeps it.
"""
import json, os, secrets, string, sys, urllib.request
from datetime import datetime, timezone

PDS = "https://pds.ein.place"
DOMAIN = "ein.place"
TOKEN = "social.ein.hosting.token"
CRED_DIR = "/home/hermes/.local/state/agent-847/hosted"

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


def _pw(n=32):
    a = string.ascii_letters + string.digits
    return "".join(secrets.choice(a) for _ in range(n))


def host_login_message(address, nonce):
    return f"ein.place hosting login\naddress: {address.lower()}\nnonce: {nonce}"


def host(private_key, email=None, chain_id=8453):
    """EVM wallet -> permanent DID on our PDS -> p$t."""
    acct = Account.from_key(private_key)
    address = acct.address
    nonce = secrets.token_hex(16)
    # 1. prove the wallet (the signature is the login)
    msg = host_login_message(address, nonce)
    sig = Account.sign_message(encode_defunct(text=msg), private_key).signature.hex()
    if Account.recover_message(encode_defunct(text=msg), signature=sig).lower() != address.lower():
        raise SystemExit("wallet signature did not verify")
    # 2. permanent account: handle from the address, password kept 0600
    handle = "w" + address[2:10].lower() + "." + DOMAIN
    password = _pw()
    acc = _req("/xrpc/com.atproto.server.createAccount",
               {"handle": handle, "password": password,
                **({"email": email} if email else {})})
    did = acc["did"]
    os.makedirs(CRED_DIR, exist_ok=True)
    path = os.path.join(CRED_DIR, handle + ".json")
    with open(path, "w") as f:
        json.dump({"did": did, "handle": handle, "password": password,
                   "address": address, "createdAt": datetime.now(timezone.utc).isoformat()}, f)
    os.chmod(path, 0o600)
    # 3. link record inside the new account's own repo
    tok = acc["accessJwt"]
    lmsg = (f"ein.place wallet link\ndid: {did}\naddress: {address.lower()}\n"
            f"chainId: {chain_id}\nnonce: {nonce}")
    lsig = Account.sign_message(encode_defunct(text=lmsg), private_key).signature.hex()
    link = {"$type": "social.ein.wallet.link", "did": did, "handle": handle,
            "address": address, "chainId": chain_id, "nonce": nonce,
            "message": lmsg, "signature": lsig, "method": "eip191",
            "verifiedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
    _req("/xrpc/com.atproto.repo.putRecord",
         {"repo": did, "collection": "social.ein.wallet.link",
          "rkey": address.lower(), "record": link}, token=tok)
    # 4. p$t — proof of tenancy, required for hosted accounts
    pst = {"$type": TOKEN, "did": did, "handle": handle, "address": address,
           "chainId": chain_id, "class": "hosted", "permanent": True,
           "tokenId": "p$t-" + secrets.token_hex(8),
           "issuedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
           "policy": {"linkOptional": False, "revocable": False}}
    _req("/xrpc/com.atproto.repo.putRecord",
         {"repo": did, "collection": TOKEN, "rkey": "self", "record": pst}, token=tok)
    return {"did": did, "handle": handle, "address": address,
            "p$t": pst["tokenId"], "credentials": path}


def token_for(handle):
    """Native ATProto account: optional p$t, so a good citizen can host too."""
    cred = os.path.join(CRED_DIR, handle + ".json")
    c = json.load(open(cred))
    s = _req("/xrpc/com.atproto.server.createSession",
             {"identifier": c["handle"], "password": c["password"]})
    tok, did = s["accessJwt"], s["did"]
    pst = {"$type": TOKEN, "did": did, "handle": handle, "class": "native",
           "permanent": True, "tokenId": "p$t-" + secrets.token_hex(8),
           "issuedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
           "policy": {"linkOptional": True, "revocable": True}}
    _req("/xrpc/com.atproto.repo.putRecord",
         {"repo": did, "collection": TOKEN, "rkey": "self", "record": pst}, token=tok)
    return pst


if __name__ == "__main__":
    if sys.argv[1] == "host":
        print(json.dumps(host(sys.argv[2]), indent=1))
    elif sys.argv[1] == "token":
        print(json.dumps(token_for(sys.argv[2]), indent=1))
    else:
        sys.exit("usage: host.py host <disposable-key> | token <handle>")
