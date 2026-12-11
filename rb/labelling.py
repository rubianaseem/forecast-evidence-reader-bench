"""Labelling protocol tooling for a REAL sample (your Gong, HubSpot or email exports): blind sheet, agreement, adjudication, gold.

Raters label what a sentence CLAIMS (11 labels). Who spoke is never a human label: it is derived from the email identity
(rb.ingest.speaker_role), so a sheet can be labelled without knowing the speaker. Raters never see reader output.
"""
from __future__ import annotations

import csv
import random
import re
from collections import Counter
from pathlib import Path

from . import ingest, screen
from .approval import is_agent
from .util import sha256_file, write_json

LABELS = ["budget_support", "budget_retract", "date_support", "date_retract", "paper_support", "paper_retract",
          "trap_hypothetical", "trap_negative_state", "trap_hearsay", "trap_question", "neutral"]
TOPIC = re.compile(r"budget|fund|legal|procure|contract|redline|paperwork|agreement|sign|decision|date|timeline|close", re.I)


class LabellingError(Exception):
    pass


def export_sheet(deals_csv, utts_csv, policy: dict, n: int, seed: int, out_csv):
    data = ingest.load(deals_csv, utts_csv, policy)
    screen.screen(data["utts"])
    rows = []
    for u in data["utts"]:
        prev = ""
        for s in u["sentences"]:
            rows.append({"sid": s["sid"], "deal_id": u["deal_id"], "context_before": prev, "text": s["text"]})
            prev = s["text"]
    rng = random.Random(seed)
    topical = [r for r in rows if TOPIC.search(r["text"])]
    other = [r for r in rows if not TOPIC.search(r["text"])]
    rng.shuffle(topical)
    rng.shuffle(other)
    k = min(len(topical), int(n * 0.75))
    pick = topical[:k] + other[: max(0, n - k)]
    rng.shuffle(pick)
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["sid", "deal_id", "context_before", "text", "rater_id", "label"], lineterminator="\n")
        w.writeheader()
        for r in pick:
            w.writerow({**r, "rater_id": "", "label": ""})
    return len(pick)


def read_labels(path):
    out, rater = {}, None
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            lab = (r.get("label") or "").strip()
            rid = (r.get("rater_id") or "").strip()
            if not lab:
                continue
            if lab not in LABELS:
                raise LabellingError(f"{path}: unknown label '{lab}' for {r['sid']}")
            if not rid:
                raise LabellingError(f"{path}: rater_id missing on {r['sid']}")
            rater = rater or rid
            if rid != rater:
                raise LabellingError(f"{path}: more than one rater_id in one file")
            out[r["sid"]] = lab
    return rater, out


def cohen_kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def bootstrap_ci(a, b, reps=500, seed=7):
    rng = random.Random(seed)
    n, ks = len(a), []
    for _ in range(reps):
        idx = [rng.randrange(n) for _ in range(n)]
        ks.append(cohen_kappa([a[i] for i in idx], [b[i] for i in idx]))
    ks.sort()
    return ks[int(0.025 * reps)], ks[int(0.975 * reps) - 1]


def agreement(rater_csvs, text_by_sid: dict, adjudication_csv):
    raters = [read_labels(p) for p in rater_csvs]
    if len(raters) < 2:
        raise LabellingError("need at least two raters")
    ids = [r[0] for r in raters]
    if len(set(ids)) != len(ids):
        raise LabellingError("two files carry the same rater_id")
    common = sorted(set.intersection(*[set(r[1]) for r in raters]))
    a = [raters[0][1][s] for s in common]
    b = [raters[1][1][s] for s in common]
    claim = lambda l: "claim" if l.endswith(("_support", "_retract")) else "other"
    stats = {"raters": ids, "items_labelled_by_both": len(common), "agreement": sum(x == y for x, y in zip(a, b)) / max(1, len(common)),
             "kappa_11_labels": cohen_kappa(a, b), "kappa_claim_vs_other": cohen_kappa([claim(x) for x in a], [claim(x) for x in b])}
    if len(common) >= 20:
        stats["kappa_95ci"] = bootstrap_ci(a, b)
    queue = [s for s in common if len({r[1][s] for r in raters}) > 1]
    with open(adjudication_csv, "w", newline="", encoding="utf-8") as fh:
        cols = ["sid", "text"] + [f"label_{i}" for i in ids] + ["adjudicated_label", "adjudicator_id"]
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for s in queue:
            w.writerow({"sid": s, "text": text_by_sid.get(s, ""), **{f"label_{i}": r[1][s] for i, r in zip(ids, raters)}, "adjudicated_label": "", "adjudicator_id": ""})
    stats["disagreements_to_adjudicate"] = len(queue)
    return stats


def finalize(rater_csvs, adjudication_csv, role_by_sid: dict, deal_by_sid: dict, approvers: dict, out_csv):
    raters = [read_labels(p)[1] for p in rater_csvs]
    adj = {}
    with open(adjudication_csv, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            adj[r["sid"]] = r
    gold, unresolved = [], []
    for s in sorted(set.intersection(*[set(r) for r in raters])):
        labs = {r[s] for r in raters}
        if len(labs) == 1:
            lab = next(iter(labs))
        else:
            r = adj.get(s, {})
            lab, who = (r.get("adjudicated_label") or "").strip(), (r.get("adjudicator_id") or "").strip()
            if lab not in LABELS:
                unresolved.append(s)
                continue
            if is_agent(who, approvers.get("blocked_identities", [])) or who not in approvers.get("approvers", {}):
                raise LabellingError(f"adjudicator '{who}' is not a named human in config/approvers.json (sid {s})")
        gold.append({"sid": s, "deal_id": deal_by_sid.get(s, ""), "label": lab, "speaker_truth": role_by_sid.get(s, "unverified")})
    if unresolved:
        raise LabellingError(f"{len(unresolved)} disagreements still unadjudicated, first: {unresolved[:3]}")
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["sid", "deal_id", "label", "speaker_truth"], lineterminator="\n")
        w.writeheader()
        w.writerows(gold)
    write_json(Path(out_csv).with_suffix(".manifest.json"), {"gold_sha256": sha256_file(out_csv), "items": len(gold)})
    return len(gold)
