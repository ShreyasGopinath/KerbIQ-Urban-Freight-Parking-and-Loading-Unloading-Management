"""Generate apps/web/lib/about/licenses.json from installed package metadata.

Lists the direct dependencies of the simulation service (pyproject.toml) and
the web app (package.json) with version, licence and project URL, read from the
installed packages (never typed by hand). Re-run after dependency changes:
    services/sim/.venv/bin/python scripts/gen_licenses.py
"""

from __future__ import annotations

import json
import re
import tomllib
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps/web/lib/about/licenses.json"


def _py_license(md: metadata.PackageMetadata) -> str:
    expr = md.get("License-Expression")
    if expr:
        return str(expr)
    lic = (md.get("License") or "").strip()
    if lic and len(lic) < 60 and "\n" not in lic:
        return lic
    classifiers = [
        c.split("::")[-1].strip()
        for c in md.get_all("Classifier") or []
        if c.startswith("License ::")
    ]
    return classifiers[0] if classifiers else (lic.splitlines()[0][:60] if lic else "see project")


def python_deps() -> list[dict[str, str]]:
    deps = tomllib.loads((ROOT / "services/sim/pyproject.toml").read_text())["project"][
        "dependencies"
    ]
    out = []
    for d in deps:
        name = re.split(r"[<>=\[ ]", d, maxsplit=1)[0]
        try:
            md = metadata.metadata(name)
        except metadata.PackageNotFoundError:
            continue
        url = md.get("Home-page") or next(
            (u.split(",", 1)[1].strip() for u in md.get_all("Project-URL") or [] if "," in u), ""
        )
        out.append(
            {"name": name, "version": md["Version"], "license": _py_license(md), "url": url or ""}
        )
    return sorted(out, key=lambda x: x["name"].lower())


def web_deps() -> list[dict[str, str]]:
    pkg = json.loads((ROOT / "apps/web/package.json").read_text())
    out = []
    for name in pkg.get("dependencies", {}):
        p = ROOT / "apps/web/node_modules" / name / "package.json"
        if not p.exists():
            continue
        m = json.loads(p.read_text())
        lic = m.get("license")
        if isinstance(lic, dict):
            lic = lic.get("type")
        repo = (
            m.get("homepage") or (m.get("repository") or {}).get("url", "")
            if isinstance(m.get("repository"), dict)
            else m.get("homepage", "")
        )
        out.append(
            {
                "name": name,
                "version": m.get("version", ""),
                "license": lic or "see project",
                "url": str(repo or "").removeprefix("git+"),
            }
        )
    return sorted(out, key=lambda x: x["name"].lower())


if __name__ == "__main__":
    data = {"python": python_deps(), "web": web_deps()}
    OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(
        f"{len(data['python'])} Python + {len(data['web'])} web packages -> {OUT.relative_to(ROOT)}"
    )
