"""Unpack the committed demo snapshot (demo/kerbiq-demo-runs.tar.xz) on first start.

A fresh clone has no runs/ (git-ignored; regenerating it takes ~20 min), so the
API extracts the precomputed demo outputs into ``runs/demo`` when they are
missing. Regenerate the archive with ``make demo-full && make pack-demo``.
"""

from __future__ import annotations

import logging
import tarfile
from pathlib import Path

log = logging.getLogger("kerbiq.api")
ARCHIVE = Path("demo/kerbiq-demo-runs.tar.xz")


def ensure_demo_runs(repo_root: Path, runs_dir: Path) -> bool:
    """Extract the demo snapshot into ``runs_dir/demo`` if absent. True if extracted."""
    archive = repo_root / ARCHIVE
    if (runs_dir / "demo").is_dir() or not archive.exists():
        return False
    runs_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:xz") as tf:
        tf.extractall(runs_dir, filter="data")  # "data" filter: no absolute paths, links or devices
    log.info("Unpacked demo snapshot into %s", runs_dir / "demo")
    return True
