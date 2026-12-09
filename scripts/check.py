"""Connection check: confirms the token can see the Instagram account and publish.

Run from the "Check connection" workflow. Prints the username and publishing
quota, never the token.
"""
import json
import os
import sys
import urllib.request

from graph import IG_ID, GraphError, get, _token

# What is this token allowed to do? (never prints the token itself)
try:
    d = get("debug_token", input_token=_token()).get("data", {})
    print(f"INFO token type: {d.get('type')}  app: {d.get('app_id')} ({d.get('application')})  valid: {d.get('is_valid')}  expires: {d.get('expires_at') or 'never'}")
    print(f"INFO permissions: {', '.join(d.get('scopes', []))}")
    for g in d.get("granular_scopes", []):
        print(f"INFO   {g.get('scope')} -> {g.get('target_ids', 'all')}")
except GraphError as e:
    print(f"..  token details unavailable: {e}")
try:
    me = get("me", fields="id,name")
    print(f"INFO token belongs to: {me.get('name')} ({me.get('id')})")
except GraphError as e:
    print(f"..  me: {e}")
for path, fields in (("me/assigned_instagram_accounts", None), ("me/accounts", "name,instagram_business_account{id,username}")):
    try:
        r = get(path, **({"fields": fields} if fields else {}))
        print(f"INFO {path}: {r.get('data')}")
    except GraphError as e:
        print(f"..  {path}: {e.error.get('message', e)}")

ok = True
try:
    me = get(IG_ID, fields="username,media_count")
    print(f"OK  account: @{me.get('username')}  posts: {me.get('media_count')}")
except GraphError as e:
    ok = False
    print(f"FAIL  reading the account: {e}")
    err = e.error
    if err.get("code") == 190:
        print("      -> The token is invalid, expired or revoked. Generate a new system-user token and update the IG_ACCESS_TOKEN secret.")
    elif err.get("code") == 100:
        print("      -> The token works but can't see the account. In Business settings > System users, assign the Instagram account (full control) and the app to the system user.")

try:
    q = get(f"{IG_ID}/content_publishing_limit", fields="quota_usage,config")
    data = (q.get("data") or [{}])[0]
    total = (data.get("config") or {}).get("quota_total")
    print(f"OK  publishing allowed: used {data.get('quota_usage')} of {total} in the last 24h")
except GraphError as e:
    ok = False
    print(f"FAIL  publishing permission: {e}")
    print("      -> Make sure the token was generated with instagram_content_publish.")

cal = json.load(open(os.path.join(os.path.dirname(__file__), "..", "calendar.json")))
assets = sorted({p["asset"] for p in cal["posts"]})
from graph import CONFIG
for asset in assets:
    found = False
    for base in CONFIG["media_bases"]:
        url = base + asset
        try:
            req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                print(f"OK  media {asset}: {r.status} {r.headers.get('Content-Type')} via {base}")
                found = True
                break
        except Exception as e:
            print(f"..  media {asset}: not at {base} ({e})")
    if not found:
        ok = False
        print(f"FAIL  media {asset} is not reachable anywhere")

sys.exit(0 if ok else 1)
