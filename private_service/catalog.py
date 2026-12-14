"""Read only explicitly enabled, reviewed projections. Never open S74 or reports."""

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

TOOLS = json.loads((Path(__file__).resolve().parents[1] / "web/app/tools.json").read_text())
LABELS = {
    "parcels": "Parcelas estudiadas",
    "buildings": "Edificios identificados",
    "professionals": "Fichas de empresas y profesionales",
    "works": "Referencias a obras e inspecciones",
    "grants": "Referencias a ayudas y programas",
    "towns": "Municipios investigados",
    "sources": "Fuentes consultadas",
    "confirmed": "Relaciones confirmadas",
    "pending": "Posibles coincidencias pendientes de comprobar",
}


def fold(text):
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if c not in ("\u0301", "\u0308")
    ).replace("n\u0303", "n~")


def municipalities(rows):
    if len(rows) != 179 or len({r["code"] for r in rows}) != 179:
        raise ValueError("Directorio municipal incompleto")
    for row in rows:
        if (
            set(row) != {"code", "name"}
            or not re.fullmatch("28[0-9]{3}", row["code"])
            or not row["name"].strip()
        ):
            raise ValueError("Identidad municipal inválida")
    return sorted(rows, key=lambda row: fold(row["name"]))


def figures(items):
    for key, item in items.items():
        if key not in LABELS or set(item) != {"count", "date", "area", "basis"}:
            raise ValueError("Indicador sin revisar")
        date.fromisoformat(item["date"])
        if (
            type(item["count"]) is not int
            or item["count"] < 0
            or not all(
                isinstance(item[k], str) and 0 < len(item[k].strip()) <= 300
                for k in ("area", "basis")
            )
        ):
            raise ValueError("Falta ámbito o composición")
    return items


def projection(directory, name):
    if not directory:
        return None
    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("Se necesita un directorio privado absoluto")
    path = root / (name + ".json")
    if not path.exists():
        return None
    if path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError("Proyección no válida")
    data = json.loads(path.read_text())
    return {"municipalities": municipalities, "figures": figures}[name](data)
