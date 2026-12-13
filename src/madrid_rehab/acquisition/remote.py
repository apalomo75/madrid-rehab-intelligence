"""Opt-in change checking for one previously verified open dataset."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .archive import Limits, preserve

SOURCE = "madrid-grants"
URL = "https://datos.madrid.es/dataset/300349-0-subvenciones/resource/300349-0-subvenciones-csv/download/300349-0-subvenciones-csv.csv"
METADATA = {
    "url": URL,
    "format": "csv",
    "periodicity": "monthly",
    "identifier": "id",
    "terms": "Ayuntamiento de Madrid, CC BY 4.0",
    "adapter": "session66_madrid_grants",
}


class SameHost(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if (
            urlsplit(newurl).hostname != urlsplit(URL).hostname
            or urlsplit(newurl).scheme != "https"
        ):
            raise ValueError("Redirect outside the reviewed HTTPS host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def remote(source: str, store: Path, download: bool = False, opener=None):
    if source != SOURCE:
        raise ValueError("Unknown reviewed public source")
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = store / f"{source}.json"
    previous = json.loads(path.read_bytes()) if path.exists() else {}
    saved = previous.get("download") or {}
    observed = previous.get("observed") or {}
    reference = saved if download else observed or saved
    headers = {}
    if reference.get("etag"):
        headers["If-None-Match"] = reference["etag"]
    if reference.get("last_modified"):
        headers["If-Modified-Since"] = reference["last_modified"]
    request = Request(URL, headers=headers, method="GET" if download else "HEAD")
    opener = opener or build_opener(SameHost()).open
    result = METADATA | previous | {"last_review": datetime.now(UTC).isoformat()}
    try:
        with opener(request, timeout=45) as response:
            observed = {
                "etag": response.headers.get("ETag"),
                "last_modified": response.headers.get("Last-Modified"),
            }
            can_compare = any(value and reference.get(key) for key, value in observed.items())
            result["status"] = (
                "unchanged"
                if can_compare and observed == reference
                else "changed"
                if can_compare
                else "unknown_no_prior_validator"
            )
            if download:
                content_type = response.headers.get("Content-Type", "")
                if "html" in content_type.casefold():
                    raise ValueError("Expected CSV, received HTML")
                sha, size = preserve(response, store, Limits().member)
                result["status"] = "unchanged" if sha == saved.get("sha256") else "downloaded"
                result["download"] = observed | {
                    "sha256": sha,
                    "bytes": size,
                    "date": result["last_review"],
                }
            result["observed"] = observed
    except HTTPError as exc:
        result["status"] = "unchanged" if exc.code == 304 else f"http_{exc.code}"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    temp.chmod(0o600)
    temp.replace(path)
    return result
