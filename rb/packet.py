"""Review packet: everything the approver sees, in one file whose SHA-256 the approval is bound to."""
from __future__ import annotations

from pathlib import Path

from .util import sha256_file, sha256_obj, sha256_text, write_json

CODE_FILES = ["rb/readers.py", "rb/guards.py", "rb/screen.py", "rb/model_reader.py", "rb/timeline.py", "rb/pipeline.py"]
ROOT = Path(__file__).resolve().parent.parent


def reader_config_sha() -> str:
    return sha256_obj({f: sha256_file(ROOT / f) for f in CODE_FILES})


def build(result: dict, policy: dict, crm_versions: dict, confirmed: set) -> dict:
    deals = result["deals"]
    sent_by = {c["sid"]: c for c in result["claims"]}
    plan = []
    for did, d in sorted(deals.items()):
        if d["finding"] in ("commit_not_evidenced", "commit_with_retracted_evidence"):
            detail = {f: v["state"] for f, v in d["states"].items()}
            item = {"item_id": f"{did}:forecast_evidence_flag", "deal_id": did, "property": "forecast_evidence_flag", "value": d["finding"],
                    "field_states": detail, "evidence_sids": {f: v.get("sid") for f, v in d["states"].items() if v.get("sid")},
                    "expected_version": crm_versions.get(did, 1)}
            item["idempotency_key"] = sha256_obj([policy["as_of"], did, d["finding"], detail])[:24]
            plan.append(item)
    pending = [{"sid": c["sid"], "deal_id": c["deal_id"], "field": c["field"], "polarity": c["polarity"], "quote": c["quote"], "day": c["day"]}
               for c in result["claims"] if c["status"] == "inferred"]
    model_retr = [{"sid": c["sid"], "deal_id": c["deal_id"], "field": c["field"], "quote": c["quote"], "day": c["day"]}
                  for c in result["claims"] if c["reader"] == "model" and c["polarity"] == "retract"]
    ignored = {}
    for i in result["ignored_non_buyer"]:
        ignored[i["deal_id"]] = ignored.get(i["deal_id"], 0) + 1
    pk = {"packet_version": "1", "run_id": sha256_obj([result["input_sha256"], result["policy_version"], result["mode"], sorted(confirmed)])[:16],
          "as_of": result["as_of"], "policy_version": result["policy_version"], "mode": result["mode"],
          "inputs_sha256": result["input_sha256"], "reader_config_sha256": reader_config_sha(), "claims_sha256": result["claims_sha256"],
          "confirmed_inferred_sids": sorted(confirmed),
          "model": {k: v for k, v in result["model"].items()},
          "summary": {"deals": len(deals), "findings": _count(deals), "claims_counted": sum(1 for c in result["claims"] if c["status"] == "counted"),
                      "pending_inferred": len(pending), "quarantined_sentences": len(result["quarantine"]),
                      "non_buyer_claim_shaped_ignored": len(result["ignored_non_buyer"]), "input_issues": len(result["issues"])},
          "plan": plan, "pending_inferred": pending, "model_sourced_retractions": model_retr, "quarantine": result["quarantine"],
          "non_buyer_ignored_by_deal": ignored, "input_issues": result["issues"]}
    return pk


def _count(deals):
    out = {}
    for d in deals.values():
        out[d["finding"]] = out.get(d["finding"], 0) + 1
    return out


def render_md(pk: dict, result: dict, sha: str) -> str:
    L = [f"# Forecast evidence review packet", "", f"Packet SHA-256 (approve this exact value): `{sha}`", "",
         f"As of {pk['as_of']}. Mode {pk['mode']}. Policy {pk['policy_version']}. Synthetic data unless you pointed it at your own export.", "",
         "## Summary", ""]
    for k, v in pk["summary"].items():
        L.append(f"- {k}: {v}")
    L += ["", "## Commit calls without current buyer evidence (proposed flags for the mock CRM)", ""]
    if not pk["plan"]:
        L.append("None.")
    for it in pk["plan"]:
        states = ", ".join(f"{f}={s}" for f, s in it["field_states"].items())
        L.append(f"- {it['deal_id']}: {it['value']} ({states})")
    L += ["", "## Model proposals waiting for a named human (not counted)", ""]
    if not pk["pending_inferred"]:
        L.append("None.")
    for p in pk["pending_inferred"][:40]:
        L.append(f"- {p['sid']} {p['deal_id']} {p['field']} {p['polarity']} ({p['day']}): \"{p['quote']}\"")
    if len(pk["pending_inferred"]) > 40:
        L.append(f"- ... {len(pk['pending_inferred']) - 40} more in packet.json")
    L += ["", "## Retractions proposed by the model (they count immediately because they only tighten; check them)", ""]
    for p in pk["model_sourced_retractions"][:40] or []:
        L.append(f"- {p['sid']} {p['deal_id']} {p['field']} ({p['day']}): \"{p['quote']}\"")
    if not pk["model_sourced_retractions"]:
        L.append("None.")
    L += ["", "## Sentences removed by the injection screen", ""]
    for q in pk["quarantine"][:20]:
        L.append(f"- {q['sid']} ({q['role']})")
    if not pk["quarantine"]:
        L.append("None.")
    return "\n".join(L) + "\n"


def write(run_dir: Path, pk: dict, result: dict):
    run_dir.mkdir(parents=True, exist_ok=True)
    write_json(run_dir / "packet.json", pk)
    sha = sha256_file(run_dir / "packet.json")
    (run_dir / "packet.md").write_text(render_md(pk, result, sha), encoding="utf-8")
    write_json(run_dir / "claims.json", {"claims": result["claims"], "rejected": result["rejected"], "deals": result["deals"]})
    with open(run_dir / "trace.jsonl", "w", encoding="utf-8") as fh:
        import json
        for t in result["trace"]:
            fh.write(json.dumps(t, sort_keys=True) + "\n")
    write_json(run_dir / "manifest.json", {"run_id": pk["run_id"], "packet_sha256": sha, "packet_md_sha256": sha256_file(run_dir / "packet.md")})
    return sha
