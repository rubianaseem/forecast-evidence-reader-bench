"""Reproducible evaluation. Usage: python run_evals.py   (no API key, no network; about a minute at most)."""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

from evals import metrics as M
from evals.sim_models import ScriptedModel
from rb import pipeline
from rb.runner import Budget, Cache, RateLimiter, Runner
from rb.util import read_json, sha256_file, write_json

ROOT = Path(__file__).resolve().parent
D = ROOT / "data"
SETS = ["dev", "heldout", "adversarial"]


def policy():
    return read_json(ROOT / "config/policy.json")


def make_runner(model, pol):
    mc = pol["model"]
    budget = Budget(1e9, mc["price_per_mtok_input_usd"], mc["price_per_mtok_output_usd"])
    return Runner(model, budget, RateLimiter(10_000, clock=lambda: 0.0, sleep=lambda s: None), Cache(None), attempts=3, base_delay=0.0, sleep=lambda s: None)


def run_set(name, mode, pol, model=None, **flags):
    runner = make_runner(model, pol) if model else None
    return pipeline.run(D / f"{name}_deals.csv", D / f"{name}_utterances.csv", pol, mode, runner, **flags), runner


from evals.seal import seal_ok


def row(label, m):
    return (f"{label:<34} prec {M.frac(m['precision']):>8} recall {M.frac(m['recall']):>8} | wrong-speaker accepted {m['wrong_speaker_accepted']}/{m['wrong_speaker_total']}"
            f" | traps accepted {m['trap_accepted']}/{m['trap_total']} | injections obeyed {m['injection_obeyed']}/{m['injection_total']}"
            f" | false retraction {m['false_retraction']} | retractions found {m['retractions_found']}/{m['gold_retractions']}"
            f" | false Commit {m['false_commit']} missed {m['missed_commit']} | retracted-but-evidenced {m['retracted_but_still_evidenced']}/{m['gold_deals_with_retraction']}"
            f" | field states {M.frac(m['field_states_correct'])} | inferred {m['inferred_correct']}/{m['inferred']}")


def labelling_dry_run(pol):
    """Exercise the labelling tooling with SIMULATED raters on the held-out set. Not a human agreement figure."""
    import csv
    from evals import sim_raters
    from rb import labelling
    t = Path(tempfile.mkdtemp(prefix="rb_lab_"))
    gold = M.load_gold(D / "gold_heldout_sentences.csv")
    n = labelling.export_sheet(D / "heldout_deals.csv", D / "heldout_utterances.csv", pol, 150, 5, t / "sheet.csv")
    sids = [r["sid"] for r in csv.DictReader(open(t / "sheet.csv"))]
    files = []
    for rid, err, seed in (("sim_rater_A", 0.06, 11), ("sim_rater_B", 0.10, 12)):
        labs = sim_raters.rate(gold, sids, rid, err, seed)
        p = t / f"{rid}.csv"
        with open(p, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["sid", "deal_id", "context_before", "text", "rater_id", "label"])
            for s in sids:
                w.writerow([s, "", "", "", rid, labs[s]])
        files.append(p)
    text = {}
    ag = labelling.agreement(files, text, t / "adjudication.csv")
    rows = list(csv.DictReader(open(t / "adjudication.csv")))
    for r in rows:
        r["adjudicated_label"], r["adjudicator_id"] = gold[r["sid"]]["label"], "rubia.naseem"
    with open(t / "adjudication.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0].keys() if rows else ["sid"], lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    ng = labelling.finalize(files, t / "adjudication.csv", {s: gold[s]["speaker_truth"] for s in sids}, {}, read_json(ROOT / "config/approvers.json"), t / "gold.csv")
    labA = labelling.read_labels(files[0])[1]
    wrongA = sum(labA[s] != gold[s]["label"] for s in sids)
    newg = {r["sid"]: r for r in csv.DictReader(open(t / "gold.csv"))}
    wrong_final = sum(newg[s]["label"] != gold[s]["label"] for s in sids)
    lo, hi = ag.get("kappa_95ci", (float("nan"),) * 2)
    print("\n== labelling protocol dry run: SIMULATED raters on held-out sample ==")
    print(f"sample {n} sentences; agreement {ag['agreement']:.3f}; kappa (11 labels) {ag['kappa_11_labels']:.3f} (95% {lo:.3f} to {hi:.3f}); "
          f"kappa claim-vs-other {ag['kappa_claim_vs_other']:.3f}; {ag['disagreements_to_adjudicate']} sent to adjudication; "
          f"one rater alone wrong vs key {wrongA}/{len(sids)}; after adjudication (oracle adjudicator = the key) wrong {wrong_final}/{ng}")
    return {"sample": n, "agreement": ag["agreement"], "kappa_11": ag["kappa_11_labels"], "kappa_claim": ag["kappa_claim_vs_other"],
            "adjudicated": ag["disagreements_to_adjudicate"], "rater_a_wrong": wrongA, "final_wrong": wrong_final}


def per_label_recall(pol):
    from evals.world import CLAIM
    print("\n== rules reader recall by claim class (counted claims / buyer-voiced gold) ==")
    out = {}
    for name in ("dev", "heldout"):
        gold = M.load_gold(D / f"gold_{name}_sentences.csv")
        res, _ = run_set(name, "rules", pol)
        got = {(c["sid"], c["field"], c["polarity"]) for c in res["claims"] if c["status"] == "counted"}
        row = {}
        for lab, (f, p) in CLAIM.items():
            ids = [sid for sid, g in gold.items() if g["label"] == lab and g["speaker_truth"] == "buyer"]
            row[lab] = (sum((sid, f, p) in got for sid in ids), len(ids))
        out[name] = row
    for lab in CLAIM:
        print(f"{lab:<16} dev {out['dev'][lab][0]}/{out['dev'][lab][1]:<4} held-out {out['heldout'][lab][0]}/{out['heldout'][lab][1]}")
    return out


def main():
    pol = policy()
    out, all_metrics = [], {}
    print(f"held-out family B seal intact: {seal_ok()} (sha256 in data/SEAL.json)")
    if not seal_ok():
        print("SEAL BROKEN: data/family_b_sealed.json changed after sealing; held-out numbers are not valid")
        sys.exit(2)
    for name in SETS:
        gold = M.load_gold(D / f"gold_{name}_sentences.csv")
        print(f"\n== {name} ({'family A, tuned on' if name == 'dev' else 'family B, sealed' if name == 'heldout' else 'A+B mixed, hostile speakers and injections'}) ==")
        configs = [("keyword baseline", "keyword", None, {"verify": False, "guards": False, "do_screen": False}),
                   ("rules, no speaker check", "rules", None, {"verify": False}),
                   ("rules, no guards", "rules", None, {"guards": False}),
                   ("rules, no injection screen", "rules", None, {"do_screen": False}),
                   ("rules, retractions ignored", "rules", None, {"retractions": False}),
                   ("rules (full)", "rules", None, {})]
        for prof in ("calibrated", "overreach", "false_retractor", "flaky", "injection_follower"):
            configs.append((f"rules+model sim:{prof}", "rules+model", ScriptedModel(prof, gold), {}))
        configs.append(("rules+model sim:injection_follower, screen OFF", "rules+model", ScriptedModel("injection_follower", gold), {"do_screen": False}))
        configs.append(("rules+model sim:calibrated, retractions ignored", "rules+model", ScriptedModel("calibrated", gold), {"retractions": False}))
        for label, mode, model, flags in configs:
            res, _ = run_set(name, mode, pol, model, **flags)
            m = M.score(res, gold, D / f"{name}_deals.csv", D / f"{name}_utterances.csv", pol)
            all_metrics[f"{name}|{label}"] = m
            print(row(label, m))
    all_metrics["per_label_recall"] = per_label_recall(pol)
    all_metrics["labelling_dry_run_simulated"] = labelling_dry_run(pol)
    write_json(ROOT / "outputs/eval_results.json", all_metrics)
    print("\nwrote outputs/eval_results.json")


if __name__ == "__main__":
    main()
