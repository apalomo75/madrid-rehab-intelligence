"""Offline gate for immutable, self-contained Docker contexts. Never calls a host."""

import argparse
import json
from pathlib import Path
import shutil
import os

from .session75c import PUBLIC_PIN, checked, require, sha

FILES = {
    "Dockerfile",
    "catalogue/public.sqlite",
    "catalogue/manifest.json",
    "src/madrid_rehab/__init__.py",
    "src/madrid_rehab/postal_keys.py",
    "api/__init__.py",
    "api/main.py",
    "api/catalog.py",
    "api/spatial.py",
    "api/requirements.lock",
}
WEB = {
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "next.config.mjs",
    "app/layout.tsx",
    "app/page.tsx",
    "app/style.css",
    "app/data.ts",
    "app/Map.tsx",
    "app/Access.tsx",
    "app/tools.json",
    "app/Energy.tsx",
    "app/ParcelTiles.ts",
}


def verify(folder, expected):
    require(not folder.is_symlink(), "No usar alias como origen")
    checked(folder / "publication_manifest.json", expected)
    doc = json.loads((folder / "publication_manifest.json").read_text())
    root = folder / "beta"
    require(not root.is_symlink() and root.is_dir(), "Falta entrega")
    paths = list(root.rglob("*"))
    require(not any(p.is_symlink() for p in paths), "Enlace en imagen")
    require(
        {str(p.relative_to(root)) for p in paths if not p.is_dir()} == FILES, "Contexto inesperado"
    )
    for name in FILES:
        checked(root / name, doc["artifacts"]["beta/" + name])
    checked(root / "catalogue/public.sqlite", PUBLIC_PIN)
    require(not doc["included_from_master"] and len(doc["excluded"]) == 49, "Revisar política")
    return root


def stage(folder, pin, dest):
    source = verify(folder, pin)
    require(not dest.exists(), "Usar versión nueva")
    tmp = dest.with_name(dest.name + ".partial")
    tmp.mkdir(parents=True, mode=0o700)
    for name in FILES:
        path = tmp / "backend" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, path)
        checked(path, sha(source / name))
    for name in WEB:
        path = tmp / "frontend" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        file = Path("web") / name
        require(
            not file.is_symlink() and file.resolve().is_relative_to(Path("web").resolve()),
            "Ruta web",
        )
        shutil.copyfile(file, path)
    tmp.rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("pin")
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    if os.getenv("MADRID_REHAB_PUBLIC") == "1":
        raise PermissionError
    stage(args.folder, args.pin, args.dest)
