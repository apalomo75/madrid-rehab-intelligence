"""Linux public process: allow reads of the runtime, API code and two public files only."""

import ctypes
import os
from pathlib import Path
import platform
import sys

from .catalog import files


def restrict():
    if sys.platform != "linux" or platform.machine() not in ("x86_64", "aarch64"):
        raise RuntimeError("Usar contenedor aislado")
    libc = ctypes.CDLL(None, use_errno=True)

    def check(n):
        if n < 0:
            raise OSError(ctypes.get_errno(), "No se pudo aislar el proceso público")
        return n

    # Landlock ABI 1, READ_FILE and READ_DIR
    file_bit, dir_bit = 4, 8
    mask = ctypes.c_uint64(file_bit | dir_bit)
    rules = check(libc.syscall(444, ctypes.byref(mask), ctypes.sizeof(mask), 0))

    class Rule(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("access", ctypes.c_uint64), ("parent", ctypes.c_int)]

    here = Path(__file__).resolve().parent
    allow = [
        Path(sys.base_prefix) / "lib",
        Path(sys.prefix) / "lib",
        here,
        Path("/usr/lib"),
        Path("/usr/share/zoneinfo"),
        Path("/dev/null"),
        Path("/dev/urandom"),
        *files(),
    ]
    allow.extend(here.parent / "src/madrid_rehab" / f for f in ("__init__.py", "postal_keys.py"))
    for path in allow:
        if not path.exists():
            continue
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        try:
            rule = Rule(mask.value if path.is_dir() else file_bit, fd)
            check(libc.syscall(445, rules, 1, ctypes.byref(rule), 0))
        finally:
            os.close(fd)
    check(libc.prctl(38, 1, 0, 0, 0))
    check(libc.syscall(446, rules, 0))
    os.close(rules)


if __name__ == "__main__":
    restrict()
    import uvicorn

    uvicorn.run(
        "api.main:app",
        host="127.0.0.1",
        port=int(os.getenv("PORT", "8000")),
        access_log=False,
        loop="asyncio",
        http="h11",
        ws="none",
    )
