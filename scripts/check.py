"""Connection check: confirms the token can see the Instagram account and publish.

Run from the "Check connection" workflow. Prints the username and publishing
quota, never the token.
"""
import sys

from graph import IG_ID, GraphError, get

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

sys.exit(0 if ok else 1)
