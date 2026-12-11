"""End-to-end demo on the synthetic sample files. No API key, no network. Output goes to outputs/demo/ (rebuilt each run)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import agent
from rb.util import read_json

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs" / "demo"
NOW = "2026-12-11T12:00:00Z"


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    base = ["--now", NOW]
    deals, utts = str(ROOT / "sample_deals.csv"), str(ROOT / "sample_utterances.csv")
    assert agent.main(["run", "--deals", deals, "--utterances", utts, "--out", str(OUT)] + base) == 0
    sha = read_json(OUT / "manifest.json")["packet_sha256"]
    print("\n-- apply without approval must be refused --")
    assert agent.main(["apply", str(OUT)] + base) == 2
    print("\n-- an agent identity must be refused --")
    assert agent.main(["approve", str(OUT), "--sha", sha, "--approver", "claude"] + base) == 2
    print("\n-- named human approves the exact packet hash --")
    assert agent.main(["approve", str(OUT), "--sha", sha, "--approver", "rubia.naseem"] + base) == 0
    assert agent.main(["apply", str(OUT)] + base) == 0
    agent.main(["verify-audit", str(OUT)] + base)
    print("\n-- review packet (first lines) --")
    print("\n".join((OUT / "packet.md").read_text().splitlines()[:22]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
