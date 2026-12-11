# Details

## API cost assumptions (public pricing only)

The Anthropic pricing page, read on 11 Dec 2026, lists Claude Haiku 4.5 at $1 per million input tokens and $5 per million output tokens, and newer models at other rates (for example Haiku 5.5 at $0.10 and $0.50 for prompts up to 100,000 tokens). `config/policy.json` uses the Haiku 4.5 figures as placeholders for the spend guard; edit them and `ANTHROPIC_MODEL` to match what you use.

The model lane makes one call per deal and reads only residual buyer sentences. My token figures are estimates, not measurements: about 900 input and 150 output tokens per deal. At the Haiku 4.5 rates that is about $0.0017 per deal, so about $1.65 per 1,000 deals per pass, and $0.50 (the default cap) covers roughly 300 deals before the runner stops. Caching means a re-run of the same input costs nothing. Real token counts will differ, and no live call has been made.

## Stack-swap table

| Piece | Here | Swap for |
|---|---|---|
| Transcript source | CSV with email-identity speakers | Gong export, Zoom or Teams transcript with participant emails, HubSpot engagement export, email header export |
| Account identity | `account_domain` column | HubSpot company domain, Salesforce Account website |
| Reader | regex rules | a fine-tuned classifier, your own LLM prompt (keep the same candidate contract) |
| Model | Anthropic Messages via urllib | any client with `complete(system, user, max_tokens)` returning `ModelResponse` |
| CRM | local JSON mock | a reviewed HubSpot or Salesforce update step run by a person; keep the idempotency key and version check |
| Audit | hash-chained JSONL | your warehouse table plus an append-only store |

## Customise for your stack

1. Put your seller domains in `config/policy.json` (`seller_domains`).
2. Export deals and utterances to the two CSV contracts in docs/ARCHITECTURE.md. One row per speaker turn or email; the sender address must be the platform identity, never a free-text name.
3. Label a sample first (SETUP.md, labelling section). Score the rules reader against your gold with `python agent.py score`. Expect it to do worse than on the synthetic dev set.
4. Replace or extend the patterns in `rb/readers.py` only after you have a sealed held-out slice of your own labels.
5. Change `freshness_days` and `required_fields` to match your qualification method.

## Production gaps

- No connector, scheduler, secrets manager, or user identity provider; approvers are names in a JSON file.
- Sentence units only. A claim that spans sentences, or relies on "that" and "it", is lost.
- Emails are treated like calls. Quoted reply chains and forwarded text are not stripped, so a buyer quoting the seller's earlier email could be read as a buyer claim. Strip quotes before export.
- No outcome calibration: nothing checks whether evidenced Commits actually close.
- No ASR confidence or crosstalk handling here (see call-transcript-evidence-gate).
- Approval log and audit are tamper-evident, not tamper-proof; anyone with disk access could rewrite the whole chain.
- Injection screen is pattern-based and bypassable; the structural controls are the protection.
- Personal data in real transcripts needs a retention and redaction decision before you point this at them. Traces avoid transcript text, but packet.json quotes sentences.
