"""Минимальный HTTP-клиент на stdlib (без requests)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Optional


class HttpError(Exception):
    def __init__(self, status: int, body: str, url: str = ""):
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status} {url}: {body[:500]}")


def _request(url: str, payload: Optional[dict] = None,
             headers: Optional[dict] = None, timeout: int = 60) -> Any:
    data = None
    req_headers = {"Accept": "application/json", "User-Agent": "ARM/1.0"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers["Content-Type"] = "application/json; charset=utf-8"
    if headers:
        req_headers.update(headers)

    req = urllib.request.Request(url, data=data, headers=req_headers,
                                 method="POST" if payload is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise HttpError(e.code, body, url) from None
    except urllib.error.URLError as e:
        raise ConnectionError(f"Нет связи с {url}: {e.reason}") from None

    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"_raw": raw}


def get_json(url: str, headers: Optional[dict] = None, timeout: int = 30) -> Any:
    return _request(url, None, headers, timeout)


def post_json(url: str, payload: dict, headers: Optional[dict] = None,
              timeout: int = 60) -> Any:
    return _request(url, payload, headers, timeout)
