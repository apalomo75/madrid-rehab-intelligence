"""Shared postal keys, offline and independent of the viewer."""

import re
import unicodedata

KINDS = {
    "CL": "CALLE",
    "C": "CALLE",
    "AV": "AVENIDA",
    "AVDA": "AVENIDA",
    "PZ": "PLAZA",
    "PL": "PLAZA",
    "PZA": "PLAZA",
    "PS": "PASEO",
    "Pº": "PASEO",
    "P.º": "PASEO",
}


def text(value):
    if isinstance(value, str):
        return value.strip()
    import pandas as pd

    return "" if value is None or pd.isna(value) else str(value).strip()


def normalize(value):
    """Accent/case/space folding only; preserve name particles and punctuation."""
    return " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFD", text(value).upper())
            if unicodedata.category(c) != "Mn"
        ).split()
    )


def street_key(value):
    value = normalize(value)
    match = re.match(r"^(P\.º|\w+)(?:\s*[./]\s*|\s+)(.+)$", value)
    if match:
        kind, rest = match.groups()
        if kind in KINDS:
            value = KINDS[kind] + " " + rest
    return value


def number_key(value):
    value = normalize(value)
    return str(int(value)) if re.fullmatch(r"\d+", value) else value


def parse_query(street, number="", complement=""):
    """Only parse an anchored final integer (+ single letter/BIS); never ranges."""
    street = text(street)
    if not text(number):
        match = re.fullmatch(r"(.+?)[,\s]+(\d+)\s*([A-Za-z]|BIS)?", street, re.I)
        if match:
            street, number, suffix = match.groups()
            if suffix and complement and normalize(suffix) != normalize(complement):
                raise ValueError("Complementos contradictorios")
            complement = complement or suffix or ""
    match = re.fullmatch(r"(\d+)\s*([A-Za-z]|BIS)", text(number), re.I)
    if match:
        number, suffix = match.groups()
        if complement and normalize(suffix) != normalize(complement):
            raise ValueError("Complementos contradictorios")
        complement = complement or suffix
    return street_key(street), number_key(number), normalize(complement)


def portal_key(municipality, street, number="", qualifier="", *, block="", staircase="", portal=""):
    """Keep access components separate. Never parse an internal number as a street number."""
    if not text(number) and (
        re.search(r"\d.*\bPUERTA\b", normalize(street))
        or re.search(r"\b(BLOQUE|BLQ|BLOQ|ESCALERA|ESC|PORTAL|PTL|PISO)\b", normalize(street))
    ):
        raise ValueError("Acceso compuesto sin estructurar")
    via, num, suffix = parse_query(street, number, qualifier)
    if (
        not municipality
        or not via
        or not num.isdecimal()
        or not re.fullmatch(r"[A-Z]?|BIS", suffix)
    ):
        raise ValueError("Clave de portal incompleta")
    return (
        text(municipality),
        via,
        num,
        suffix,
        normalize(block),
        normalize(staircase),
        normalize(portal),
    )
