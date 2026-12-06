"""Pack runs/demo into demo/kerbiq-demo-runs.tar.xz (the snapshot a fresh clone starts from).

Run after `make demo-full`. Members are sorted and timestamps zeroed so the
archive only changes when the demo outputs change.
"""

from __future__ import annotations

import lzma
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runs/demo"
OUT = ROOT / "demo/kerbiq-demo-runs.tar.xz"


def _clean(ti: tarfile.TarInfo) -> tarfile.TarInfo:
    ti.mtime, ti.uid, ti.gid, ti.uname, ti.gname = 0, 0, 0, "", ""
    return ti


def main() -> int:
    if not SRC.is_dir():
        print("runs/demo not found: run `make demo-full` first")
        return 1
    OUT.parent.mkdir(exist_ok=True)
    files = sorted(p for p in SRC.rglob("*") if p.is_file() and p.name != ".DS_Store")
    with tarfile.open(OUT, "w:xz", preset=9 | lzma.PRESET_EXTREME) as tf:
        for p in files:
            tf.add(p, arcname=str(p.relative_to(SRC.parent)), filter=_clean)
    print(f"{len(files)} files -> {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
