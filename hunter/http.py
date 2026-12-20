import json
import random
import time
import urllib.request

UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)


def _request(url, data=None, headers=None, timeout=30):
    h = {"User-Agent": UA, "Accept-Language": "cs,en;q=0.8"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    # Be polite: these are other people's servers and we only need a few pages.
    time.sleep(random.uniform(0.6, 1.4))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def final_url(url, timeout=30):
    """Where a link ends up after its redirects."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "cs,en;q=0.8"})
    time.sleep(random.uniform(0.3, 0.8))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.geturl()


def get_text(url, **kw):
    return _request(url, **kw)


def get_json(url, **kw):
    return json.loads(_request(url, **kw))


def post_json(url, payload, **kw):
    body = json.dumps(payload).encode()
    return json.loads(
        _request(url, data=body, headers={"Content-Type": "application/json"}, **kw)
    )
