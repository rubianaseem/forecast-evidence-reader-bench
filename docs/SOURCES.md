# Sources and inspiration

Patterns only. No code, text or structure copied. Retrieved 11 Dec 2026.

| Source | What I took (pattern) | What I changed |
|---|---|---|
| Aakash Gupta, X post, 10 Dec 2026, https://x.com/aakashgupta/status/2131074597470831011 (launch post for Lightfield, a CRM; author says he works with that team) | The gap between a one-hour call and the stage, amount and close date a CRM stores | Short quote in README only; no claim about the product |
| Quotadot, "Can You Trust AI Sales Call Scores?", 16 Nov 2026, https://quotadot.com/blog/can-you-trust-ai-sales-call-scores (read as a search extract) | Quote next to every mark; a real quote can still be the wrong evidence; ask for an independent benchmark | Every claim here carries a verbatim sentence and a speaker check; benchmark is sealed and author-written, stated as such |
| Kiolo, "AI Forecast Accuracy from Call Transcripts", 18 Jul 2026, https://kiolo.com/en/blog/ai-forecast-accuracy-call-transcripts-pipeline-metrics-en/ (search extract) | explicit / derived / inferred / missing classes; wrong-speaker and wrong-deal errors as separate metrics; human approval before CRM | My own state names (supported, stale, retracted, none) and an inferred class that cannot count |
| Amit Bendov (Gong CEO), LinkedIn post, 29 Apr 2026, read only as a web-search extract (LinkedIn itself was not browsed) | Vendor-reported Gong Labs figure: emails added non-redundant signal in 85.4% of 821 AI field evaluations; calls alone sufficient 35.6% | Utterances carry a channel field; retractions arriving by email are covered in the synthetic data. Figure is vendor-reported and unverified here |
| Gong help centre, "Under the hood of deal likelihood scores" (updated 25 Feb 2026), https://help.gong.io/docs/explainer-under-the-hood-of-deal-likelihood-scores | Vendor states precision vs reps on its own test set | Not used as a benchmark; shows that vendor numbers are vendor-run |
| Latent Space episode with Jeff Barg of Clay, as summarised in an X post by @RealAlphaApp, 27 Nov 2026, https://x.com/RealAlphaApp/status/2126164138208743786 (secondary summary, not the episode) | Reported view that qualification evals saturate and that agents are poor at diagnosing their own long traces | Reinforces a sealed held-out set and structured traces; not quoted |
| My own repos: deal-evidence-engine, commit-evidence-calibration-guard, call-transcript-evidence-gate, signal-label-review-eval | Approval binding, hash-chained audit, client and runner patterns (adapted from my own MIT code) | New: retraction timeline, sealed phrasing family, model asymmetry |
| Original inspiration reference, https://lnkd.in/p/eJhCh6P5 | Credit only; its linked repo was not inspected | |

Searched and not found: GitHub repository searches for call-transcript deal evidence benchmarks returned nothing usable. LinkedIn was not covered beyond the one search extract above.
