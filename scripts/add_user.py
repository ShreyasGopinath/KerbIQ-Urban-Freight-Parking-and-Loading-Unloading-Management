"""Create (or replace) the single KerbIQ sign-in account.

Asks for a username and password (password typed twice, hidden), then writes three lines to the
git-ignored .env:
    KERBIQ_AUTH_USER, KERBIQ_AUTH_PASSWORD_HASH (scrypt; the password itself is never stored),
    KERBIQ_AUTH_SECRET (random key that signs session tokens).
Use --print to show the lines instead, for pasting into a host's secret settings.

    services/sim/.venv/bin/python scripts/add_user.py [--print]
"""

from __future__ import annotations

import argparse
import getpass
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/sim"))

from kerbiq.api.auth import hash_password, verify_password  # noqa: E402

MIN_LEN = 12  # NIST SP 800-63B recommends allowing long passphrases; 12+ chars here
KEYS = ("KERBIQ_AUTH_USER", "KERBIQ_AUTH_PASSWORD_HASH", "KERBIQ_AUTH_SECRET")


def ask() -> tuple[str, str]:
    user = input("Username: ").strip()
    if not re.fullmatch(r"[A-Za-z0-9._@-]{3,64}", user):
        sys.exit("Username: 3–64 characters, letters, digits and . _ @ - only.")
    pw = getpass.getpass(f"Password (min {MIN_LEN} characters, hidden): ")
    if len(pw) < MIN_LEN:
        sys.exit(f"Password too short (minimum {MIN_LEN}).")
    if getpass.getpass("Repeat password: ") != pw:
        sys.exit("Passwords do not match.")
    return user, pw


def main() -> int:
    ap = argparse.ArgumentParser(description="Create the KerbIQ sign-in account")
    ap.add_argument("--print", action="store_true", help="print the lines instead of writing .env")
    a = ap.parse_args()
    user, pw = ask()
    h = hash_password(pw)
    assert verify_password(pw, h)
    lines = {
        "KERBIQ_AUTH_USER": user,
        "KERBIQ_AUTH_PASSWORD_HASH": h,
        "KERBIQ_AUTH_SECRET": secrets.token_urlsafe(48),
    }
    if a.print:
        print("\nAdd these as secrets on the API host (keep them private):")
        for k, v in lines.items():
            print(f"{k}={v}")
        return 0
    env = ROOT / ".env"
    kept = [
        ln
        for ln in (env.read_text().splitlines() if env.exists() else [])
        if ln.split("=", 1)[0].strip() not in KEYS
    ]
    kept += ["", "# KerbIQ sign-in (scripts/add_user.py)"] + [f"{k}={v}" for k, v in lines.items()]
    env.write_text("\n".join(kept).strip() + "\n")
    env.chmod(0o600)
    print(
        f"Account '{user}' written to .env (password kept only as a scrypt hash). Restart the API."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
