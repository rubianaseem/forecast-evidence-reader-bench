This project now lives in [forecast-evidence-and-commit-control](https://github.com/rubianaseem/forecast-evidence-and-commit-control/tree/main/04-forecast-evidence-reader-bench). This repository is archived and kept for history.

# Forecast Evidence Reader Bench

**Tests whether a reader can be trusted to say what a buyer committed to, and what they took back, before a rep's Commit call stands. The held-out phrasing is sealed before any reader existed, and a model can only tighten a forecast on its own.**

Built by Rubia Naseem, GTM Engineer (12+ yrs CRM/RevOps, HubSpot & Salesforce).

Status: tested locally on synthetic data. Slice 4 of my Revenue Operations flagship. The live model test has not been run (no API key); the model lane is tested with scripted fakes and a local fixture server.

## The problem

My slice 3 detectors scored 329/329 on the phrasing I wrote them against and 138/226 on held-out phrasing. Hand-built readers fit their author. And buyers take things back: budget frozen, legal paused, date slipped. A reader that only looks for support leaves a withdrawn Commit looking evidenced.

Aakash Gupta, in a 10 Dec launch post on X, writes that a one-hour sales call "gets boiled down to a stage, an amount and a close date, and everything else the buyer said stays in the rep's head." The Quotadot team writes that "A list of factors explains a model. A quote explains a call." and that "a real quote can still be the wrong evidence." Gong's CEO reports (LinkedIn post, read through a search extract; vendor-reported) that emails added non-redundant signal in 85.4% of 821 AI field evaluations, so channel matters. Patterns only; nothing is copied ([docs/SOURCES.md](docs/SOURCES.md)).

## What it does

- **Speaker identity from the address**, not the rep's typed tag. Seller, look-alike-domain, free-mail and empty senders never count as the buyer.
- **A per-field timeline** for budget, signing date and legal or procurement: the latest buyer claim wins, so a later retraction beats an earlier support, and old support goes stale after 45 days.
- **Deterministic guards** on every candidate, whoever proposed it: questions, hypotheticals, hearsay and "not yet" statements are rejected. An injection screen removes instruction-shaped sentences first.
- **An optional model lane** reads only the sentences the rules did not. Its supports are "inferred" and count only after a named person confirms them. Its retractions count at once, because they can only tighten.
- **A labelling kit** for your own export: blind sheet, two raters, kappa, adjudication, hash-stamped gold, then scoring of any reader against it.

## Where each step runs

1. **GitHub** stores the code, the sealed held-out phrasing, synthetic data and gold labels.
2. **Your terminal** (Terminal or the Cursor terminal) runs `agent.py` on a deals CSV and an utterances CSV. No API key is needed.
3. **Optional Claude** runs only through this code when `ANTHROPIC_API_KEY` is set, behind the same validators and a spend cap.
4. **In HubSpot or Salesforce**, a person reads `packet.md` and decides what to do with the flagged Commit deals using their own process.
5. **The code writes only local files and a mock CRM JSON.** It makes no CRM, email or Clay call.

## Guardrails and human in the loop

- Approval is a named human giving the full SHA-256 of `packet.json`; agent identities are refused and editing the packet voids it. There is no auto-approve flag.
- A model can never loosen a control alone: its supports stay pending, and confirming them takes effect only in a new run that needs a new approval.
- Model replies are parsed strictly: unknown ids, bad enums and non-verbatim quotes are dropped.
- Retries with backoff, rate limit, spend cap, cache and resume, idempotent apply, stale-export refusal, hash-chained audit.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # standard library only
python run_demo.py                     # sample run with approval and mock apply
python run_evals.py                    # dev, sealed held-out, adversarial
python -m evals.failure_suite          # 42 failure and attack scenarios
python -m unittest discover -s tests -t .
```

## Example output (synthetic sample)

```
S02 commit_with_retracted_evidence (budget=retracted, decision_date=supported, paper_process=supported)
S08 commit_not_evidenced (budget=none, decision_date=supported, paper_process=none)
S10 commit_with_retracted_evidence (budget=supported, decision_date=supported, paper_process=retracted)
```

S08 is a miss I kept: the buyer said "the money is ring-fenced", which my rules do not read.

## Measured (`python run_evals.py`, synthetic, author-written)

- Held-out phrasing, rules reader: recall 83/206 against 241/241 on dev. Precision 83/86. Budget claims were 0/57 because the sealed wording avoids my dev vocabulary.
- Held-out, versus the keyword baseline: wrong-speaker claims accepted 0/13 vs 8/13, false Commit 0 vs 9. The cost is 5 evidenced deals missed.
- Ignoring retractions on dev leaves 12 of 23 deals with a withdrawn claim still evidenced; reading them leaves 0.
- A scripted model that overreaches put 7 wrong proposals in the pending list and no model claim in the count.
- Simulated raters (clearly labelled): kappa 0.825 on 150 sentences, 23 sent to adjudication.

## Limits

All data and phrasing are mine, so "held-out" means unseen by tuning, not independent. Models and raters are scripted. No live model run, no real Gong or HubSpot export. See [docs/EVALUATION.md](docs/EVALUATION.md).

## More

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DETAILS.md](docs/DETAILS.md), [SETUP.md](SETUP.md). Earlier slices: [deal-evidence-engine](https://github.com/rubianaseem/deal-evidence-engine), [commit-evidence-calibration-guard](https://github.com/rubianaseem/commit-evidence-calibration-guard), [call-transcript-evidence-gate](https://github.com/rubianaseem/call-transcript-evidence-gate). Original inspiration reference only: https://lnkd.in/p/eJhCh6P5 (its linked repo was not inspected).
