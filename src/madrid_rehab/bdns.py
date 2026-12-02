"""Cliente acotado del SNPSAP, independiente de Streamlit."""

import json
import re
import time
from datetime import UTC, datetime
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from madrid_rehab.official_sources import SOURCES

OPENAPI = SOURCES["bdns_schema"]["url"]
BASE = "https://www.infosubvenciones.es/bdnstrans/api"
SEARCH = BASE + "/concesiones/busqueda"
PAGE_SIZE = 25
MAX_PAGES = 4


def normalize_nif(value):
    """Valida el control de NIF de entidades españolas, sin acreditar su identidad."""
    nif = re.sub(r"[\s-]", "", value.upper()).removeprefix("ES")
    if not re.fullmatch(r"[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]", nif):
        return None
    digits = [int(digit) for digit in nif[1:-1]]
    odd_sum = sum(sum(divmod(digit * 2, 10)) for digit in digits[::2])
    control = (-odd_sum - sum(digits[1::2])) % 10
    number, letter = str(control), "JABCDEFGHI"[control]
    accepted = number + letter
    if nif[0] in "ABEH":
        accepted = number
    elif nif[0] in "NPQRSW":
        accepted = letter
    return nif if nif[-1] in accepted else None


def utc_now():
    return datetime.now(UTC).isoformat(timespec="seconds")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class BDNSError(Exception):
    """Error con código seguro para publicar métricas sin identificadores."""


class BDNSClient:
    def __init__(self, opener=None, clock=time.monotonic, sleep=time.sleep):
        self.opener = opener or build_opener(NoRedirect()).open
        self.clock = clock
        self.sleep = sleep
        self.last_request = None
        self.requests = 0

    def request(self, endpoint, params):
        if self.last_request is not None:
            delay = 2 - (self.clock() - self.last_request)
            if delay > 0:
                self.sleep(delay)
        self.last_request = self.clock()
        self.requests += 1
        req = Request(endpoint + "?" + urlencode(params), headers={"Accept": "application/json"})
        try:
            with self.opener(req, timeout=20) as response:
                if response.headers.get_content_type() != "application/json":
                    raise BDNSError("respuesta_no_json")
                body = response.read(2 * 1024**2 + 1)
                if len(body) > 2 * 1024**2:
                    raise BDNSError("respuesta_excesiva")
                return json.loads(body, parse_float=Decimal)
        except HTTPError as exc:
            exc.close()
            raise BDNSError(f"http_{exc.code}") from None
        except (URLError, OSError):
            raise BDNSError("error_red") from None
        except (ValueError, RecursionError):
            raise BDNSError("json_invalido") from None

    def by_nif(self, nif):
        nif = normalize_nif(nif)
        if nif is None:
            raise BDNSError("nif_invalido")
        yield from self.pages({"nifCif": nif})

    def pages(self, filters):
        expected_total = None
        read = 0
        for page in range(MAX_PAGES):
            params = {
                **filters,
                "vpd": "GE",
                "page": page,
                "pageSize": PAGE_SIZE,
                "order": "codConcesion",
                "direccion": "asc",
            }
            result = self.request(SEARCH, params)
            if not isinstance(result, dict):
                raise BDNSError("pagina_invalida")
            rows = result.get("content")
            total = result.get("totalElements")
            last = result.get("last")
            if (
                result.get("number") != page
                or not isinstance(rows, list)
                or len(rows) > PAGE_SIZE
                or any(not isinstance(row, dict) for row in rows)
                or type(total) is not int
                or total < 0
                or type(last) is not bool
                or (expected_total is not None and total != expected_total)
            ):
                raise BDNSError("pagina_invalida")
            read += len(rows)
            if (last and read != total) or (not last and (not rows or read >= total)):
                raise BDNSError("paginacion_inconsistente")
            yield rows
            if last:
                return
            expected_total = total
        raise BDNSError("limite_paginas")
