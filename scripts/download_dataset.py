#!/usr/bin/env python3
"""Reproducible downloader and SHA-256 verifier for the official Twiggy Genie competition dataset.

Downloads the unmodified organizer archive from the official CloudFront URL and verifies
every file against the SHA-256 manifest in specs/DATASET.md. Never alters IDs or records.
"""

from __future__ import annotations

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"

EXPECTED_SHA256: dict[str, str] = {
    "README.md": "15ee2593a9cf02bf73914b46c2cd5a4428fb03dbbb85daa2b59443a3c3c320b2",
    "dishes.csv": "ed8fe10bc0f576be5444e81fe093d5c9e68ee53c09640669550bb54640b92f95",
    "dishes.json": "c83e1dea36bc499cc46e5b01205694a7c3315d16720ab6caea08b3ed15b15c23",
    "intents.json": "9135aee90a94cc974c912253203610d96d07e3c94f9afa4b1b42bd012df0a2bc",
    "restaurants.csv": "49dd90a100c5cab710b88e5e828d7276fa050f7d9f3ebf842f0caca1d6814dd8",
    "restaurants.json": "4b5456c2fc5d90e8f641a93bf0ed376503597e3eab25f3b7b5b1142235eaed08",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_local_dataset(data_dir: Path) -> bool:
    for name, expected in EXPECTED_SHA256.items():
        path = data_dir / name
        if not path.exists():
            return False
        if sha256_bytes(path.read_bytes()) != expected:
            return False
    return True


def ensure_dataset(data_dir: Path) -> None:
    if verify_local_dataset(data_dir):
        print(f"[dataset] Verified all {len(EXPECTED_SHA256)} official files in {data_dir} (SHA-256 intact).")
        return

    print(f"[dataset] Downloading official competition dataset from {DATASET_URL} ...")
    data_dir.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(DATASET_URL, timeout=30) as resp:
        raw_zip = resp.read()

    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        for member in zf.infolist():
            fname = Path(member.filename).name
            if fname in EXPECTED_SHA256:
                content = zf.read(member)
                actual = sha256_bytes(content)
                if actual != EXPECTED_SHA256[fname]:
                    raise RuntimeError(
                        f"SHA-256 mismatch for {fname}: expected {EXPECTED_SHA256[fname]}, got {actual}"
                    )
                (data_dir / fname).write_bytes(content)

    if not verify_local_dataset(data_dir):
        raise RuntimeError("Dataset download completed, but one or more expected files failed verification.")
    print(f"[dataset] Downloaded and verified all {len(EXPECTED_SHA256)} official files.")


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    ensure_dataset(root / "data")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[dataset] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
