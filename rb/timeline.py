"""Per-deal, per-field evidence state from accepted claims, and the Commit evidence gate.

State of a field = what the LATEST counted claim says:
  supported  latest counted claim is a support and is no older than freshness_days at as_of
  stale      latest counted claim is a support but older than freshness_days
  retracted  latest counted claim is a retraction (a retraction is never aged out)
  none       no counted claim
Inferred (model) supports are not counted until a named human confirms them. Retractions always count.
A Commit is evidenced only when every required field is supported.
"""
from __future__ import annotations

from datetime import date


def field_states(claims: list[dict], fields: list[str], as_of: date, freshness_days: int) -> dict:
    out = {}
    for f in fields:
        mine = [c for c in claims if c["field"] == f and c["status"] == "counted"]
        if not mine:
            out[f] = {"state": "none"}
            continue
        last = max(mine, key=lambda c: (c["day"], c["turn"], c["sid"]))
        if last["polarity"] == "retract":
            st = "retracted"
        else:
            st = "supported" if (as_of - last["day"]).days <= freshness_days else "stale"
        out[f] = {"state": st, "sid": last["sid"], "day": last["day"].isoformat()}
    return out


def commit_evidenced(states: dict, required: list[str]) -> bool:
    return all(states[f]["state"] == "supported" for f in required)
