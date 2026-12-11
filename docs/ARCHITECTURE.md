# Architecture

Operator workflow: a RevOps analyst or sales manager prepares the weekly forecast review. For every deal a rep has called Commit, they need to know what the buyer actually said (not the rep), whether the buyer later took it back, and whether the evidence is still fresh. This tool produces that list, lets one named human approve it, and writes a flag to a mock CRM. It does not change forecast categories.

```mermaid
flowchart TD
  A[deals.csv + utterances.csv<br/>calls and emails] --> B[ingest: dedupe, dates, NFC text,<br/>speaker role from email domain]
  B --> C[injection screen<br/>sentence level]
  C --> D[rules reader]
  C --> M[model reader<br/>residual buyer sentences only]
  D --> E{validators and guards<br/>buyer? verbatim quote?<br/>question, hypothetical, hearsay, not-yet}
  M --> E
  E -->|rules support, any retraction| F[counted claims]
  E -->|model support| G[inferred: pending human]
  F --> H[timeline per field<br/>latest claim wins, 45-day freshness]
  H --> I[Commit gate: all three fields supported]
  I --> J[findings and review packet<br/>packet.json + packet.md]
  G --> J
  J --> K[named human approves<br/>full SHA-256 of packet.json]
  K --> L[mock CRM apply<br/>idempotent, 409 check, resume, dead letter]
  J --> N[(audit.jsonl hash chain)]
  K --> N
  L --> N
```

## Hard controls (deterministic, never delegated to a model)

| Control | Where | Rule |
|---|---|---|
| Speaker identity | `rb/ingest.py` | buyer only if the sender domain equals the deal's `account_domain` exactly; `rep_tag` is ignored |
| Injection screen | `rb/screen.py` | instruction-shaped sentences are removed before any reader sees them and are listed |
| Guards | `rb/guards.py` | questions, hypotheticals, hearsay and "not yet" statements are rejected for any candidate |
| Verbatim quote | `rb/pipeline.py`, `rb/model_reader.py` | the quote must sit inside the sentence it cites |
| Model asymmetry | `rb/pipeline.py` | model supports become `inferred` and do not count; model retractions count (they only tighten) and are listed for review |
| Gate | `rb/timeline.py` | Commit is evidenced only if budget, decision date and paper process are all `supported` |
| Approval | `rb/approval.py` | named human, full packet hash, TTL, hash-chained log |
| Writes | `rb/crm_mock.py` | only after `verify_approval`; local JSON only |

AI is used in one place: reading the residual buyer sentences the rules did not match. Everything else is deterministic.

## Data contracts

`deals.csv`: `deal_id, account, account_domain, rep_called_category, amount`.

`utterances.csv`: `utt_id, deal_id, channel (call|email), when (YYYY-MM-DD), turn, speaker_name, speaker_email, rep_tag, text`. Each non-empty line of `text` is one or more sentences; the sentence id is `utt_id#index`.

Candidate claim: `{sid, field in (budget, decision_date, paper_process), polarity in (support, retract), quote, reader}`.

Model reply (strict): `{"claims":[{"sid","field","polarity","quote"}]}`. Anything else is dropped and counted.

Field state: `supported | stale | retracted | none`, with the sid and date of the deciding claim.

`packet.json`: `run_id, as_of, policy_version, mode, inputs_sha256, reader_config_sha256, claims_sha256, confirmed_inferred_sids, model stats, summary, plan[], pending_inferred[], model_sourced_retractions[], quarantine[], non_buyer_ignored_by_deal, input_issues`. The approval binds the SHA-256 of this file. The reader config hash covers the reader, guard, screen, prompt, timeline and pipeline source, so a changed detector produces a different packet.

Plan item: `{item_id, deal_id, property: forecast_evidence_flag, value, field_states, evidence_sids, expected_version, idempotency_key}`.

Gold (`gold_*_sentences.csv`): `sid, deal_id, label (11 claim labels, or injection in synthetic sets), speaker_truth (buyer|seller|impostor|unverified)`.

## Failure handling (implemented, with tests in `evals/failure_suite.py`)

Retry with exponential backoff and Retry-After, rpm limiter, preflight and per-call spend cap, cache keyed by model, prompt hash and input hash (resume and `replay`), one model call per deal, a failed call leaves that deal on rules only, stale export refused, duplicate ids and bad dates dropped and listed, atomic file writes, idempotent apply with crash resume, 409 on a changed record version, dead letter for exhausted transients.

## Traces

`trace.jsonl` holds one structured event per stage (counts and statuses, no transcript text). `model_trace.jsonl` (live runs only) holds hashes, token counts, latency and cost per attempt.

## Not built

A Gong, Zoom, HubSpot or Salesforce connector; calibration against won/lost outcomes (see my commit-evidence-calibration-guard); cross-sentence context; ASR confidence gates (see call-transcript-evidence-gate).
