"""Command line for forecast-evidence-reader-bench. No CRM writes: apply writes a local mock CRM file only.

  python agent.py run --deals D.csv --utterances U.csv --out outputs/run/x [--mode rules|rules+model] [--confirm-from DIR]
  python agent.py show DIR
  python agent.py approve DIR --sha FULL_SHA256 --approver rubia.naseem [--confirm SID,SID]
  python agent.py apply DIR
  python agent.py verify-audit DIR
  python agent.py label-export / label-agreement / label-finalize / score   (see SETUP.md)
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from rb import approval, audit, crm_mock, ingest, labelling, packet, pipeline
from rb.client import live_client
from rb.runner import Budget, Cache, RateLimiter, Runner
from rb.util import iso, parse_dt, read_json

ROOT = Path(__file__).resolve().parent


def now_arg(s):
    return parse_dt(s) if s else datetime.now(timezone.utc)


def load_policy(a):
    pol = read_json(ROOT / "config/policy.json")
    if getattr(a, "as_of", None):
        pol["as_of"] = a.as_of
    return pol


def build_runner(pol, out: Path, n_deals: int):
    client = live_client()
    if client is None:
        return None, "no ANTHROPIC_API_KEY: model lane skipped, deterministic rules only (offline fallback)"
    mc = pol["model"]
    budget = Budget(mc["max_usd"], mc["price_per_mtok_input_usd"], mc["price_per_mtok_output_usd"])
    rep = budget.preflight(n_deals, mc["est_input_tokens_per_call"], mc["est_output_tokens_per_call"], mc["attempts"])
    trace_path = out / "model_trace.jsonl"

    def trace(rec):
        with open(trace_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")

    r = Runner(client, budget, RateLimiter(mc["rpm"]), Cache(out / "model_cache.jsonl"), attempts=mc["attempts"],
               base_delay=mc["base_delay_s"], max_delay=mc["max_delay_s"], trace=trace, est_in=mc["est_input_tokens_per_call"], est_out=mc["est_output_tokens_per_call"])
    return r, f"model lane on: {client!r}; preflight {rep}"


def confirmed_from(dirp: Path) -> set:
    ok, why = audit.verify(dirp / "approvals.jsonl")
    if not ok:
        raise SystemExit(f"confirm-from: approvals log invalid: {why}")
    m = read_json(dirp / "manifest.json")
    recs = [json.loads(x) for x in (dirp / "approvals.jsonl").read_text().splitlines() if x.strip()]
    sids = set()
    for r in recs:
        if r.get("event") == "approved" and r["packet_sha256"] == m["packet_sha256"]:
            sids |= set(r.get("confirmed_inferred_sids", []))
    return sids


def cmd_run(a):
    pol = load_policy(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    mode = a.mode
    runner, note = None, ""
    n_deals = len(ingest.read_csv(a.deals, ingest.DEAL_COLS))
    if mode == "rules+model":
        runner, note = build_runner(pol, out, n_deals)
        print(note)
        if runner is None:
            mode = "rules"
    confirmed = confirmed_from(Path(a.confirm_from)) if a.confirm_from else set()
    try:
        res = pipeline.run(a.deals, a.utterances, pol, mode, runner, confirmed=confirmed)
    except pipeline.StaleDataError as e:
        print(f"REFUSED (stale or empty data): {e}")
        return 3
    store = out / "mock_crm.json"
    crm_mock.init_store(store, res["deals"].keys())
    pk = packet.build(res, pol, crm_mock.versions(store), confirmed)
    sha = packet.write(out, pk, res)
    log = audit.AuditLog(out / "audit.jsonl", clock=lambda: now_arg(a.now))
    log.append({"event": "run", "run_id": pk["run_id"], "packet_sha256": sha, "mode": mode, "summary": pk["summary"]})
    print(f"run {pk['run_id']} mode={mode}: {pk['summary']['findings']}")
    print(f"packet: {os.path.relpath(out / 'packet.md')}\npacket sha256: {sha}")
    return 0


def cmd_show(a):
    print((Path(a.dir) / "packet.md").read_text())
    return 0


def cmd_approve(a):
    rec = approval.approve(a.dir, a.sha, a.approver, now_arg(a.now), read_json(ROOT / "config/approvers.json"), [s for s in (a.confirm or "").split(",") if s])
    print(f"approved by {rec['approver_name']} until {rec['expires_at']}; confirmed model proposals recorded: {len(rec['confirmed_inferred_sids'])}")
    return 0


def cmd_apply(a):
    res = crm_mock.apply_plan(a.dir, now_arg(a.now))
    print(f"mock CRM only: {res}")
    return 0


def cmd_verify(a):
    for f in ("audit.jsonl", "approvals.jsonl"):
        p = Path(a.dir) / f
        if p.exists():
            print(f, audit.verify(p))
    return 0


def cmd_label_export(a):
    n = labelling.export_sheet(a.deals, a.utterances, load_policy(a), a.n, a.seed, a.out)
    print(f"wrote {n} sentences to {a.out}; give the same file to each rater (they fill rater_id and label)")
    return 0


def _maps(a):
    pol = load_policy(a)
    data = ingest.load(a.deals, a.utterances, pol)
    text, role, deal = {}, {}, {}
    for u in data["utts"]:
        for s in u["sentences"]:
            text[s["sid"]], role[s["sid"]], deal[s["sid"]] = s["text"], u["role"], u["deal_id"]
    return text, role, deal


def cmd_label_agreement(a):
    text, _, _ = _maps(a)
    st = labelling.agreement(a.raters, text, a.adjudication)
    print(json.dumps(st, indent=2))
    return 0


def cmd_label_finalize(a):
    _, role, deal = _maps(a)
    n = labelling.finalize(a.raters, a.adjudication, role, deal, read_json(ROOT / "config/approvers.json"), a.out)
    print(f"gold written: {a.out} ({n} sentences) and manifest with its SHA-256")
    return 0


def cmd_score(a):
    from evals import metrics as M
    pol = load_policy(a)
    gold = M.load_gold(a.gold)
    res = pipeline.run(a.deals, a.utterances, pol, a.mode)
    m = M.score(res, gold, a.deals, a.utterances, pol)
    keep = ["counted", "correct", "gold_positive", "precision", "recall", "wrong_speaker_accepted", "wrong_speaker_total", "trap_accepted", "trap_total"]
    print(json.dumps({k: m[k] for k in keep}, indent=2))
    print("note: deal-level numbers are not meaningful when gold covers only a sample of sentences")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent.py")
    sp = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, **kw):
        s = sp.add_parser(name)
        s.set_defaults(fn=fn)
        s.add_argument("--now", help="ISO time for approvals and audit (default: now, UTC)")
        s.add_argument("--as-of", dest="as_of")
        return s

    s = add("run", cmd_run)
    s.add_argument("--deals", required=True); s.add_argument("--utterances", required=True); s.add_argument("--out", required=True)
    s.add_argument("--mode", default="rules", choices=["rules", "rules+model"]); s.add_argument("--confirm-from")
    s = add("show", cmd_show); s.add_argument("dir")
    s = add("approve", cmd_approve); s.add_argument("dir"); s.add_argument("--sha", required=True); s.add_argument("--approver", required=True); s.add_argument("--confirm")
    s = add("apply", cmd_apply); s.add_argument("dir")
    s = add("verify-audit", cmd_verify); s.add_argument("dir")
    s = add("label-export", cmd_label_export)
    s.add_argument("--deals", required=True); s.add_argument("--utterances", required=True); s.add_argument("--n", type=int, default=150); s.add_argument("--seed", type=int, default=1); s.add_argument("--out", required=True)
    s = add("label-agreement", cmd_label_agreement)
    s.add_argument("--deals", required=True); s.add_argument("--utterances", required=True); s.add_argument("--raters", nargs="+", required=True); s.add_argument("--adjudication", required=True)
    s = add("label-finalize", cmd_label_finalize)
    s.add_argument("--deals", required=True); s.add_argument("--utterances", required=True); s.add_argument("--raters", nargs="+", required=True); s.add_argument("--adjudication", required=True); s.add_argument("--out", required=True)
    s = add("score", cmd_score)
    s.add_argument("--deals", required=True); s.add_argument("--utterances", required=True); s.add_argument("--gold", required=True); s.add_argument("--mode", default="rules", choices=["keyword", "rules"])
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (approval.ApprovalError, labelling.LabellingError, ingest.IngestError) as e:
        print(f"REFUSED: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
