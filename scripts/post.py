"""Publish due, approved posts from calendar.json to Instagram.

Rules (safety first):
- Only posts with status "approved" whose date has arrived are published.
- At most max_posts_per_run posts per run.
- Before calling Instagram, the post is marked "publishing" and that is
  committed and pushed. If a run dies mid-way, the post stays "publishing"
  and is never retried automatically, so nothing gets posted twice.
- On success: "posted" with media id and link. On failure: "failed" with the
  reason. Failed posts are not retried; set them back to "approved" by hand.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.request

from graph import CONFIG, IG_ID, GraphError, get, post, scrub

ROOT = os.path.join(os.path.dirname(__file__), "..")
CAL = os.path.join(ROOT, "calendar.json")


def load():
    return json.load(open(CAL, encoding="utf-8"))


def save(cal, message):
    with open(CAL, "w", encoding="utf-8") as f:
        json.dump(cal, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    subprocess.run(["git", "add", "calendar.json"], cwd=ROOT, check=True)
    subprocess.run(["git", "commit", "-m", message], cwd=ROOT, check=True)
    subprocess.run(["git", "push"], cwd=ROOT, check=True)


def public_url(asset):
    """Public link to a media file that Instagram can download.

    Tries each base in config media_bases (GitHub Pages first, then the raw
    file link) and returns the first that answers.
    """
    errors = []
    for base in CONFIG["media_bases"]:
        url = base + asset
        try:
            req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status in (200, 206):
                    return r.geturl()
        except Exception as e:
            errors.append(f"{url}: {e}")
    raise RuntimeError("Media file not reachable: " + "; ".join(errors))


def wait_until_ready(container_id, kind):
    limit = 600 if kind in ("reel", "video", "carousel") else 120
    waited = 0
    while waited <= limit:
        s = get(container_id, fields="status_code,status")
        code = s.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the file: {s.get('status')}")
        time.sleep(15)
        waited += 15
    raise RuntimeError("Instagram took too long to process the file (10 min).")


def is_video(name):
    return name.lower().endswith((".mp4", ".mov"))


def tag_list(usernames):
    """Spread photo tags over the picture so they don't sit on top of each other."""
    spots = [(0.5, 0.5), (0.3, 0.6), (0.7, 0.6), (0.3, 0.3), (0.7, 0.3), (0.5, 0.8),
             (0.5, 0.2), (0.25, 0.75), (0.75, 0.75), (0.25, 0.45), (0.75, 0.45), (0.5, 0.65)]
    return json.dumps([{"username": u.lstrip("@"), "x": spots[i % len(spots)][0], "y": spots[i % len(spots)][1]}
                       for i, u in enumerate(usernames)])


def with_optional(make, extras, label):
    """Create a container with tags/collaborators; if Instagram refuses them, retry once without."""
    try:
        return make(**extras)
    except GraphError as e:
        if not extras:
            raise
        print(f"WARNING: {label}: Instagram refused tags/collaborators ({str(e.body)[:200]}); posting without them.")
        return make()


def create_container(p):
    caption = p.get("caption", "")
    kind = p.get("type", "reel")
    tags = [t for t in p.get("tags", []) if t]
    collabs = [c.lstrip("@") for c in p.get("collaborators", []) if c][:3]
    top = {"collaborators": json.dumps(collabs)} if collabs else {}

    if kind == "photo":
        extras = dict(top)
        if tags:
            extras["user_tags"] = tag_list(tags)
        return with_optional(lambda **x: post(f"{IG_ID}/media", image_url=public_url(p["asset"]), caption=caption, **x)["id"],
                             extras, p["id"])

    if kind == "carousel":
        children = []
        for i, a in enumerate(p["assets"][:10]):
            item_tags = p.get("slide_tags", {}).get(a) or (tags if i == 0 else [])
            if is_video(a):
                cid = post(f"{IG_ID}/media", media_type="VIDEO", video_url=public_url(a), is_carousel_item="true")["id"]
                wait_until_ready(cid, "video")
            else:
                extras = {"user_tags": tag_list(item_tags)} if item_tags else {}
                cid = with_optional(lambda **x: post(f"{IG_ID}/media", image_url=public_url(a), is_carousel_item="true", **x)["id"],
                                    extras, f"{p['id']} slide {i+1}")
            children.append(cid)
        return with_optional(lambda **x: post(f"{IG_ID}/media", media_type="CAROUSEL", children=",".join(children),
                                               caption=caption, **x)["id"], top, p["id"])

    params = dict(media_type="REELS", video_url=public_url(p["asset"]),
                  caption=caption,
                  share_to_feed="true" if p.get("grid", True) else "false")
    audio = p.get("audio_name", CONFIG.get("audio_name"))
    if audio:
        params["audio_name"] = audio
    if p.get("thumb_offset") is not None:
        params["thumb_offset"] = str(p["thumb_offset"])
    extras = dict(top)
    if tags:
        extras["user_tags"] = json.dumps([{"username": u.lstrip("@")} for u in tags])

    def make(**x):
        try:
            return post(f"{IG_ID}/media", **params, **x)["id"]
        except GraphError as e:
            # If Instagram refuses the audio name, try once more without it.
            # Safe: nothing has been published yet at this point.
            if "audio_name" in params and "audio" in str(e.body).lower():
                params.pop("audio_name")
                params["video_url"] = public_url(p["asset"])
                return post(f"{IG_ID}/media", **params, **x)["id"]
            raise
    return with_optional(make, extras, p["id"])


def publish(p):
    container = create_container(p)
    wait_until_ready(container, p.get("type", "reel"))
    media_id = post(f"{IG_ID}/media_publish", creation_id=container)["id"]
    link = None
    try:
        link = get(media_id, fields="permalink").get("permalink")
    except GraphError:
        pass
    return media_id, link


def main():
    now = dt.datetime.now(dt.timezone.utc)
    cal = load()
    due = [p for p in cal["posts"]
           if p.get("status") == "approved"
           and "instagram" in p.get("platforms", ["instagram"])
           and dt.datetime.fromisoformat(p["date"]) <= now]
    stuck = [p["id"] for p in cal["posts"] if p.get("status") == "publishing"]
    if stuck:
        print(f"WARNING: these posts were interrupted mid-publish and need a manual check: {stuck}")
    if not due:
        print("Nothing due.")
        return 0

    due.sort(key=lambda p: p["date"])
    failures = 0
    for p in due[: CONFIG.get("max_posts_per_run", 1)]:
        print(f"Publishing {p['id']} ({p.get('asset') or ', '.join(p.get('assets', []))})")
        p["status"] = "publishing"
        p["publishing_started"] = now.isoformat(timespec="seconds")
        save(cal, f"Publishing {p['id']}")
        try:
            media_id, link = publish(p)
            p["status"] = "posted"
            p["posted_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            p["media_id"] = media_id
            if link:
                p["permalink"] = link
            print(f"Posted {p['id']}: {link or media_id}")
            save(cal, f"Posted {p['id']}")
        except Exception as e:
            failures += 1
            p["status"] = "failed"
            p["error"] = scrub(e)[:500]
            print(f"FAILED {p['id']}: {p['error']}")
            save(cal, f"Failed {p['id']}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
