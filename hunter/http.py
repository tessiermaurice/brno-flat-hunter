import gzip
import http.client
import json
import random
import time
import urllib.error
import urllib.request

UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)


def _request(url, data=None, headers=None, timeout=30):
    # gzip: smaller pages, and some sites drop long uncompressed answers half way.
    h = {"User-Agent": UA, "Accept-Language": "cs,en;q=0.8", "Accept-Encoding": "gzip"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    for attempt in (1, 2, 3):
        # Be polite: these are other people's servers and we only need a few pages.
        time.sleep(random.uniform(0.6, 1.4) * attempt)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                if "gzip" in (r.headers.get("Content-Encoding") or "").lower():
                    body = gzip.decompress(body)
                return body.decode("utf-8", errors="replace")
        except urllib.error.HTTPError:
            raise   # the site answered (404, 500...): asking again would not change it
        except (http.client.IncompleteRead, ConnectionError, TimeoutError, EOFError, gzip.BadGzipFile, urllib.error.URLError):
            if attempt == 3:
                raise   # a connection that keeps dropping is reported; a single drop is retried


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
