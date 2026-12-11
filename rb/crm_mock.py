"""A LOCAL MOCK CRM: a JSON file. Nothing here talks to HubSpot or Salesforce.

apply_plan() is the only writer. It refuses to run without a valid approval, skips items already applied (idempotency key),
returns 409 when the record version changed since the packet was built, retries transient errors with backoff, and records
progress after every item so a crash can be resumed. Items that cannot be applied go to dead_letter.jsonl.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .approval import verify_approval
from .audit import AuditLog
from .util import read_json, write_json


class Transient(Exception):
    pass


def init_store(path: Path, deal_ids):
    if not path.exists():
        write_json(path, {d: {"version": 1, "forecast_evidence_flag": None} for d in deal_ids})


def versions(path: Path) -> dict:
    return {k: v["version"] for k, v in read_json(path).items()} if path.exists() else {}


def apply_plan(run_dir, now, *, fault=None, crash_after=None, sleep=time.sleep, attempts=3, base_delay=0.5) -> dict:
    run_dir = Path(run_dir)
    approval = verify_approval(run_dir, now)
    pk = read_json(run_dir / "packet.json")
    store_path = run_dir / "mock_crm.json"
    store = read_json(store_path)
    audit = AuditLog(run_dir / "audit.jsonl", clock=lambda: now)
    applied_path = run_dir / "applied.jsonl"
    done = {json.loads(x)["idempotency_key"] for x in applied_path.read_text().splitlines() if x.strip()} if applied_path.exists() else set()
    out = {"applied": 0, "skipped_already_applied": 0, "conflicts": 0, "dead_letter": 0, "retries": 0}
    n = 0
    for it in pk["plan"]:
        if it["idempotency_key"] in done:
            out["skipped_already_applied"] += 1
            continue
        rec = store.get(it["deal_id"])
        if rec is None or rec["version"] != it["expected_version"]:
            out["conflicts"] += 1
            with open(run_dir / "dead_letter.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"item_id": it["item_id"], "reason": "409_stale_version", "have": None if rec is None else rec["version"]}) + "\n")
            audit.append({"event": "conflict", "item_id": it["item_id"], "approval_packet": approval["packet_sha256"][:16]})
            continue
        for attempt in range(1, attempts + 1):
            try:
                if fault:
                    fault(it, attempt)
                break
            except Transient:
                out["retries"] += 1
                if attempt == attempts:
                    out["dead_letter"] += 1
                    with open(run_dir / "dead_letter.jsonl", "a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"item_id": it["item_id"], "reason": "transient_exhausted"}) + "\n")
                    audit.append({"event": "dead_letter", "item_id": it["item_id"]})
                    it = None
                    break
                sleep(base_delay * 2 ** (attempt - 1))
        if it is None:
            continue
        rec["forecast_evidence_flag"] = it["value"]
        rec["version"] += 1
        write_json(store_path, store)
        with open(applied_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"idempotency_key": it["idempotency_key"], "item_id": it["item_id"]}) + "\n")
        audit.append({"event": "applied_mock", "item_id": it["item_id"], "value": it["value"], "approval_packet": approval["packet_sha256"][:16]})
        out["applied"] += 1
        n += 1
        if crash_after is not None and n >= crash_after:
            raise RuntimeError("simulated crash")
    return out
