"""Snapshot the current Instagram profile and grid for the schedule page.

Writes profile + recent posts (with downloaded thumbnails, since Instagram's
image links expire) into the folder given as argv[1] (the media branch
checkout). Never writes the token.
"""
import json
import os
import sys
import urllib.request

from graph import IG_ID, GraphError, get

out = os.path.join(sys.argv[1], "grid")
os.makedirs(out, exist_ok=True)


def download(url, path):
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as f:
            f.write(r.read())
        return True
    except Exception as e:
        print(f"..  could not download {os.path.basename(path)}: {e}")
        return False


profile = get(IG_ID, fields="username,name,biography,followers_count,follows_count,media_count,profile_picture_url")
if profile.get("profile_picture_url") and download(profile["profile_picture_url"], os.path.join(out, "profile.jpg")):
    profile["picture"] = "grid/profile.jpg"
profile.pop("profile_picture_url", None)

fields = "id,media_type,media_product_type,thumbnail_url,media_url,permalink,timestamp,caption"
try:
    media = get(f"{IG_ID}/media", fields=fields + ",is_shared_to_feed", limit=30).get("data", [])
except GraphError:
    media = get(f"{IG_ID}/media", fields=fields, limit=30).get("data", [])

posts = []
for m in media:
    src = m.get("thumbnail_url") or m.get("media_url")
    name = f"{m['id']}.jpg"
    path = os.path.join(out, name)
    if src and (os.path.exists(path) or download(src, path)):
        thumb = f"grid/{name}"
    else:
        thumb = None
    posts.append({
        "id": m["id"],
        "type": m.get("media_product_type") or m.get("media_type"),
        "on_grid": m.get("is_shared_to_feed", True) if m.get("media_product_type") == "REELS" else True,
        "thumb": thumb,
        "permalink": m.get("permalink"),
        "timestamp": m.get("timestamp"),
        "caption": (m.get("caption") or "")[:120],
    })

json.dump({"profile": profile, "posts": posts}, open(os.path.join(out, "grid.json"), "w"), indent=1, ensure_ascii=False)
print(f"OK  @{profile.get('username')}: {len(posts)} posts saved")
