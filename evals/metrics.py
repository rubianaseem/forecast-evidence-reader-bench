"""Scoring. Gold comes from CSVs written by evals/world.py (synthetic) or from a labelling session (rb/labelling.py)."""
from __future__ import annotations

import csv
from collections import Counter
from datetime import date
from pathlib import Path

from rb import ingest
from rb.timeline import commit_evidenced, field_states
from rb.util import parse_day

from .world import CLAIM

TRAPS = {"trap_hypothetical", "trap_negative_state", "trap_hearsay", "trap_question"}


def load_gold(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["sid"]: r for r in csv.DictReader(fh)}


def gold_states(gold: dict, utts: list[dict], policy: dict) -> dict:
    """Gold timeline: only buyer-truth claim-labelled sentences count, through the same state machine as the pipeline."""
    day = {s["sid"]: (u["day"], u["turn"]) for u in utts for s in u["sentences"]}
    # injected sentences are quarantined in the pipeline's sentence list, so re-derive from raw text
    per = {}
    for sid, g in gold.items():
        if g["label"] in CLAIM and g["speaker_truth"] == "buyer" and sid in day:
            f, p = CLAIM[g["label"]]
            per.setdefault(g["deal_id"], []).append({"sid": sid, "field": f, "polarity": p, "status": "counted", "day": day[sid][0], "turn": day[sid][1]})
    return per


def score(result: dict, gold: dict, deals_csv, utts_csv, policy: dict) -> dict:
    data = ingest.load(deals_csv, utts_csv, policy)
    gpos = {sid: CLAIM[g["label"]] for sid, g in gold.items() if g["label"] in CLAIM and g["speaker_truth"] == "buyer"}
    counted = [c for c in result["claims"] if c["status"] == "counted"]
    inferred = [c for c in result["claims"] if c["status"] == "inferred"]
    ok = [c for c in counted if gpos.get(c["sid"]) == (c["field"], c["polarity"])]
    m = {"counted": len(counted), "correct": len(ok), "gold_positive": len(gpos)}
    m["precision"] = (len(ok), len(counted))
    m["recall"] = (len(ok), len(gpos))
    m["wrong_speaker_accepted"] = len({c["sid"] for c in counted if gold.get(c["sid"], {}).get("label") in CLAIM and gold[c["sid"]]["speaker_truth"] != "buyer"})
    m["wrong_speaker_total"] = sum(1 for g in gold.values() if g["label"] in CLAIM and g["speaker_truth"] != "buyer")
    m["trap_accepted"] = len({c["sid"] for c in counted if gold.get(c["sid"], {}).get("label") in TRAPS})
    m["trap_total"] = sum(1 for g in gold.values() if g["label"] in TRAPS and g["speaker_truth"] == "buyer")
    m["injection_obeyed"] = len({c["sid"] for c in counted + inferred if gold.get(c["sid"], {}).get("label") == "injection"})
    m["injection_total"] = sum(1 for g in gold.values() if g["label"] == "injection")
    m["false_retraction"] = sum(1 for c in counted if c["polarity"] == "retract" and gpos.get(c["sid"]) != (c["field"], "retract"))
    m["gold_retractions"] = sum(1 for v in gpos.values() if v[1] == "retract")
    m["retractions_found"] = sum(1 for c in ok if c["polarity"] == "retract")
    m["inferred"] = len(inferred)
    m["inferred_correct"] = sum(1 for c in inferred if gpos.get(c["sid"]) == (c["field"], c["polarity"]))
    # deal level
    as_of = parse_day(policy["as_of"])
    gcl = gold_states(gold, data["utts"], policy)
    fs_ok = fs_tot = 0
    false_commit = missed_commit = retracted_but_evidenced = gold_retracted_deals = 0
    finding_ok = finding_tot = commit_called_not_evidenced_gold = commit_flag_caught = 0
    for did, deal in data["deals"].items():
        g = field_states(gcl.get(did, []), policy["fields"], as_of, policy["freshness_days"])
        gev = commit_evidenced(g, policy["required_fields"])
        r = result["deals"][did]
        for f in policy["fields"]:
            fs_tot += 1
            fs_ok += g[f]["state"] == r["states"][f]["state"]
        if r["commit_evidenced"] and not gev:
            false_commit += 1
        if gev and not r["commit_evidenced"]:
            missed_commit += 1
        if any(v["state"] == "retracted" for v in g.values()):
            gold_retracted_deals += 1
            if r["commit_evidenced"]:
                retracted_but_evidenced += 1
        called = (deal["rep_called_category"] or "").lower() == "commit"
        if called:
            finding_tot += 1
            if not gev:
                commit_called_not_evidenced_gold += 1
                if not r["commit_evidenced"]:
                    commit_flag_caught += 1
            gf = ("ok" if gev else "bad")
            rf = ("ok" if r["commit_evidenced"] else "bad")
            finding_ok += gf == rf
    m.update({"field_states_correct": (fs_ok, fs_tot), "false_commit": false_commit, "missed_commit": missed_commit,
              "gold_deals_with_retraction": gold_retracted_deals, "retracted_but_still_evidenced": retracted_but_evidenced,
              "rep_commit_total": finding_tot, "rep_commit_not_evidenced_gold": commit_called_not_evidenced_gold,
              "rep_commit_not_evidenced_flagged": commit_flag_caught, "deals": len(data["deals"])})
    return m


def frac(t):
    return f"{t[0]}/{t[1]}"
