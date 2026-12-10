"""HTTP GET with timeout, retries and backoff. Standard library only."""
import json
import time
import urllib.error
import urllib.request

USER_AGENT = "notstand-fetch/1.0"


class FetchError(Exception):
    """A source could not be fetched after all retries."""


def get_json(url, headers=None, timeout=60, retries=3, backoff=2.0,
             opener=urllib.request.urlopen, sleep=time.sleep):
    last = None
    for attempt in range(retries):
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
        try:
            with opener(request, timeout=timeout) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last = exc
            if attempt + 1 < retries:
                sleep(backoff * 2 ** attempt)
    raise FetchError(f"{url}: {last}")
