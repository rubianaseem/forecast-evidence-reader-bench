"""The reading pipeline: ingest -> verify speaker -> screen -> read -> validate/guard -> timeline -> gate -> findings.

Modes: keyword (baseline, no verification, no guards), rules (deterministic), rules+model (rules, then a model lane on the
residual buyer sentences). Flags verify/guards/do_screen exist only so evals can run ablations; the CLI never turns them off.
"""
from __future__ import annotations

from datetime import date

from . import guards as G
from . import ingest, model_reader, readers, screen
from .timeline import commit_evidenced, field_states
from .util import parse_day, sha256_file, sha256_obj


class StaleDataError(Exception):
    pass


def run(deals_csv, utts_csv, policy: dict, mode: str = "rules", runner=None, *, verify: bool = True, guards: bool = True,
        do_screen: bool = True, retractions: bool = True, confirmed: set | None = None, max_tokens: int | None = None) -> dict:
    confirmed = set(confirmed or [])
    trace = []

    def tr(stage, **kw):
        trace.append({"seq": len(trace) + 1, "stage": stage, **kw})

    as_of = parse_day(policy["as_of"])
    data = ingest.load(deals_csv, utts_csv, policy)
    deals, utts = data["deals"], data["utts"]
    tr("ingest", deals=len(deals), utterances=len(utts), issues=len(data["issues"]))
    if not utts:
        raise StaleDataError("no usable utterances")
    newest = max(u["day"] for u in utts)
    if (as_of - newest).days > policy["max_data_age_days"]:
        raise StaleDataError(f"newest utterance is {newest} which is more than {policy['max_data_age_days']} days before as_of {as_of}; refresh the export")
    quarantine = screen.screen(utts) if do_screen else []
    tr("screen", quarantined=len(quarantine), enabled=do_screen)

    by_sid, sent_rows = {}, []
    for u in utts:
        for s in u["sentences"]:
            row = {"sid": s["sid"], "text": s["text"], "deal_id": u["deal_id"], "role": u["role"], "day": u["day"], "turn": u["turn"]}
            by_sid[s["sid"]] = row
            sent_rows.append(row)

    reader = readers.keyword_reader if mode == "keyword" else readers.rules_reader
    cands = reader(sent_rows)
    tr("read", reader=reader.__name__, candidates=len(cands))
    claims, rejected, ignored = [], [], []

    def triage(c):
        s = by_sid[c["sid"]]
        if not retractions and c["polarity"] == "retract":
            return
        if c["quote"] not in s["text"]:
            rejected.append({**_key(c), "reason": "quote_not_verbatim"})
            return
        if verify and s["role"] != "buyer":
            ignored.append({**_key(c), "role": s["role"], "deal_id": s["deal_id"]})
            return
        if guards:
            why = G.check(s["text"])
            if why:
                rejected.append({**_key(c), "reason": why})
                return
        status = "counted"
        if c["reader"] == "model" and c["polarity"] == "support":
            status = "counted" if c["sid"] in confirmed else "inferred"
        claims.append({**_key(c), "deal_id": s["deal_id"], "quote": c["quote"], "day": s["day"], "turn": s["turn"], "status": status})

    for c in cands:
        triage(c)
    model_info = {"mode": mode}
    if mode == "rules+model":
        if runner is None:
            model_info["skipped"] = "no model client configured; rules only"
        else:
            have = {c["sid"] for c in cands}
            per_deal = {}
            for s in sent_rows:
                if s["role"] == "buyer" and s["sid"] not in have:
                    per_deal.setdefault(s["deal_id"], []).append(s)
            tot = {"calls": 0, "failed_deals": [], "bad_json": 0, "dropped_invalid": 0, "dropped_unknown_sid": 0,
                   "dropped_quote_not_verbatim": 0, "sent_sentences": 0}
            mt = max_tokens or policy["model"]["max_tokens"]
            for did in sorted(per_deal):
                rows = per_deal[did]
                mc, info = model_reader.read_deal(runner, did, rows, mt)
                tot["calls"] += 1
                tot["sent_sentences"] += len(rows)
                if "error" in info:
                    tot["failed_deals"].append({"deal_id": did, "error": info["error"]})
                    tr("model_call", deal_id=did, status="failed", error=info["error"])
                    continue
                for k in ("bad_json", "dropped_invalid", "dropped_unknown_sid", "dropped_quote_not_verbatim"):
                    tot[k] += info.get(k, 0)
                tr("model_call", deal_id=did, status="ok", sent=len(rows), returned=len(mc), cache_hit=bool(info.get("cache_hit")))
                for c in mc:
                    triage(c)
            model_info.update(tot)
    states_by_deal, findings = {}, {}
    for did, deal in sorted(deals.items()):
        mine = [c for c in claims if c["deal_id"] == did]
        st = field_states(mine, policy["fields"], as_of, policy["freshness_days"])
        ev = commit_evidenced(st, policy["required_fields"])
        called = (deal["rep_called_category"] or "").strip().lower() == "commit"
        reasons = {f: v["state"] for f, v in st.items() if v["state"] != "supported"}
        if called and not ev:
            finding = "commit_with_retracted_evidence" if any(v == "retracted" for v in reasons.values()) else "commit_not_evidenced"
        elif ev and not called:
            finding = "evidenced_not_called"
        else:
            finding = "ok"
        pending = sorted(c["sid"] for c in mine if c["status"] == "inferred")
        states_by_deal[did] = {"states": st, "commit_evidenced": ev, "rep_called_commit": called, "finding": finding,
                               "not_supported": reasons, "pending_inferred": pending}
    tr("timeline", deals=len(states_by_deal))
    return {"policy_version": policy["policy_version"], "as_of": policy["as_of"], "mode": mode, "newest_utterance": newest.isoformat(),
            "issues": data["issues"], "quarantine": quarantine, "claims": [{**c, "day": c["day"].isoformat()} for c in claims],
            "rejected": rejected, "ignored_non_buyer": ignored, "model": model_info, "deals": states_by_deal, "trace": trace,
            "input_sha256": {"deals": sha256_file(deals_csv), "utterances": sha256_file(utts_csv)},
            "claims_sha256": sha256_obj(sorted([c["sid"], c["field"], c["polarity"], c["status"]] for c in claims))}


def _key(c):
    return {"sid": c["sid"], "field": c["field"], "polarity": c["polarity"], "reader": c["reader"]}
