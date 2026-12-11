"""Check that the sealed held-out phrasing file still matches the SHA-256 recorded in data/SEAL.json."""
from __future__ import annotations

from pathlib import Path

from rb.util import read_json, sha256_file

ROOT = Path(__file__).resolve().parent.parent


def seal_ok(seal_path=ROOT / "data/SEAL.json", base=ROOT) -> bool:
    seal = read_json(seal_path)
    return sha256_file(Path(base) / seal["file"]) == seal["sha256"]
