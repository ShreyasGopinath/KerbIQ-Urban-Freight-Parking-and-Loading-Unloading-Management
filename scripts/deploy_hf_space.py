"""Deploy the KerbIQ API to a Hugging Face Docker Space.

Uploads only what the API needs (Dockerfile + services/sim code, model inputs, config,
scenarios, docs, demo snapshot) and sets the Space's secrets from your local .env:
KERBIQ_AUTH_USER / _PASSWORD_HASH / _SECRET and KERBIQ_COPILOT_* (values are never printed).
KERBIQ_CORS_ORIGINS is set from --cors (your Vercel URL).

Needs a Hugging Face *write* token in the environment (HF_TOKEN). Run with the Hub client
without adding it to the project:
    HF_TOKEN=hf_... uv run --with huggingface_hub python scripts/deploy_hf_space.py \
        --space YOUR_HF_USERNAME/kerbiq-api --cors https://YOUR-APP.vercel.app
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_KEYS = [
    "KERBIQ_AUTH_USER",
    "KERBIQ_AUTH_PASSWORD_HASH",
    "KERBIQ_AUTH_SECRET",
    "KERBIQ_COPILOT_API_KEY",
    "KERBIQ_COPILOT_PROVIDER",
    "KERBIQ_COPILOT_BASE_URL",
    "KERBIQ_COPILOT_MODEL",
]
COPY = [
    ("services/sim/pyproject.toml", None),
    ("services/sim/uv.lock", None),
    ("services/sim/kerbiq", None),
    ("services/sim/data/processed", None),
    ("config", None),
    ("scenarios", None),
    ("demo", None),
    ("docs/ASSUMPTIONS.md", None),
    ("docs/VALIDATION.md", None),
]


def read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    p = ROOT / ".env"
    if p.exists():
        for ln in p.read_text().splitlines():
            if "=" in ln and not ln.lstrip().startswith("#"):
                k, v = ln.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def stage(dst: Path) -> None:
    shutil.copy(ROOT / "deploy/hf-space/Dockerfile", dst / "Dockerfile")
    shutil.copy(ROOT / "deploy/hf-space/README.md", dst / "README.md")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")
    for rel, _ in COPY:
        src, out = ROOT / rel, dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, out, ignore=ignore)
        else:
            shutil.copy(src, out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Deploy the KerbIQ API to a Hugging Face Space")
    ap.add_argument("--space", required=True, help="USERNAME/space-name")
    ap.add_argument("--cors", required=True, help="web app origin, e.g. https://kerbiq.vercel.app")
    ap.add_argument(
        "--private", action="store_true", help="private Space (browsers then cannot call it)"
    )
    a = ap.parse_args()
    owner = a.space.split("/")[0]
    if owner.startswith("hf_") or "/" not in a.space:
        print("--space must be YOUR_HF_USERNAME/space-name (not the token). If you pasted a token "
              "there, revoke it at https://huggingface.co/settings/tokens and create a new one.")
        return 1
    try:
        from huggingface_hub import HfApi
    except ImportError:
        print("Run with: uv run --with huggingface_hub python scripts/deploy_hf_space.py ...")
        return 1
    token = os.environ.get("HF_TOKEN")
    if not token:
        print("Set HF_TOKEN to a Hugging Face write token.")
        return 1
    env = read_env()
    if not (env.get("KERBIQ_AUTH_USER") and env.get("KERBIQ_AUTH_PASSWORD_HASH")):
        print("No sign-in account in .env: run scripts/add_user.py first (the API would be open).")
        return 1
    api = HfApi(token=token)
    api.create_repo(
        a.space, repo_type="space", space_sdk="docker", private=a.private, exist_ok=True
    )
    for k in SECRET_KEYS:
        if env.get(k):
            api.add_space_secret(a.space, k, env[k])
    api.add_space_variable(a.space, "KERBIQ_CORS_ORIGINS", a.cors.rstrip("/"))
    with tempfile.TemporaryDirectory() as td:
        stage(Path(td))
        api.upload_folder(
            repo_id=a.space,
            repo_type="space",
            folder_path=td,
            commit_message="Deploy KerbIQ API",
            delete_patterns=["*"],
        )
    owner, name = a.space.split("/")
    url = f"https://{owner.lower()}-{name.lower().replace('_', '-')}.hf.space"
    print(f"Deployed. Build log: https://huggingface.co/spaces/{a.space}\nAPI URL: {url}")
    print(f"Set NEXT_PUBLIC_API_URL={url} in Vercel and redeploy the web app.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
