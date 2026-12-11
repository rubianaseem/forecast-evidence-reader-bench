"""SIMULATED RATERS. Not people. Each one copies the answer key and then, with a fixed seeded probability, swaps in a
plausible confusion. They exist only to exercise the labelling tooling (agreement, adjudication, gold manifest).
Real inter-rater agreement needs real raters labelling a real export."""
from __future__ import annotations

import random

CONFUSION = {
    "support": ["trap_hypothetical", "neutral"],
    "retract": ["support", "neutral"],
    "trap": ["support", "neutral"],
    "neutral": ["support"],
}


def kind(label):
    if label.endswith("_support"):
        return "support"
    if label.endswith("_retract"):
        return "retract"
    return "trap" if label.startswith("trap_") else "neutral"


def confuse(label, rng):
    k = kind(label)
    pick = rng.choice(CONFUSION[k])
    if pick == "support":
        field = label.split("_")[0] if not label.startswith("trap_") and label != "neutral" else rng.choice(["budget", "date", "paper"])
        return f"{field}_support"
    if pick == "trap_hypothetical":
        return pick
    return pick


def rate(gold: dict, sids, rater_id: str, error_rate: float, seed: int):
    rng = random.Random(seed)
    out = {}
    for s in sids:
        lab = gold[s]["label"]
        out[s] = confuse(lab, rng) if rng.random() < error_rate else lab
    return out
