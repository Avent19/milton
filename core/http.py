"""Shared web-request helper: retries automatically when a site is busy or flaky."""
import logging

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

_retry = Retry(
    total=4,
    backoff_factor=1.5,                     # waits about 3s, 6s, 12s between tries
    status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=None,                   # retry GET and POST
    respect_retry_after_header=True,        # obey "slow down" requests from the site
)
_session = requests.Session()
_session.mount("https://", HTTPAdapter(max_retries=_retry))
_session.mount("http://", HTTPAdapter(max_retries=_retry))


def get(url, **kwargs):
    kwargs.setdefault("timeout", 20)
    return _session.get(url, **kwargs)


def post(url, **kwargs):
    kwargs.setdefault("timeout", 30)
    return _session.post(url, **kwargs)
