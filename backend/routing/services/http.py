"""Shared HTTP session with retries for the third-party APIs."""

from __future__ import annotations

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class UpstreamError(Exception):
    """A third-party API (routing, weather, geocoding) failed or returned no usable data."""

    def __init__(self, service: str, message: str):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.message = message


def build_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        # A slow server is not retried: each attempt would wait out the full read
        # timeout and the user would see a hung request. Callers fall back instead.
        read=0,
        backoff_factor=0.8,
        # 429 is not retried: waiting out a quota window would hang the request.
        status_forcelist=(500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "POST"}),
        respect_retry_after_header=False,  # never sleep on a server-chosen delay
    )
    adapter = HTTPAdapter(max_retries=retry, pool_maxsize=16)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers["User-Agent"] = settings.HTTP_USER_AGENT
    return session


_session: requests.Session | None = None


def session() -> requests.Session:
    global _session
    if _session is None:
        _session = build_session()
    return _session
