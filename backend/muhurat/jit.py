"""Compiles the hot loops.

Every algorithm in this project is written in plain Python. `@fast` asks Numba to compile it
to machine code, and releases the GIL so several searches can run on several cores.
Set NUMBA_DISABLE_JIT=1 to run the same code uncompiled and step through it in a debugger.
"""
import hashlib
import os
import sys
import tempfile
from pathlib import Path


def _cache_dir() -> str:
    # Numba notices a change in a function's own file but not in the files it calls.
    # Naming the cache after a hash of all the source code avoids stale machine code.
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.read_bytes())
    name = f"muhurat-{sys.version_info.major}{sys.version_info.minor}-{digest.hexdigest()[:12]}"
    root = Path(os.environ.get("MUHURAT_CACHE") or Path.home() / ".cache")
    try:
        (root / name).mkdir(parents=True, exist_ok=True)
        return str(root / name)
    except OSError:
        return tempfile.mkdtemp(prefix=name)


os.environ.setdefault("NUMBA_CACHE_DIR", _cache_dir())

from numba import njit  # noqa: E402


def fast(function):
    return njit(cache=True, nogil=True)(function)
