# Setup

## 1. Run it (no API key)

```bash
git clone https://github.com/rubianaseem/forecast-evidence-reader-bench && cd forecast-evidence-reader-bench
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt     # standard library only; Python 3.10+
python run_demo.py                  # sample files, approval, mock apply
python run_evals.py
```

Step by step on your own files:

```bash
python agent.py run --deals sample_deals.csv --utterances sample_utterances.csv --out outputs/run/a
python agent.py show outputs/run/a            # prints packet.md and the packet SHA-256
python agent.py approve outputs/run/a --sha <full 64-char hash> --approver rubia.naseem
python agent.py apply outputs/run/a           # mock CRM file only
python agent.py verify-audit outputs/run/a
```

`config/policy.json` holds `as_of` (the demo uses a fixed date). Pass `--as-of YYYY-MM-DD` for real use. Exports whose newest line is more than 14 days older than `as_of` are refused.

## 2. Optional model lane

```bash
cp .env.example .env     # then export the variable yourself; the code reads the environment only
export ANTHROPIC_API_KEY=...
python agent.py run --deals ... --utterances ... --out outputs/run/b --mode rules+model
python -m evals.live_model_eval --set heldout --max-usd 0.50
```

Without a key, `--mode rules+model` prints that the model lane was skipped and runs rules only. The key is sent only to api.anthropic.com. The preflight refuses a run whose estimate exceeds `max_usd`. Model supports appear under "Model proposals waiting for a named human". To confirm some:

```bash
python agent.py approve outputs/run/b --sha <hash> --approver rubia.naseem --confirm SID1,SID2
python agent.py run ... --out outputs/run/c --mode rules+model --confirm-from outputs/run/b   # new packet, new approval needed
```

## 3. Real data sources

- **Gong**: export call transcripts with per-speaker turns and the participant email for each speaker. Map one row per turn: `utt_id, deal_id, channel=call, when, turn, speaker_name, speaker_email, rep_tag, text`. If your export has no participant emails, do not guess from display names; the tool will treat every speaker as unverified and count nothing.
- **HubSpot**: export engagement emails (sender address, date, body) for associated deals, and companies with their domain for `account_domain`. Strip quoted reply text first.
- **Salesforce**: export Opportunity (id, Account website domain, Forecast Category) and EmailMessage or Task records with sender addresses.
- Remove or hash anything you do not need before it touches a laptop; use only data you are entitled to process.

## 4. Label your own sample (the step that makes the numbers yours)

```bash
python agent.py label-export --deals D.csv --utterances U.csv --n 150 --seed 1 --out sheet.csv
# give the same sheet to two people; each sets rater_id and fills label (see LABELS in rb/labelling.py), without seeing reader output
python agent.py label-agreement --deals D.csv --utterances U.csv --raters rater1.csv rater2.csv --adjudication adjudication.csv
# a named adjudicator fills adjudicated_label and adjudicator_id (must be in config/approvers.json) for each disagreement
python agent.py label-finalize --deals D.csv --utterances U.csv --raters rater1.csv rater2.csv --adjudication adjudication.csv --out gold.csv
python agent.py score --deals D.csv --utterances U.csv --gold gold.csv --mode rules
```

Label what the sentence claims, not who said it; speaker is derived from the address. Write the held-out slice down and hash it before you tune anything.

## 5. Extending with a coding assistant

Cursor, Claude Code, Codex CLI or Grok can edit `rb/readers.py` or add a reader. Tell it: keep the candidate contract, run `python run_evals.py`, `python -m evals.failure_suite` and the unit tests, never edit `data/family_b_sealed.json`, never add an approval bypass, never add a CRM client. `CLAUDE.md` and `AGENTS.md` repeat this.

## 6. Troubleshooting

- `REFUSED: not approved`: run `approve` with the hash from `show`.
- `hash does not match packet.json`: you ran `run` again; use the new hash.
- `REFUSED (stale or empty data)`: refresh the export or pass the right `--as-of`.
- `SEAL BROKEN`: `data/family_b_sealed.json` was edited; restore it from git.
- Everything is `unverified`: check `account_domain` and the sender address column.
- `ANTHROPIC_API_KEY is not set`: expected offline; the rules path needs no key.
