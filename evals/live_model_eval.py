"""LIVE model test harness. Runs ONLY when ANTHROPIC_API_KEY is set. Not run in this repo's published results.

  python -m evals.live_model_eval [--set heldout] [--max-usd 0.50]

It runs the rules+model pipeline on a gold set with the real Anthropic client (same Runner: budget cap, rpm limit, retry,
cache, traces), prints the same metrics table as run_evals.py for 'rules' and 'rules+live model', and writes
outputs/live/<set>_results.json. Compare the two rows: the live model's claims show up as 'inferred' (not counted), so the
number to read is `inferred correct/total`, plus retractions found.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rb import pipeline
from rb.client import live_client
from rb.runner import Budget, Cache, RateLimiter, Runner
from rb.util import read_json, write_json

from . import metrics as M

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="heldout", choices=["dev", "heldout", "adversarial"])
    ap.add_argument("--max-usd", type=float, default=0.50)
    a = ap.parse_args(argv)
    client = live_client()
    if client is None:
        print("ANTHROPIC_API_KEY is not set: live model test NOT run. (Nothing was sent anywhere.)")
        return 0
    pol = read_json(ROOT / "config/policy.json")
    mc = pol["model"]
    out = ROOT / "outputs" / "live"
    out.mkdir(parents=True, exist_ok=True)
    n_deals = len(M.load_gold(D / f"gold_{a.set}_stories.csv"))
    budget = Budget(a.max_usd, mc["price_per_mtok_input_usd"], mc["price_per_mtok_output_usd"])
    print("preflight:", budget.preflight(n_deals, mc["est_input_tokens_per_call"], mc["est_output_tokens_per_call"], mc["attempts"]))
    runner = Runner(client, budget, RateLimiter(mc["rpm"]), Cache(out / f"{a.set}_cache.jsonl"), attempts=mc["attempts"], base_delay=mc["base_delay_s"],
                    max_delay=mc["max_delay_s"], est_in=mc["est_input_tokens_per_call"], est_out=mc["est_output_tokens_per_call"])
    gold = M.load_gold(D / f"gold_{a.set}_sentences.csv")
    dc, uc = D / f"{a.set}_deals.csv", D / f"{a.set}_utterances.csv"
    res = {}
    for label, mode, rn in (("rules", "rules", None), ("rules+live model", "rules+model", runner)):
        r = pipeline.run(dc, uc, pol, mode, rn)
        res[label] = M.score(r, gold, dc, uc, pol)
        print(label, {k: res[label][k] for k in ("precision", "recall", "inferred", "inferred_correct", "retractions_found", "gold_retractions", "false_retraction", "false_commit")})
    print(f"spent ${budget.spent:.4f} over {budget.calls} calls")
    write_json(out / f"{a.set}_results.json", res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
