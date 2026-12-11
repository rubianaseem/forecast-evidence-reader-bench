"""Human approval enforced in code, bound to the SHA-256 of packet.json (adapted from my crm-change-control-plane).

- The approver is a named human in config/approvers.json. Agent, model and service identities are refused.
- The approver supplies the full 64-character SHA-256 of packet.json; it must match the file on disk and manifest.json.
  Editing the packet after approval voids the approval.
- A confirmation of a model-proposed support is itself an approval act recorded here; it takes effect only in a NEW run
  (`run --confirm-from`), which produces a new packet that needs a new approval. A confirmation never changes the plan
  that was just reviewed.
- Approvals expire (approval_ttl_hours) and live in a hash-chained approvals.jsonl.
There is no auto-approve flag and no code path that writes to the mock CRM without verify_approval() passing.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .audit import AuditLog, verify
from .util import iso, parse_dt, read_json, sha256_file


class ApprovalError(Exception):
    pass


def is_agent(approver_id: str, blocked: list[str]) -> bool:
    ident = "-".join(t for t in re.split(r"[^a-z0-9]+", (approver_id or "").lower()) if t)
    if not ident:
        return True
    padded = f"-{ident}-"
    for b in blocked:
        nb = "-".join(t for t in re.split(r"[^a-z0-9]+", b.lower()) if t)
        if nb and f"-{nb}-" in padded:
            return True
    return False


def approve(run_dir, sha256: str, approver_id: str, now: datetime, approvers: dict, confirm_sids: list[str] | None = None) -> dict:
    run_dir = Path(run_dir)
    m = read_json(run_dir / "manifest.json")
    if is_agent(approver_id, approvers.get("blocked_identities", [])):
        raise ApprovalError(f"'{approver_id}' is an agent, model or service identity and can never approve")
    who = approvers.get("approvers", {}).get(approver_id)
    if not who:
        raise ApprovalError(f"unknown approver '{approver_id}'; approvers are named humans in config/approvers.json")
    if not re.fullmatch(r"[0-9a-f]{64}", sha256 or ""):
        raise ApprovalError("approval needs the full 64-character SHA-256 printed by `python agent.py show`")
    current = sha256_file(run_dir / "packet.json")
    if sha256 != current:
        raise ApprovalError("hash does not match packet.json on disk; review the current packet and use its hash")
    if current != m["packet_sha256"]:
        raise ApprovalError("packet.json differs from what this run generated; re-run instead of editing outputs")
    pk = read_json(run_dir / "packet.json")
    pending = {p["sid"] for p in pk["pending_inferred"]}
    confirm = sorted(set(confirm_sids or []))
    bad = [c for c in confirm if c not in pending]
    if bad:
        raise ApprovalError(f"not pending model proposals in this packet: {', '.join(bad)}")
    log = AuditLog(run_dir / "approvals.jsonl", clock=lambda: now)
    return log.append({"event": "approved", "packet_sha256": sha256, "approver": approver_id, "approver_name": who["name"],
                       "run_id": m["run_id"], "confirmed_inferred_sids": confirm,
                       "expires_at": iso(now + timedelta(hours=approvers.get("approval_ttl_hours", 24)))})


def verify_approval(run_dir, now: datetime) -> dict:
    run_dir = Path(run_dir)
    m = read_json(run_dir / "manifest.json")
    ap = run_dir / "approvals.jsonl"
    if not ap.exists():
        raise ApprovalError("not approved: run `python agent.py approve` with a named approver and the packet hash")
    ok, why = verify(ap)
    if not ok:
        raise ApprovalError(f"approvals log failed verification: {why}")
    recs = [json.loads(x) for x in ap.read_text().splitlines() if x.strip()]
    mine = [r for r in recs if r.get("event") == "approved"]
    if not mine:
        raise ApprovalError("not approved")
    last = mine[-1]
    current = sha256_file(run_dir / "packet.json")
    if current != last["packet_sha256"] or current != m["packet_sha256"]:
        raise ApprovalError("packet changed after approval; approval is void")
    if now > parse_dt(last["expires_at"]):
        raise ApprovalError("approval expired; review and approve again")
    return last
