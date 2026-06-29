#!/usr/bin/env python3
"""Locate and install the Google service account JSON key."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CREDENTIALS_DIR = ROOT / "credentials"
TARGET = CREDENTIALS_DIR / "service-account.json"
EXPECTED_EMAIL = "sta-leads@gen-lang-client-0056986408.iam.gserviceaccount.com"

SEARCH_DIRS = [
    ROOT / "credentials",
    Path.home() / "Downloads",
    Path.home() / "Desktop",
    Path.home() / "Desktop" / "Downloads",
    Path.home() / "Documents",
]


def is_service_account_json(path: Path) -> tuple[bool, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False, ""
    if data.get("type") != "service_account":
        return False, ""
    email = data.get("client_email", "")
    return bool(email), email


def find_candidates() -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    for directory in SEARCH_DIRS:
        if not directory.exists():
            continue
        for path in directory.glob("*.json"):
            ok, email = is_service_account_json(path)
            if ok:
                found.append((path, email))
    return found


def main() -> int:
    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)

    if TARGET.exists():
        _, email = is_service_account_json(TARGET)
        print(f"OK: credentials already installed at {TARGET}")
        print(f"    client_email={email}")
        return 0

    candidates = find_candidates()
    preferred = [c for c in candidates if c[1] == EXPECTED_EMAIL]
    chosen = preferred[0] if preferred else (candidates[0] if candidates else None)

    if not chosen:
        print("No service account JSON key found.")
        print()
        print("Download it from Google Cloud Console:")
        print("  1. https://console.cloud.google.com/iam-admin/serviceaccounts")
        print("  2. Project: gen-lang-client-0056986408")
        print("  3. Service account: sta-leads")
        print("  4. Keys → Add Key → Create new key → JSON")
        print("  5. Save to Downloads, then rerun:")
        print("       python scripts/find_service_account_key.py")
        return 1

    src, email = chosen
    shutil.copy2(src, TARGET)
    TARGET.chmod(0o600)
    print(f"Installed service account key from: {src}")
    print(f"client_email={email}")
    if email != EXPECTED_EMAIL:
        print(f"WARNING: expected {EXPECTED_EMAIL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
