"""Small helper for the Instagram Graph API (Unified Login, graph.facebook.com).

The access token is read from the IG_ACCESS_TOKEN environment variable
(a GitHub Actions secret). It is never printed: every error message is
scrubbed before it reaches the log.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

CONFIG = json.load(open(os.path.join(os.path.dirname(__file__), "..", "config.json")))
API = f"https://graph.facebook.com/{CONFIG['graph_version']}"
IG_ID = CONFIG["ig_user_id"]


def _token():
    t = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not t:
        raise SystemExit("IG_ACCESS_TOKEN secret is missing.")
    return t


def scrub(text):
    t = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    text = str(text)
    if t:
        text = text.replace(t, "[token]")
    return text


class GraphError(Exception):
    def __init__(self, status, body):
        self.status = status
        self.body = body
        try:
            self.error = json.loads(body).get("error", {})
        except Exception:
            self.error = {}
        super().__init__(scrub(f"HTTP {status}: {body}"))


def _call(method, path, params=None):
    params = dict(params or {})
    params["access_token"] = _token()
    url = f"{API}/{path.lstrip('/')}"
    data = None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise GraphError(e.code, e.read().decode(errors="replace")) from None


def get(path, **params):
    return _call("GET", path, params)


def post(path, **params):
    return _call("POST", path, params)
